"""Local black-box evaluation via Django sessions and isolated worker processes."""
import argparse
import json
import os
import platform
import re
import statistics
import subprocess
import sys
import time
import uuid
import zipfile
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "app"))
os.environ["DJANGO_SETTINGS_MODULE"] = "config.settings"


def worker(database, folder):
    # Only the parent can supply the randomized evaluation database name.
    import django
    from django.conf import settings
    if settings.PUBLIC_HOST or not re.fullmatch(r"test_review_[a-f0-9]{32}", database):
        raise SystemExit("Expected a local review database.")
    settings.DATABASES["default"]["NAME"] = database
    settings.MEDIA_ROOT = Path(folder)
    django.setup()
    from django.core.management import call_command
    call_command("worker", once=True)


if __name__ == "__main__" and sys.argv[1:2] == ["--process"]:
    worker(*sys.argv[2:])
    sys.exit(0)

import django
django.setup()
from django.conf import settings
from django.db import connection, connections
from django.test import override_settings
from django.test.runner import DiscoverRunner
from django.urls import reverse
from django.utils import timezone

import expected as oracle
from desk.models import Chunk, Client, Document, Firm, Job, Revision
from desk.test_jobs import post, session_for
from desk.test_scope import route


def read_inputs(source):
    """Read selected basenames in memory. Never extract archive paths."""
    names = {v:k for k,v in oracle.FILES.items()}
    items = {}

    def accept(name, size, read):
        key = names.get(name)
        if not key:
            return
        if key in items or not 0 < size <= 20*1024*1024:
            raise ValueError("Duplicate or oversized fixture: "+key)
        data = read()
        if len(data) != size:
            raise ValueError("Short read: "+key)
        items[key] = data

    if source.is_dir():
        for f in source.rglob("*"):
            if f.name in names and f.is_file() and not f.is_symlink() and f.resolve().is_relative_to(source):
                accept(f.name, f.stat().st_size, f.read_bytes)
    else:
        with zipfile.ZipFile(source) as archive:
            for info in archive.infolist():
                if not info.is_dir():
                    accept(PurePosixPath(info.filename).name, info.file_size, lambda: archive.read(info))
    if items.keys() != oracle.FILES.keys():
        raise ValueError("Missing inputs: "+", ".join(sorted(oracle.FILES.keys()-items.keys())))
    return items


