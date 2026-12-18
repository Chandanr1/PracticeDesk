"""Private storage. Only accept application-generated paths below MEDIA_ROOT."""
import json
from io import BytesIO
from pathlib import Path
from urllib.request import HTTPRedirectHandler, Request, build_opener

from django.conf import settings


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def request(method, route, body=None, mime=None):
    key = settings.SUPABASE_SECRET_KEY
    headers = {"apikey": key}
    if key.startswith("eyJ"):
        headers["Authorization"] = "Bearer " + key
    if mime:
        headers["Content-Type"] = mime
    req = Request(settings.SUPABASE_URL + "/storage/v1/" + route, data=body,
                  headers=headers, method=method)
    try:
        with build_opener(NoRedirect()).open(req, timeout=20) as response:
            return response.read()
    except (OSError, ValueError) as exc:
        raise OSError("Private storage request failed") from None


def check_bucket():
    bucket = json.loads(request("GET", "bucket/documents"))
    if bucket.get("public") is not False:
        raise OSError("A private documents bucket is required")


def object_name(path):
    return "documents/" + path.resolve().relative_to(Path(settings.MEDIA_ROOT).resolve()).as_posix()


def store(path, mime):
    if settings.SUPABASE_URL:
        request("POST", "object/" + object_name(path), path.read_bytes(), mime)


def read(path):
    if settings.SUPABASE_URL:
        return BytesIO(request("GET", "object/authenticated/" + object_name(path)))
    return path.open("rb")


def discard(path):
    if settings.SUPABASE_URL:
        try:
            request("DELETE", "object/" + object_name(path))
        except OSError:
            # A cleanup failure must not change the outcome of a committed job.
            pass
