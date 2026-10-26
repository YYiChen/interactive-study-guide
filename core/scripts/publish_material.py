#!/usr/bin/env python3
"""Publish a packaged material to StudyHub over an authenticated private session.

Requires a running StudyHub and an account with upload rights. The password is
read from an environment variable (never from the command line or a file in the
skill). TLS certificates are always verified; there is no insecure switch.

Usage:
    set STUDYHUB_PASSWORD=...            (PowerShell: $env:STUDYHUB_PASSWORD='...')
    python core/scripts/publish_material.py --zip out.zip \
        --course-id <uuid> --title "My guide" --username owner

    # update an existing material instead of creating a new one:
    ... --material-id <uuid>

The script uploads the ZIP, waits for preflight, publishes explicitly, then
reads back the entry page and unit map. It prints materialId / versionId / URL.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import mimetypes
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from http.cookiejar import CookieJar
from pathlib import Path

DEFAULT_BASE = "http://127.0.0.1:54883"
CSRF_COOKIE = "studyhub_csrf"


class PublishError(RuntimeError):
    pass


class Client:
    def __init__(self, base: str):
        self.base = base.rstrip("/")
        self.jar = CookieJar()
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.jar))
        self.csrf = ""

    def _request(self, method: str, path: str, data: bytes | None = None, headers: dict | None = None, timeout: int = 120):
        req = urllib.request.Request(self.base + path, data=data, method=method)
        for key, value in (headers or {}).items():
            req.add_header(key, value)
        try:
            with self.opener.open(req, timeout=timeout) as response:
                return response.status, dict(response.headers), response.read()
        except urllib.error.HTTPError as error:
            return error.code, dict(error.headers), error.read()

    def json(self, method: str, path: str, payload=None, extra_headers: dict | None = None):
        headers = {"Accept": "application/json"}
        data = None
        if payload is not None:
            data = json.dumps(payload).encode("utf-8")
            headers["Content-Type"] = "application/json"
        if method != "GET":
            headers["X-CSRFToken"] = self.csrf
        headers.update(extra_headers or {})
        status, response_headers, body = self._request(method, path, data, headers)
        try:
            parsed = json.loads(body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            parsed = body.decode("utf-8", "replace")
        return status, parsed, response_headers

    def refresh_csrf(self) -> None:
        status, body, _headers = self.json("GET", "/api/v1/session")
        if status != 200:
            raise PublishError(f"session probe failed: {status} {body}")
        token = body.get("csrfToken") if isinstance(body, dict) else None
        for cookie in self.jar:
            if cookie.name == CSRF_COOKIE:
                token = token or cookie.value
        if not token:
            raise PublishError("session did not provide a CSRF token")
        self.csrf = token

    def login(self, username: str, password: str) -> None:
        self.refresh_csrf()
        status, body, _headers = self.json("POST", "/api/v1/session/login", {"username": username, "password": password})
        if status != 200:
            raise PublishError(f"login failed: {status} {body}")
        if isinstance(body, dict) and body.get("csrfToken"):
            self.csrf = body["csrfToken"]

    def upload(self, zip_path: Path, fields: dict[str, str], idempotency_key: str):
        boundary = "----StudyHub" + uuid.uuid4().hex
        chunks: list[bytes] = []
        for name, value in fields.items():
            if value is None or value == "":
                continue
            chunks.append(
                f"--{boundary}\r\nContent-Disposition: form-data; name=\"{name}\"\r\n\r\n{value}\r\n".encode("utf-8")
            )
        filename = zip_path.name
        mime = mimetypes.guess_type(filename)[0] or "application/zip"
        chunks.append(
            (
                f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"{filename}\"\r\n"
                f"Content-Type: {mime}\r\n\r\n"
            ).encode("utf-8")
            + zip_path.read_bytes()
            + b"\r\n"
        )
        chunks.append(f"--{boundary}--\r\n".encode("utf-8"))
        body = b"".join(chunks)
        status, _headers, raw = self._request(
            "POST",
            "/api/v1/imports",
            body,
            {
                "Content-Type": f"multipart/form-data; boundary={boundary}",
                "Accept": "application/json",
                "X-CSRFToken": self.csrf,
                "Idempotency-Key": idempotency_key,
            },
            timeout=300,
        )
        try:
            parsed = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            parsed = raw.decode("utf-8", "replace")
        return status, parsed


def wait_for_preflight(client: Client, import_id: str, timeout: int = 180) -> dict:
    deadline = time.time() + timeout
    last = None
    while time.time() < deadline:
        status, body, _headers = client.json("GET", f"/api/v1/imports/{import_id}")
        if status != 200:
            raise PublishError(f"import status failed: {status} {body}")
        last = body
        state = body.get("state")
        if state == "ready":
            return body
        if state in {"blocked", "failed"}:
            errors = (body.get("report") or {}).get("errors") or []
            raise PublishError(f"preflight {state}: " + "; ".join(map(str, errors[:6])))
        time.sleep(1)
    raise PublishError(f"preflight timed out; last state={last.get('state') if isinstance(last, dict) else last}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Publish a StudyHub material package over a private authenticated session.")
    parser.add_argument("--base", default=DEFAULT_BASE, help="StudyHub base URL (TLS is always verified)")
    parser.add_argument("--zip", required=True, type=Path, help="package ZIP (must contain the entry page)")
    parser.add_argument("--course-id", required=True, help="target course UUID")
    parser.add_argument("--title", required=True, help="material title")
    parser.add_argument("--material-id", default=None, help="existing material UUID for a new version")
    parser.add_argument("--username", required=True)
    parser.add_argument("--password-env", default="STUDYHUB_PASSWORD", help="environment variable holding the password")
    parser.add_argument("--trust-mode", default="trusted-interactive", choices=["trusted-interactive", "quarantined-preview"])
    parser.add_argument("--report", type=Path, default=None, help="write a JSON publication report")
    args = parser.parse_args(argv)

    password = os.environ.get(args.password_env)
    if not password:
        print(f"missing password: set environment variable {args.password_env}", file=sys.stderr)
        return 2
    zip_path = args.zip.resolve()
    if not zip_path.is_file():
        print(f"zip not found: {zip_path}", file=sys.stderr)
        return 2
    parsed = urllib.parse.urlsplit(args.base)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        print(f"invalid base URL: {args.base}", file=sys.stderr)
        return 2
    if parsed.scheme == "http" and parsed.hostname not in ("127.0.0.1", "::1", "localhost"):
        print("refusing plaintext HTTP for a non-loopback host; use HTTPS", file=sys.stderr)
        return 2

    client = Client(args.base)
    try:
        client.login(args.username, password)
        fields = {"courseId": args.course_id, "title": args.title}
        if args.material_id:
            fields["materialId"] = args.material_id
        status, job = client.upload(zip_path, fields, uuid.uuid4().hex)
        if status != 200:
            raise PublishError(f"upload rejected: {status} {job}")
        import_id = job.get("id")
        if not import_id:
            raise PublishError(f"upload response has no import id: {job}")
        print(f"import     {import_id} state={job.get('state')}")
        job = wait_for_preflight(client, import_id)
        report = job.get("report") or {}
        print(f"preflight  ready entry={report.get('entrypoint')} warnings={len(report.get('warnings') or [])}")
        for warning in (report.get("warnings") or [])[:5]:
            print(f"  warning: {warning}")

        status, published, _headers = client.json(
            "POST",
            f"/api/v1/imports/{import_id}/publish",
            {"trustMode": args.trust_mode},
            {"Idempotency-Key": uuid.uuid4().hex},
        )
        if status != 200:
            raise PublishError(f"publish failed: {status} {published}")
        material = published.get("material") or {}
        version = published.get("version") or {}
        material_id = material.get("id")
        version_id = version.get("id")
        if not material_id or not version_id:
            raise PublishError(f"publish response missing ids: {published}")
        print(f"published  material={material_id} version={version_id} seq={version.get('sequence')}")

        entry = report.get("entrypoint") or version.get("entrypoint")
        status, _headers, content = client._request("GET", f"/api/v1/content/{material_id}/{version_id}/{entry}")
        if status != 200:
            raise PublishError(f"readback content failed: {status}")
        text = content.decode("utf-8", "replace")
        if "material-bridge.js?v=" not in text or "data-studyhub-bridge" not in text:
            raise PublishError("readback content has no StudyHub bridge")
        if "isg-annotate.js" in text:
            raise PublishError("readback content still injects the legacy annotate script")
        status, units_body, _headers = client.json("GET", f"/api/v1/materials/{material_id}/versions/{version_id}/units")
        if status != 200:
            raise PublishError(f"readback units failed: {status}")
        units = units_body.get("units") or []
        if not units:
            raise PublishError("readback units are empty")
        unit_ids = [unit.get("unitId") for unit in units]
        anchor_keys = [unit.get("anchorKey") for unit in units]
        if len(set(unit_ids)) != len(unit_ids) or len(set(anchor_keys)) != len(anchor_keys):
            raise PublishError("readback units contain duplicate ids or anchor keys")
        url = f"{client.base}/read/{material_id}"
        print(f"readback   entry={entry} units={len(units)} bytes={len(content)} sha256={hashlib.sha256(content).hexdigest()[:16]}")
        print(f"url        {url}")

        if args.report:
            args.report.parent.mkdir(parents=True, exist_ok=True)
            args.report.write_text(
                json.dumps(
                    {
                        "base": client.base,
                        "materialId": material_id,
                        "versionId": version_id,
                        "sequence": version.get("sequence"),
                        "entrypoint": entry,
                        "url": url,
                        "units": len(units),
                        "bytes": len(content),
                        "sha256": hashlib.sha256(content).hexdigest(),
                        "warnings": report.get("warnings") or [],
                    },
                    ensure_ascii=False,
                    indent=2,
                ),
                encoding="utf-8",
            )
            print(f"report     {args.report}")
        return 0
    except (PublishError, urllib.error.URLError, TimeoutError) as error:
        print(f"publish failed: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