class Evaluation:
    def __init__(self, inputs):
        self.inputs = inputs
        self.docs, self.ids, self.accounts = {}, {}, {}
        self.citations = []
        self.report = dict(date=timezone.localtime().isoformat(), platform=platform.system(),
                           python=platform.python_version(), django=django.get_version(),
                           postgres=connection.pg_version, checks=[], jobs={}, queries=[], uploads_ms=[])

    def check(self, name, tests):
        tests = list(tests)
        if not tests:
            raise ValueError("Empty comparison: "+name)
        misses = [i+1 for i, ok in enumerate(tests) if not ok]
        outcome = "FAIL" if misses else "PASS"
        print(outcome, name, f"{len(tests)-len(misses)}/{len(tests)}", flush=True)
        self.report["checks"].append(dict(name=name, outcome=outcome, total=len(tests), failed_indices=misses))

    def ask(self, client, question, expected, selected="all", state=None, forbidden=()):
        session, workspace = self.accounts[client]
        response = session.post(route(workspace, "chat"), {
            "question": oracle.QUESTIONS[question], "document": self.ids.get(selected, selected)})
        if response.status_code != 200:
            raise RuntimeError("Chat HTTP "+str(response.status_code))
        data = response.json()
        claims = data["claims"]
        text = " ".join(c["text"] for c in claims)
        corpus = {v:k for k,v in self.ids.items()}
        matched = set()
        grounded = []
        locations = []
        for claim in claims:
            refs = claim["citations"]
            actual = {(corpus.get(ref["document"]),ref["page"]) for ref in refs}
            match = next((i for i,(phrase, pages) in enumerate(expected) if i not in matched
                          and phrase.casefold() in claim["text"].casefold() and pages==actual), None)
            if match is not None:
                matched.add(match)
            grounded.append(match is not None)
            for ref in refs:
                key = corpus.get(ref["document"])
                n = ref["page"]
                location = [key, n, ref["section"]]
                locations.append(location)
                doc = self.docs.get(key, {})
                valid = match is not None and 1 <= n <= len(doc.get("pages", []))
                if valid:
                    page = doc["pages"][n-1]
                    valid = (ref["quote"] in page["text"] and bool(ref["quote"].strip()) and
                             any(b["id"]==ref["block"] and ref["quote"].startswith(b["text"])
                                 for b in page["blocks"]) and
                             session.get(ref["url"]).status_code==200)
                self.citations.append(valid)
        label = f"{client} {question} {selected} #{len(self.report['queries'])+1}"
        self.report["queries"].append(dict(label=label, locations=locations, cache=data["cache"],
            elapsed_ms=data["elapsed_ms"], version=data["version"], matched=sorted(matched), expected=len(expected)))
        self.check(label, [len(matched)==len(expected), all(grounded), not any(s in text for s in forbidden),
                           state is None or data["cache"]==state])
        return data

    def work(self, client, *names, overlap=None):
        session, workspace = self.accounts[client]
        start = time.perf_counter()
        response = post(session, workspace, *((oracle.FILES[k], self.inputs[k]) for k in names))
        self.report["uploads_ms"].append(round(1000*(time.perf_counter()-start),2))
        receipts = response.json()["files"]
        self.check("durable receipt "+" ".join(names), [response.status_code==202] +
                   [r.get("created") and r["state"]=="queued" for r in receipts])
        for key, receipt in zip(names, receipts, strict=True):
            self.ids[key] = receipt["document_id"]
            cmd = [sys.executable, str(Path(__file__).resolve()), "--process",
                   connection.settings_dict["NAME"], str(settings.MEDIA_ROOT)]
            with subprocess.Popen(cmd, stdout=subprocess.DEVNULL) as child:
                try:
                    if overlap:
                        for _ in range(300):
                            if Job.objects.filter(pk=receipt["job_id"], state="processing").exists():
                                break
                            if child.poll() is not None:
                                break
                            time.sleep(.05)
                        overlap(receipt["job_id"])
                    if child.wait(timeout=410):
                        raise RuntimeError("Worker process exited abnormally")
                finally:
                    if child.poll() is None:
                        child.kill()
            job = Job.objects.get(pk=receipt["job_id"])
            status = session.get(reverse("status", args=[workspace.firm_id,workspace.pk,job.pk])).json()
            states = [e["state"]+"/"+e["stage"] for e in status["history"]]
            self.report["jobs"][key] = dict(states=states, error=job.error, attempt=job.attempt,
                queued_to_finish_ms=round((job.finished_at-job.queued_at).total_seconds()*1000,2),
                processing_ms=round((job.finished_at-job.started_at).total_seconds()*1000,2))
            if key=="broken":
                self.check("damaged input isolated", [states==["queued/extract","processing/extract","failed/extract"],
                           job.error=="unreadable_document",job.active_id is None])
                continue
            self.check("publication "+key, [states==["queued/extract","processing/extract","processing/index","ready/index"],
                       job.document_id==uuid.UUID(self.ids[key])])
            if not job.active_id:
                continue
            args = [workspace.firm_id,workspace.pk,job.document_id,job.active_id]
            doc = session.get(reverse("extraction", args=args)).json()["extraction"]
            self.docs[key] = doc
            self.check("pages "+key, [len(doc["pages"])==oracle.PAGES[key],
                       doc["document_id"]==self.ids[key],
                       Chunk.objects.filter(revision_id=job.active_id).count()==sum(len(p["blocks"]) for p in doc["pages"])])
            for page in doc["pages"]:
                image = session.get(reverse("page_image", args=args+[page["page"]]))
                try:
                    if image.status_code!=200 or not next(iter(image.streaming_content)).startswith(b"\x89PNG"):
                        raise RuntimeError("Missing private preview")
                finally:
                    image.close()

    def run(self):
        a, b = Firm.objects.create(name="A"), Firm.objects.create(name="B")
        for name, firm in [("J",a), ("M",a), ("C",b), ("R",a)]:
            client = Client.objects.create(firm=firm,name=name)
            self.accounts[name] = session_for(client), client
        self.work("R","broken","text")
        self.work("J","steel")
        self.work("C","notice")
        no_rule = [(oracle.MISSING,set())]+oracle.NOTICE
        old = self.ask("C","C",no_rule,state="MISS")
        self.ask("C","C",no_rule,state="HIT")
        self.work("C","agreement")
        new = self.ask("C","C",oracle.C,state="MISS")
        self.ask("C","C",oracle.C,state="HIT")
        self.check("publication invalidates abstention", [new["version"]==old["version"]+1,
                   new["claims"][0]["citations"][0]["section"]=="13.2",
                   "overrid" in new["claims"][0]["text"].lower()])
        self.ask("C","C",no_rule,"notice","MISS")
        self.work("C","log")
        self.ask("C","C2",oracle.C)
        self.ask("C","log",[("1 file missing",{("log",2)})])
        self.ask("C","missing",[(oracle.MISSING,set())])

        def overlap(job):
            self.ask("C","C",oracle.C)
            pending = self.ask("J","steel",oracle.J[:1])
            self.check("two firms during real OCR", [pending["pending"]==1,
                       Job.objects.filter(pk=job,state="processing").exists()])

        self.work("J","timber",overlap=overlap)
        self.work("J","shoes")
        self.ask("J","J",oracle.J,state="MISS")
        self.ask("J","J",oracle.J,state="HIT")
        self.ask("J","J2",oracle.J)
        self.work("M","bill")
        absent = ("05DEMOX0071R1ZX","05DEMOX0105A1ZX")
        self.ask("M","M",oracle.BILL_ONLY,state="MISS",forbidden=absent)
        self.work("M","reg")
        self.ask("M","M",oracle.M,state="MISS",forbidden=absent[:1])
        self.ask("M","M",oracle.M,state="HIT",forbidden=absent[:1])
        self.work("M","credit","register")
        self.ask("M","M",oracle.BILL_ONLY,"bill","MISS",absent)
        self.ask("M","M2",oracle.M,forbidden=absent[:1])
        self.ask("J","steel",oracle.J[:1])
        self.ask("M","steel",oracle.M[:1])
        self.work("R","scan","png","rotated")
        connections.close_all()
        self.ask("C","C",oracle.C)
        self.check("citation pages and verified links", self.citations)
        self.check("persistent jobs and revisions", [Document.objects.count()==15,Job.objects.count()==15,
                   Revision.objects.count()==14,sum(len(d["pages"]) for d in self.docs.values())==48])
        oracle.measure(self.docs,self.inputs,self.check)
        for key, times in [("acknowledgement", self.report["uploads_ms"]),
                           ("queued to finish", [job["queued_to_finish_ms"] for job in self.report["jobs"].values()]),
                           ("processing", [job["processing_ms"] for job in self.report["jobs"].values()])]:
            print(key, len(times), "median ms", statistics.median(times), "range", min(times), max(times))
        for state in ("MISS","HIT"):
            samples = [q["elapsed_ms"] for q in self.report["queries"] if q["cache"]==state]
            if samples:
                print(state, len(samples), "median ms", statistics.median(samples))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="Original fixture ZIP or its extracted directory")
    source = parser.parse_args().source.resolve()
    if settings.PUBLIC_HOST or connection.settings_dict["HOST"] not in ("127.0.0.1","localhost","::1"):
        parser.error("Run on a local PostgreSQL instance.")
    inputs = read_inputs(source)
    name = "test_review_"+uuid.uuid4().hex
    connection.settings_dict["TEST"]["NAME"] = name
    runner = DiscoverRunner(interactive=False, verbosity=0)
    runner.setup_test_environment()
    databases = runner.setup_databases()
    try:
        if connection.settings_dict["NAME"] != name:
            raise RuntimeError("Test isolation failed")
        with TemporaryDirectory() as temp, override_settings(MEDIA_ROOT=Path(temp)):
            evaluation = Evaluation(inputs)
            try:
                evaluation.run()
            finally:
                folder = ROOT/"artifacts"/"evaluation"
                folder.mkdir(parents=True,exist_ok=True)
                path = folder/(name+".json")
                path.write_text(json.dumps(evaluation.report,indent=2),encoding="utf8")
                print("Report", path.name)
            checks = evaluation.report["checks"]
            failed = sum(c["outcome"]=="FAIL" for c in checks)
            print(f"{len(checks)-failed} passed, {failed} failed, 0 skipped")
            return int(bool(failed))
    finally:
        runner.teardown_databases(databases)
        runner.teardown_test_environment()


if __name__ == "__main__":
    sys.exit(main())
