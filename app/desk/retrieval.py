"""Scope first. Cache the ordered IDs from lexical candidate generation and reranking."""
import hashlib
import json
import math
import re
from collections import Counter

from django.contrib.postgres.search import SearchQuery, SearchRank, SearchVector
from django.core.cache import cache
from django.db.models import F

from .models import Chunk
from .passages import normalize, tokens

VERSION = "lexical-2/local-extractive-2"
STOP = set("""
a an the where what when why how which whose tell me about for in on from to of that or if it do did
this these are is was were who does our us my please list give show and can you find have has with
be belong belongs under as by at after before must get should any state different separately
cite separately listed record records document documents number their there we they i per same
long much time take until need will would within its by than into detail details information
""".split())
ROLES = {"seller", "manufacturer", "buyer", "registrant", "gstin"}
DURATION = re.compile(r"\b(\d+)[\s-]+(?:(calendar|business|working)[\s-]+)?(days?|hours?|weeks?|months?)\b", re.I)
OVERRIDE = re.compile(r"\b(?:overrides?|supersedes?|replaces?|takes? precedence over|instead of|amends?)\b", re.I)


def words(text):
    return tokens(text)-STOP


def key(scope, grant, selected, question):
    parts = [VERSION, scope.member.user_id, scope.member.pk, scope.member.role, grant, str(scope.member.firm_id),
             str(scope.client.pk), selected, scope.client.index_version, normalize(question)]
    return "rank:"+hashlib.sha256(json.dumps(parts).encode()).hexdigest()


def passages(docs):
    return (Chunk.objects.filter(revision__document__in=docs,
                                 revision_id=F("revision__document__job__active_id"))
            .exclude(terms="").select_related("revision__document").defer("revision__result"))


def rank(pool, question):
    query = words(question)
    if not query:
        return []
    expanded = set(query)
    if "deadline" in query or "claim" in query or "day" in query:
        expanded.update(["day", "hour", "deadline", "override"])
    if query & ROLES or query & {"total", "invoice", "date", "trade", "currency"}:
        expanded.add("fieldvalue")
    expr = SearchQuery(" OR ".join(sorted(expanded)), config="simple", search_type="websearch")
    vector = SearchVector("terms", config="simple")
    candidates = list(pool.annotate(vector=vector).filter(vector=expr)
                      .annotate(weight=SearchRank(vector, expr)).order_by("-weight", "pk")[:500])
    freq = Counter(w for row in candidates for w in set(row.terms.split()) & query)
    repeats = Counter(normalize(row.meta["quote"]) for row in candidates)

    def score(row):
        m = row.meta
        body = tokens(m["quote"])
        terms = set(row.terms.split())
        description = tokens(m["description"] or "")
        value = sum((1+math.log((len(candidates)+1)/(freq[w]+1))) *
                    (4 if w in description else 2 if w in body else 1) for w in sorted(terms & query))
        if query & ROLES and m["fields"]:
            value += 6 * len(set(m["fields"]) & query)
            if "gstin" in query and "manufacturer" in query:
                if "seller_gstin" in m["fields"] or "buyer_gstin" in m["fields"]:
                    value = 0
                if "registrant_gstin" in m["fields"]:
                    value += 14
        if "deadline" in expanded and DURATION.search(m["quote"]):
            value += 6 + 4*bool(OVERRIDE.search(m["quote"]))
        if description and query & description:
            value += 14 if m["kind"] == "invoice" else 2
            if any(re.search(r"\b"+re.escape(w)+r"-[a-z]", m["description"], re.I)
                   for w in query & description):
                value -= 6
        value /= math.sqrt(repeats[normalize(m["quote"])])
        return value+float(row.weight)

    ordered = sorted(candidates, key=score, reverse=True)
    seen, ranked, repeated = set(), [], []
    seen_products = set()
    for row in ordered:
        identity = (row.revision_id, normalize(row.meta["quote"]), row.section)
        if identity not in seen:
            description = row.meta["description"]
            if query & ROLES and description and row.revision_id in seen_products:
                repeated.append(row.pk)
            else:
                ranked.append(row.pk)
                if description:
                    seen_products.add(row.revision_id)
            seen.add(identity)
        if len(ranked) == 100:
            break
    return (ranked+repeated)[:100]


def retrieve(docs, question, cache_key):
    pool = passages(docs)
    ids = cache.get(cache_key)
    state = "HIT"
    if ids is None:
        ids = rank(pool, question)
        state = "MISS"
    found = pool.in_bulk(ids)
    if len(found) != len(ids):
        cache.delete(cache_key)
        return None, "MISS"
    return [found[i] for i in ids], state
