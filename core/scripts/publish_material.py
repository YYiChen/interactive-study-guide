#!/usr/bin/env python3
"""Publish a packaged study material to StudyHub over an authenticated private session.

The call is explicit: name the platform base URL, the target course and the target
material (or ask for a deterministic new material id). The script logs in, uploads the
ZIP, waits for platform preflight, then (unless --preflight-only) publishes and reads
back the material/version, its manifest, units and every packaged non-HTML resource
(HTTP status + sha256). Finally it builds the web reader link and verifies that the link
answers with an HTML reader page; pass --reader-base when the API host does not serve the
web UI, otherwise the link is reported as unverified (upload/publish still succeed).

Credentials are read from an environment variable or a private JSON file; neither the
password nor the file contents are ever printed. TLS certificates are always verified.
Plaintext HTTP is limited to loopback unless the owner explicitly passes
--allow-plaintext for an authorized endpoint (that traffic is not encrypted).

Retries: upload/publish idempotency keys are derived from the package content and the
explicit target, so re-running the same command replays the same import/version.
Pass --idempotency-key to force a distinct request.

Usage:
    set STUDYHUB_PASSWORD=...   (PowerShell: $env:STUDYHUB_PASSWORD='...')
    python core/scripts/publish_material.py --base http://127.0.0.1:54983 --zip out.zip --course-id <uuid> --material-id <uuid> --title "My guide" --username owner

    # new material: the script derives and prints the material id; reuse it for updates
    python core/scripts/publish_material.py --base <url> --zip out.zip --course-id <uuid> --new-material --title "My guide" --username owner

    # preflight only (no publish)
    ... --preflight-only

    # web UI served from another origin than the API (e.g. local Vite dev server)
    ... --reader-base http://127.0.0.1:55173

    # private config instead of env vars (git-ignored JSON; never printed)
    ... --credentials ../private/studyhub-publish.json
        {"base": "...", "username": "...", "password": "..."}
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
import zipfile
from http.cookiejar import CookieJar
from pathlib import Path

CSRF_COOKIE = "studyhub_csrf"
LOOPBACK_HOSTS = {"127.0.0.1", "::1", "localhost"}
SKILL_ROOT = Path(__file__).resolve().parents[2]


class PublishError(RuntimeError):
    pass


def derive_key(*parts: str) -> str:
    """Stable idempotency key: same logical request -> same key, re-runs replay."""
    raw = "|".join(parts)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:40]


def new_material_id(package_sha256: str, course_id: str, title: str) -> str:
    """Deterministic UUID for --new-material so a retried command targets the same material."""
    return str(uuid.uuid5(uuid.NAMESPACE_URL, "studyhub-material:" + package_sha256 + ":" + course_id + ":" + title))


def reader_url(base: str, material_id: str) -> str:
    """Web reader link; the UI origin may differ from the API base."""
    return base.rstrip("/") + "/read/" + str(material_id)


def reader_page_status(status: int, headers: dict, body: bytes) -> dict:
    """Classify a reader-link response so a Django/API 404 page is not mistaken for the web UI."""
    content_type = str(headers.get("Content-Type") or headers.get("content-type") or "")
    text = body.decode("utf-8", "replace")[:200000]
    is_html = "text/html" in content_type.lower()
    has_root = 'id="root"' in text or "id='root'" in text
    return {
        "ok": status == 200 and is_html and has_root,
        "status": status,
        "contentType": content_type.split(";")[0].strip(),
        "hasRoot": has_root,
    }


def load_credentials(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except OSError:
        raise PublishError("credentials file not readable: " + str(path))
    except json.JSONDecodeError:
        raise PublishError("credentials file is not valid JSON: " + str(path))
    if not isinstance(data, dict):
        raise PublishError("credentials file must contain a JSON object")
    return data


class Client:
    def __init__(self, base: str):
        self.base = base.rstrip("/")
        self.jar = CookieJar()
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.jar))
        self.csrf = ""

    def _request(self, method: str, path: str, data=None, headers=None, timeout: int = 120):
        request = urllib.request.Request(self.base + path, data=data, method=method)
        for key, value in (headers or {}).items():
            request.add_header(key, value)
        try:
            with self.opener.open(request, timeout=timeout) as response:
                return response.status, dict(response.headers), response.read()
        except urllib.error.HTTPError as error:
            return error.code, dict(error.headers), error.read()

    def json(self, method: str, path: str, payload=None, extra_headers=None):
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
            raise PublishError("session probe failed: " + str(status) + " " + str(body)[:300])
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
        if status in (401, 403):
            raise PublishError("authentication failed (" + str(status) + "); check the username/password source, do not retry blindly")
        if status != 200:
            raise PublishError("login failed: " + str(status) + " " + str(body)[:300])
        if isinstance(body, dict) and body.get("csrfToken"):
            self.csrf = body["csrfToken"]

    def health(self) -> dict:
        status, body, _headers = self.json("GET", "/api/v1/health/ready")
        return body if status == 200 and isinstance(body, dict) else {}

    def get_page(self, url: str, timeout: int = 120):
        """GET an absolute URL through the authenticated opener (cookies follow the host)."""
        request = urllib.request.Request(url, method="GET")
        request.add_header("Accept", "text/html,application/xhtml+xml")
        try:
            with self.opener.open(request, timeout=timeout) as response:
                return response.status, dict(response.headers), response.read(400000)
        except urllib.error.HTTPError as error:
            return error.code, dict(error.headers), error.read(20000)

    def upload(self, zip_path: Path, fields: dict, idempotency_key: str):
        boundary = "----StudyHub" + uuid.uuid4().hex
        chunks = []
        for name, value in fields.items():
            if value is None or value == "":
                continue
            chunks.append(
                ('--' + boundary + '\r\nContent-Disposition: form-data; name="' + name + '"\r\n\r\n' + str(value) + '\r\n').encode("utf-8")
            )
        filename = zip_path.name
        mime = mimetypes.guess_type(filename)[0] or "application/zip"
        chunks.append(
            (
                '--' + boundary + '\r\nContent-Disposition: form-data; name="file"; filename="' + filename + '"\r\n'
                + "Content-Type: " + mime + "\r\n\r\n"
            ).encode("utf-8")
            + zip_path.read_bytes()
            + b"\r\n"
        )
        chunks.append(("--" + boundary + "--\r\n").encode("utf-8"))
        status, _headers, raw = self._request(
            "POST",
            "/api/v1/imports",
            b"".join(chunks),
            {
                "Content-Type": "multipart/form-data; boundary=" + boundary,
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


def check_reader_link(client: Client, url: str, timeout: int = 60) -> dict:
    """Read the reader link; never raises, because a missing web UI is reported, not fatal."""
    try:
        status, headers, body = client.get_page(url, timeout=timeout)
    except (urllib.error.URLError, OSError) as error:
        return {"ok": False, "status": None, "contentType": "", "hasRoot": False, "error": str(error)[:200]}
    result = reader_page_status(status, headers, body)
    result["error"] = None
    return result


def content_path(material_id: str, version_id: str, relative: str) -> str:
    return "/api/v1/content/" + material_id + "/" + version_id + "/" + urllib.parse.quote(relative, safe="/")


def wait_for_preflight(client: Client, import_id: str, timeout: int = 180) -> dict:
    deadline = time.time() + timeout
    last = None
    while time.time() < deadline:
        status, body, _headers = client.json("GET", "/api/v1/imports/" + import_id)
        if status != 200:
            raise PublishError("import status failed: " + str(status) + " " + str(body)[:300])
        last = body
        state = body.get("state") if isinstance(body, dict) else None
        if state in {"ready", "published", "blocked", "failed"}:
            return body
        time.sleep(1)
    raise PublishError("preflight timed out; last state=" + str(last.get("state") if isinstance(last, dict) else last))


def describe_preflight(report: dict) -> None:
    entry = report.get("entrypoint")
    warnings = report.get("warnings") or []
    errors = report.get("errors") or []
    files = report.get("files")
    print("preflight  entry=" + str(entry) + " files=" + str(files) + " warnings=" + str(len(warnings)) + " errors=" + str(len(errors)))
    for warning in warnings[:5]:
        print("  warning: " + str(warning)[:300])
    for error in errors[:6]:
        print("  error:   " + str(error)[:300])


def verify_resources(client: Client, material_id: str, version_id: str, manifest: dict, zip_path: Path) -> dict:
    zip_hashes = {}
    try:
        with zipfile.ZipFile(zip_path) as archive:
            for name in archive.namelist():
                zip_hashes[name] = hashlib.sha256(archive.read(name)).hexdigest()
    except zipfile.BadZipFile:
        zip_hashes = {}
    checked = 0
    problems = []
    for item in (manifest.get("files") or []):
        path = item.get("path")
        role = item.get("role")
        if not path or role == "html":
            continue
        if checked >= 60:
            problems.append("stopped after 60 resources; remaining files not read back")
            break
        status, _headers, payload = client._request("GET", content_path(material_id, version_id, path))
        if status != 200:
            problems.append(str(path) + ": HTTP " + str(status))
            continue
        actual = hashlib.sha256(payload).hexdigest()
        declared = item.get("sha256")
        if declared and actual != declared:
            problems.append(str(path) + ": sha256 " + actual[:12] + " != manifest " + str(declared)[:12])
        packaged = zip_hashes.get(path)
        if packaged and packaged != actual:
            problems.append(str(path) + ": served bytes differ from packaged file")
        checked += 1
    return {"checked": checked, "problems": problems}


def read_manifest(client: Client, material_id: str, version_id: str) -> dict:
    status, body, _headers = client.json("GET", "/api/v1/materials/" + material_id + "/versions/" + version_id + "/manifest")
    if status != 200:
        raise PublishError("readback manifest failed: " + str(status) + " " + str(body)[:300])
    if not isinstance(body, dict) or not body.get("files"):
        raise PublishError("readback manifest is empty or malformed")
    return body


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Publish a StudyHub material package over a private authenticated session.")
    parser.add_argument("--base", default=None, help="StudyHub API base URL, for example http://127.0.0.1:54983 (required; TLS is always verified)")
    parser.add_argument("--reader-base", default=None, help="web UI base URL for the reader link (default: --base, or readerBase in --credentials); pass it when the API host does not serve the web app")
    parser.add_argument("--zip", required=True, type=Path, help="package ZIP (must contain the entry page)")
    parser.add_argument("--course-id", required=True, help="target course UUID")
    parser.add_argument("--title", required=True, help="material title")
    parser.add_argument("--material-id", default=None, help="target material UUID: existing material for a new version, or a new UUID the caller chose")
    parser.add_argument("--new-material", action="store_true", help="create a new material with a deterministic UUID derived from the package and target")
    parser.add_argument("--username", default=None, help="account username (or from --credentials)")
    parser.add_argument("--password-env", default="STUDYHUB_PASSWORD", help="environment variable holding the password")
    parser.add_argument("--credentials", type=Path, default=None, help="git-ignored JSON file with base/username/password; never printed")
    parser.add_argument("--trust-mode", default="trusted-interactive", choices=["trusted-interactive", "quarantined-preview"])
    parser.add_argument("--kind", default=None, choices=["ai-guide", "personal-html", "derived-note"], help="material kind override")
    parser.add_argument("--preflight-only", action="store_true", help="upload and wait for preflight, never publish")
    parser.add_argument("--allow-plaintext", action="store_true", help="allow plaintext HTTP to a non-loopback host explicitly authorized by the owner")
    parser.add_argument("--idempotency-key", default=None, help="override the content-derived key to force a distinct request")
    parser.add_argument("--platform-root", type=Path, default=None, help="optional local StudyHub checkout for a contract compatibility check")
    parser.add_argument("--timeout", type=int, default=180, help="preflight polling timeout in seconds")
    parser.add_argument("--report", type=Path, default=None, help="write a JSON publication report")
    args = parser.parse_args(argv)

    zip_path = args.zip.resolve()
    if not zip_path.is_file():
        print("zip not found: " + str(zip_path), file=sys.stderr)
        return 2
    package_sha = hashlib.sha256(zip_path.read_bytes()).hexdigest()

    credentials = {}
    if args.credentials:
        try:
            credentials = load_credentials(args.credentials)
        except PublishError as error:
            print(str(error), file=sys.stderr)
            return 2

    base = args.base or credentials.get("base") or ""
    if not base:
        print("missing --base (or a base entry in --credentials)", file=sys.stderr)
        return 2
    parsed = urllib.parse.urlsplit(base)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        print("invalid base URL: " + base, file=sys.stderr)
        return 2
    if parsed.scheme == "http" and parsed.hostname not in LOOPBACK_HOSTS and not args.allow_plaintext:
        print("refusing plaintext HTTP for a non-loopback host; use HTTPS, or pass --allow-plaintext for an explicitly authorized endpoint", file=sys.stderr)
        return 2

    reader_base = (args.reader_base or credentials.get("readerBase") or base).strip()
    reader_parsed = urllib.parse.urlsplit(reader_base)
    if reader_parsed.scheme not in ("http", "https") or not reader_parsed.hostname:
        print("invalid --reader-base URL: " + reader_base, file=sys.stderr)
        return 2
    if reader_parsed.scheme == "http" and reader_parsed.hostname not in LOOPBACK_HOSTS and not args.allow_plaintext:
        print("refusing plaintext HTTP for a non-loopback --reader-base; use HTTPS, or pass --allow-plaintext for an explicitly authorized endpoint", file=sys.stderr)
        return 2

    course_id = args.course_id.strip()
    try:
        uuid.UUID(course_id)
    except ValueError:
        print("invalid --course-id: " + course_id, file=sys.stderr)
        return 2
    if args.material_id and args.new_material:
        print("choose either --material-id or --new-material, not both", file=sys.stderr)
        return 2
    if args.material_id:
        material_id = args.material_id.strip()
        try:
            uuid.UUID(material_id)
        except ValueError:
            print("invalid --material-id: " + material_id, file=sys.stderr)
            return 2
        target_note = "explicit target (new version if it exists, new material otherwise)"
    elif args.new_material:
        material_id = new_material_id(package_sha, course_id, args.title)
        target_note = "new material (derived id)"
    else:
        print("ambiguous target: pass --material-id <uuid> (existing material, or a new UUID you chose) or --new-material", file=sys.stderr)
        return 2

    username = args.username or credentials.get("username") or ""
    password = os.environ.get(args.password_env) or credentials.get("password") or ""
    if not username:
        print("missing username: pass --username or put it in --credentials", file=sys.stderr)
        return 2
    if not password:
        print("missing password: set environment variable " + args.password_env + " or use --credentials", file=sys.stderr)
        return 2

    contract = {}
    if args.platform_root:
        try:
            sys.path.insert(0, str(Path(__file__).resolve().parent))
            import check_contract_sync as contracts
        except Exception as error:
            print("contract check unavailable: " + str(error), file=sys.stderr)
            return 2
        lines, problems, fingerprint = contracts.check_platform(args.platform_root, contracts.SKILL_ROOT)
        for line in lines:
            print("contract   " + line)
        if problems:
            for problem in problems:
                print("contract   FAIL " + problem, file=sys.stderr)
            print("platform contract is incompatible; not publishing", file=sys.stderr)
            return 2
        contract = {"fingerprint": fingerprint, "checked": True}
        print("contract   fingerprint " + fingerprint)

    upload_key = args.idempotency_key or derive_key("upload", package_sha, course_id, material_id, args.title, args.trust_mode)
    publish_key = args.idempotency_key or derive_key("publish", upload_key, args.trust_mode)

    client = Client(base)
    try:
        client.login(username, password)
        print("login      user=" + username + " base=" + client.base)
        health = client.health()
        if health.get("releaseId"):
            print("health     release=" + str(health.get("releaseId")) + " ok=" + str(health.get("ok")))

        previous = None
        status, material_body, _headers = client.json("GET", "/api/v1/materials/" + material_id)
        if status == 200 and isinstance(material_body, dict):
            current = material_body.get("currentVersion") or {}
            if current.get("id"):
                previous = {"id": current.get("id"), "entrypoint": current.get("entrypoint")}
                print("material   " + material_id + " existing currentVersion=" + str(current.get("id")))
        if not previous:
            print("material   " + material_id + " " + target_note)

        fields = {"courseId": course_id, "title": args.title, "materialId": material_id}
        if args.kind:
            fields["kind"] = args.kind
        status, job = client.upload(zip_path, fields, upload_key)
        if status == 409:
            raise PublishError("upload conflict (409): the idempotency key was already used for a different request; omit --idempotency-key to derive a fresh one from this package")
        if status in (401, 403):
            raise PublishError("upload rejected (" + str(status) + "): authentication or ownership problem")
        if status != 200:
            raise PublishError("upload rejected: " + str(status) + " " + str(job)[:400])
        import_id = job.get("id") if isinstance(job, dict) else None
        if not import_id:
            raise PublishError("upload response has no import id: " + str(job)[:300])
        print("import     " + str(import_id) + " state=" + str(job.get("state")))

        job = wait_for_preflight(client, import_id, timeout=args.timeout)
        report = job.get("report") or {}
        state = job.get("state")
        describe_preflight(report)
        if state not in ("ready", "published"):
            print("preflight " + str(state) + ": platform did not accept the package; nothing was published", file=sys.stderr)
            return 1

        if args.preflight_only:
            print("preflight-only: no publish performed; nothing changed on the platform")
            if args.report:
                args.report.parent.mkdir(parents=True, exist_ok=True)
                args.report.write_text(json.dumps({
                    "base": client.base,
                    "courseId": course_id,
                    "materialId": material_id,
                    "importId": import_id,
                    "state": state,
                    "entrypoint": report.get("entrypoint"),
                    "warnings": report.get("warnings") or [],
                    "errors": report.get("errors") or [],
                    "idempotency": {"upload": upload_key},
                }, ensure_ascii=False, indent=2), encoding="utf-8")
                print("report     " + str(args.report))
            return 0

        status, published, _headers = client.json(
            "POST",
            "/api/v1/imports/" + str(import_id) + "/publish",
            {"trustMode": args.trust_mode},
            {"Idempotency-Key": publish_key},
        )
        if status == 409:
            raise PublishError("publish conflict (409): " + str(published)[:300])
        if status != 200:
            raise PublishError("publish failed: " + str(status) + " " + str(published)[:400])
        material = published.get("material") or {}
        version = published.get("version") or {}
        material_id = material.get("id") or material_id
        version_id = version.get("id")
        if not version_id:
            raise PublishError("publish response missing version id: " + str(published)[:300])
        print("published  material=" + str(material_id) + " version=" + str(version_id) + " seq=" + str(version.get("sequence")))

        entry = report.get("entrypoint") or version.get("entrypoint") or "index.html"
        status, _headers, content = client._request("GET", content_path(material_id, version_id, entry))
        if status != 200:
            raise PublishError("readback entry failed: " + str(status))
        text = content.decode("utf-8", "replace")
        if args.trust_mode == "trusted-interactive":
            if "material-bridge.js?v=" not in text or "data-studyhub-bridge" not in text:
                raise PublishError("readback entry has no injected StudyHub bridge")
        if "isg-annotate.js" in text:
            raise PublishError("readback entry still injects the legacy annotate script")
        print("readback   entry=" + entry + " bytes=" + str(len(content)) + " sha256=" + hashlib.sha256(content).hexdigest()[:16])

        manifest = read_manifest(client, material_id, version_id)
        manifest_files = manifest.get("files") or []
        print("readback   manifest files=" + str(len(manifest_files)) + " entrypoint=" + str((manifest.get("material") or {}).get("entrypoint")))

        resources = verify_resources(client, material_id, version_id, manifest, zip_path)
        if resources["problems"]:
            for problem in resources["problems"][:6]:
                print("resource   FAIL " + problem, file=sys.stderr)
            raise PublishError("resource readback failed: " + str(len(resources["problems"])) + " problem(s)")
        print("readback   resources checked=" + str(resources["checked"]) + " problem(s)=" + str(len(resources["problems"])))

        status, units_body, _headers = client.json("GET", "/api/v1/materials/" + material_id + "/versions/" + version_id + "/units")
        if status != 200:
            raise PublishError("readback units failed: " + str(status) + " " + str(units_body)[:300])
        units = units_body.get("units") or []
        if not units:
            raise PublishError("readback units are empty")
        unit_ids = [unit.get("unitId") for unit in units]
        anchor_keys = [unit.get("anchorKey") for unit in units]
        if len(set(unit_ids)) != len(unit_ids) or len(set(anchor_keys)) != len(anchor_keys):
            raise PublishError("readback units contain duplicate ids or anchor keys")
        print("readback   units=" + str(len(units)))

        previous_readable = None
        if previous and previous.get("id") != version_id and previous.get("entrypoint"):
            status, _headers, old = client._request("GET", content_path(material_id, previous["id"], previous["entrypoint"]))
            previous_readable = status == 200 and bool(old)
            print("previous   version=" + str(previous["id"]) + " readable=" + str(previous_readable))
            if not previous_readable:
                raise PublishError("previous version is no longer readable: " + str(previous["id"]))

        url = reader_url(reader_base, material_id)
        link = check_reader_link(client, url)
        if link["ok"]:
            print("url        " + url)
            print("reader     verified HTTP " + str(link["status"]) + " " + str(link["contentType"]) + " (base=" + reader_base + ")")
        else:
            print("url        " + url + " (unverified)")
            detail = "HTTP " + str(link["status"]) if link.get("status") else str(link.get("error") or "no response")
            print("warning    reader link not verified (" + detail + "); upload/publish/readback succeeded but the link is not claimed readable", file=sys.stderr)
            print("warning    if the API host does not serve the web reader, pass --reader-base <web UI base>", file=sys.stderr)
        if args.report:
            args.report.parent.mkdir(parents=True, exist_ok=True)
            args.report.write_text(json.dumps({
                "base": client.base,
                "releaseId": health.get("releaseId"),
                "contract": contract,
                "courseId": course_id,
                "materialId": material_id,
                "versionId": version_id,
                "sequence": version.get("sequence"),
                "entrypoint": entry,
                "url": url,
                "readerBase": reader_base,
                "readerUrlVerified": link["ok"],
                "readerUrlStatus": link["status"],
                "readerUrlContentType": link["contentType"],
                "units": len(units),
                "manifestFiles": len(manifest_files),
                "resourcesChecked": resources["checked"],
                "previousVersionId": previous.get("id") if previous else None,
                "previousVersionReadable": previous_readable,
                "bytes": len(content),
                "sha256": hashlib.sha256(content).hexdigest(),
                "warnings": report.get("warnings") or [],
                "idempotency": {"upload": upload_key, "publish": publish_key},
            }, ensure_ascii=False, indent=2), encoding="utf-8")
            print("report     " + str(args.report))
        return 0
    except (PublishError, urllib.error.URLError, TimeoutError, OSError) as error:
        print("publish failed: " + str(error), file=sys.stderr)
        print("retry note: the same command reuses the content-derived idempotency key, so a retry replays the same job/version", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
