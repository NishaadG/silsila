"""Serves the website. Kept apart from the agent so that pages open quickly."""

import base64
import gzip
import mimetypes
from functools import lru_cache
from pathlib import Path

FILES = (Path(__file__).resolve().parent / "dist").resolve()
TYPES = {".js": "text/javascript", ".woff": "font/woff", ".woff2": "font/woff2", ".svg": "image/svg+xml"}
SAFE = {
    "x-content-type-options": "nosniff",
    "x-frame-options": "DENY",
    "referrer-policy": "strict-origin-when-cross-origin",
    "strict-transport-security": "max-age=31536000",
}


@lru_cache(maxsize=64)
def load(path: str, squeeze: bool) -> dict:
    file = (FILES / path.lstrip("/")).resolve()
    if not file.is_relative_to(FILES) or (file.suffix and not file.is_file()):
        return {"statusCode": 404, "headers": {**SAFE, "content-type": "text/plain"}, "body": "Not found"}
    if not file.is_file():  # /try and /proof are drawn by the app
        file = FILES / "index.html"
    body = file.read_bytes()
    kind = TYPES.get(file.suffix) or mimetypes.guess_type(file.name)[0] or "application/octet-stream"
    headers = {
        **SAFE,
        "content-type": f"{kind}; charset=utf-8" if kind.startswith("text/") else kind,
        "cache-control": "public, max-age=31536000, immutable" if path.startswith("/assets/") else "no-cache",
    }
    if squeeze and not file.suffix.startswith(".woff"):
        body = gzip.compress(body)
        headers |= {"content-encoding": "gzip", "vary": "accept-encoding"}
    return {"statusCode": 200, "headers": headers, "body": base64.b64encode(body).decode(), "isBase64Encoded": True}


def handler(event, _context):
    if event["requestContext"]["http"]["method"] not in ("GET", "HEAD"):
        return {"statusCode": 405, "headers": SAFE, "body": ""}
    return load(event["rawPath"], "gzip" in event.get("headers", {}).get("accept-encoding", ""))
