#!/usr/bin/env python3
"""Regression tests for package_material.py, publish_material.py and check_contract_sync.py."""

from __future__ import annotations

import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
PACKAGE = ROOT / "core/scripts/package_material.py"
PUBLISH = ROOT / "core/scripts/publish_material.py"
CHECKER = ROOT / "core/scripts/check_page.js"
CONTRACT = ROOT / "core/scripts/check_contract_sync.py"
SKILL_MD = ROOT / "SKILL.md"
FIXTURE = Path(__file__).resolve().parent / "fixtures/platform"
PLATFORM_ROOT = Path("C:/Projects/StudyHub-Dev/platform")
UUID = "00000000-0000-4000-8000-000000000000"


def run(args: list[str], cwd: Path, env_extra: dict | None = None) -> subprocess.CompletedProcess:
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    env.update(env_extra or {})
    return subprocess.run(args, cwd=cwd, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace")


def load_script(path: Path):
    spec = importlib.util.spec_from_file_location(path.stem, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def openapi_method_lines(indent: int, method: str, special: str | None = None) -> list[str]:
    pad = " " * indent
    lines = [pad + method + ":"]
    if special == "multipart":
        lines += [
            pad + "  requestBody:",
            pad + "    content:",
            pad + "      multipart/form-data:",
            pad + "        schema:",
            pad + "          type: object",
            pad + "          required: [file]",
            pad + "          properties:",
            pad + "            file:",
            pad + "              type: string",
            pad + "              format: binary",
        ]
    elif special == "trust":
        lines += [
            pad + "  requestBody:",
            pad + "    content:",
            pad + "      application/json:",
            pad + "        schema:",
            pad + "          type: object",
            pad + "          properties:",
            pad + "            trustMode:",
            pad + "              type: string",
        ]
    lines += [pad + "  responses:", pad + '    "200":', pad + "      description: ok"]
    return lines


def openapi_text(drop: tuple[str, str] | None = None) -> str:
    lines = ["openapi: 3.0.3", "info:", "  title: fake publish contract", '  version: "1"', "paths:"]
    routes = {
        "/session": ["get"],
        "/session/login": ["post"],
        "/imports": ["post"],
        "/imports/{id}": ["get"],
        "/imports/{id}/publish": ["post"],
        "/materials/{id}": ["get"],
        "/materials/{id}/versions": ["get"],
        "/materials/{id}/versions/{versionId}/manifest": ["get"],
        "/materials/{id}/versions/{versionId}/units": ["get"],
    }
    for route, methods in routes.items():
        kept = [method for method in methods if (route, method) != drop]
        if not kept:
            continue
        lines.append("  " + route + ":")
        for method in kept:
            if (route, method) == ("/imports", "post"):
                special = "multipart"
            elif (route, method) == ("/imports/{id}/publish", "post"):
                special = "trust"
            else:
                special = None
            lines += openapi_method_lines(4, method, special)
    return "\n".join(lines) + "\n"


def fake_platform(base: Path, *, drop=None, manifest_version=None, extra_required=None) -> Path:
    contracts = base / "contracts"
    contracts.mkdir(parents=True)
    schema = json.loads((ROOT / "core/assets/material-manifest.schema.json").read_text(encoding="utf-8"))
    if manifest_version is not None:
        schema["properties"]["manifestVersion"]["const"] = manifest_version
    if extra_required:
        schema.setdefault("required", []).append(extra_required)
    (contracts / "material-manifest.schema.json").write_text(json.dumps(schema), encoding="utf-8")
    (contracts / "openapi.yaml").write_text(openapi_text(drop), encoding="utf-8")
    return base


class PlatformToolsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / "pkg"
        shutil.copytree(FIXTURE, self.root)

    def tearDown(self):
        self.tmp.cleanup()

    def make_zip(self) -> Path:
        dummy = Path(self.tmp.name) / "dummy.zip"
        with zipfile.ZipFile(dummy, "w") as archive:
            archive.writestr("index.html", "<html></html>")
        return dummy

    def package_manifest(self, manifest: Path, material_id: str | None = None) -> subprocess.CompletedProcess:
        args = [
            sys.executable,
            str(PACKAGE),
            str(self.root / "handwritten.html"),
            "--manifest",
            str(manifest),
            "--course-code",
            "DEMO101",
            "--course-title",
            "Demo course",
            "--material-title",
            "Handwritten sample",
        ]
        if material_id:
            args += ["--material-id", material_id]
        return run(args, self.root)

    def test_package_and_manifest_roundtrip(self):
        out = Path(self.tmp.name) / "out.zip"
        manifest = self.root / "manifest.json"
        result = run(
            [
                sys.executable,
                str(PACKAGE),
                str(self.root / "handwritten.html"),
                "--write",
                str(out),
                "--manifest",
                str(manifest),
                "--course-code",
                "DEMO101",
                "--course-title",
                "Demo course",
                "--material-title",
                "Handwritten sample",
            ],
            self.root,
        )
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        data = json.loads(manifest.read_text(encoding="utf-8"))
        self.assertEqual(data["manifestVersion"], 1)
        self.assertEqual(len(data["units"]), 3)
        self.assertEqual(len(data["files"]), 3)
        self.assertTrue(all(len(item["sha256"]) == 64 for item in data["files"]))
        with zipfile.ZipFile(out) as archive:
            self.assertIn("manifest.json", archive.namelist())
            self.assertIn("handwritten.html", archive.namelist())

        check = run(["node", str(CHECKER), str(self.root / "handwritten.html"), "--platform", "--manifest", str(manifest)], self.root)
        self.assertEqual(check.returncode, 0, check.stdout + check.stderr)
        self.assertIn("manifest checked: 3 unit(s), 3 file(s)", check.stdout)

    def test_duplicate_anchor_fails_platform_check(self):
        page = self.root / "handwritten.html"
        page.write_text(page.read_text(encoding="utf-8").replace('data-isg-anchor="model"', 'data-isg-anchor="intro"'), encoding="utf-8")
        check = run(["node", str(CHECKER), str(page), "--platform"], self.root)
        self.assertEqual(check.returncode, 1, check.stdout + check.stderr)
        self.assertIn("duplicate data-isg-anchor", check.stdout)

    def test_missing_resource_fails_package(self):
        page = self.root / "handwritten.html"
        page.write_text(page.read_text(encoding="utf-8") + '\n<img src="missing.png" alt="x">\n', encoding="utf-8")
        result = run(
            [
                sys.executable,
                str(PACKAGE),
                str(page),
                "--course-code",
                "DEMO101",
                "--course-title",
                "Demo course",
                "--material-title",
                "Handwritten sample",
            ],
            self.root,
        )
        self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("missing references", (result.stdout + result.stderr).lower())

    def test_publish_refuses_plaintext_public_base(self):
        dummy = self.make_zip()
        common = [
            sys.executable,
            str(PUBLISH),
            "--zip",
            str(dummy),
            "--course-id",
            "00000000-0000-0000-0000-000000000000",
            "--title",
            "sample",
            "--username",
            "owner",
        ]
        public = run(common + ["--base", "http://example.com"], self.root, {"STUDYHUB_PASSWORD": "x"})
        self.assertEqual(public.returncode, 2, public.stdout + public.stderr)
        self.assertIn("refusing plaintext HTTP", public.stderr)
        invalid = run(common + ["--base", "ftp://example.com"], self.root, {"STUDYHUB_PASSWORD": "x"})
        self.assertEqual(invalid.returncode, 2, invalid.stdout + invalid.stderr)
        self.assertIn("invalid base URL", invalid.stderr)

    def test_anchor_keys_with_apostrophes_are_not_truncated(self):
        page = self.root / "handwritten.html"
        html = page.read_text(encoding="utf-8")
        html = html.replace('data-isg-anchor="intro"', 'data-isg-anchor="heading:it\'s intro"')
        html = html.replace('data-isg-anchor="model"', 'data-isg-anchor="heading:it\'s model"')
        page.write_text(html, encoding="utf-8")
        check = run(["node", str(CHECKER), str(page), "--platform"], self.root)
        self.assertEqual(check.returncode, 0, check.stdout + check.stderr)
        self.assertNotIn("duplicate data-isg-anchor", check.stdout)

    def test_manifest_hash_drift_fails(self):
        manifest = self.root / "manifest.json"
        made = self.package_manifest(manifest)
        self.assertEqual(made.returncode, 0, made.stderr + made.stdout)
        data = json.loads(manifest.read_text(encoding="utf-8"))
        data["files"][0]["sha256"] = "0" * 64
        manifest.write_text(json.dumps(data), encoding="utf-8")
        check = run(["node", str(CHECKER), str(self.root / "handwritten.html"), "--platform", "--manifest", str(manifest)], self.root)
        self.assertEqual(check.returncode, 1, check.stdout + check.stderr)
        self.assertIn("sha256 mismatch", check.stdout)

    def test_contract_checker_local_ok(self):
        result = run([sys.executable, str(CONTRACT)], ROOT)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("OK     local manifest schema", result.stdout)
        self.assertIn("note   pass --platform", result.stdout)

    def test_contract_checker_flags_example_version_drift(self):
        skill = Path(self.tmp.name) / "skill"
        shutil.copytree(ROOT / "core/assets", skill / "core/assets")
        example_path = skill / "core/assets/material-manifest.example.json"
        example = json.loads(example_path.read_text(encoding="utf-8"))
        example["manifestVersion"] = 2
        example_path.write_text(json.dumps(example), encoding="utf-8")
        module = load_script(CONTRACT)
        _lines, problems = module.check_local(skill)
        self.assertTrue(any("manifestVersion" in problem for problem in problems), problems)

    def test_contract_platform_compatible(self):
        platform = fake_platform(Path(self.tmp.name) / "platform")
        module = load_script(CONTRACT)
        lines, problems, fingerprint = module.check_platform(platform, ROOT)
        self.assertEqual(problems, [])
        self.assertTrue(fingerprint.startswith("sha256:"), fingerprint)
        self.assertTrue(any("publish operations" in line for line in lines), lines)

    def test_contract_platform_missing_publish_operation(self):
        platform = fake_platform(Path(self.tmp.name) / "platform", drop=("/imports/{id}/publish", "post"))
        module = load_script(CONTRACT)
        _lines, problems, _fingerprint = module.check_platform(platform, ROOT)
        self.assertTrue(any("POST /imports/{id}/publish" in problem for problem in problems), problems)

    def test_contract_platform_extra_required_field(self):
        platform = fake_platform(Path(self.tmp.name) / "platform", extra_required="signature")
        module = load_script(CONTRACT)
        _lines, problems, _fingerprint = module.check_platform(platform, ROOT)
        self.assertTrue(any("signature" in problem for problem in problems), problems)

    def test_contract_platform_manifest_version_drift(self):
        platform = fake_platform(Path(self.tmp.name) / "platform", manifest_version=2)
        module = load_script(CONTRACT)
        _lines, problems, _fingerprint = module.check_platform(platform, ROOT)
        self.assertTrue(any("manifestVersion" in problem for problem in problems), problems)

    def test_publish_requires_explicit_target(self):
        dummy = self.make_zip()
        result = run(
            [sys.executable, str(PUBLISH), "--zip", str(dummy), "--course-id", UUID, "--title", "sample", "--username", "owner", "--base", "http://127.0.0.1:9"],
            self.root,
            {"STUDYHUB_PASSWORD": "x"},
        )
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn("ambiguous target", result.stderr)

    def test_publish_credentials_are_not_printed(self):
        dummy = self.make_zip()
        secret = "s3cret-do-not-print-4412"
        credentials = Path(self.tmp.name) / "private" / "credentials.json"
        credentials.parent.mkdir(parents=True, exist_ok=True)
        credentials.write_text(json.dumps({"base": "http://127.0.0.1:9", "username": "owner", "password": secret}), encoding="utf-8")
        result = run(
            [sys.executable, str(PUBLISH), "--zip", str(dummy), "--course-id", UUID, "--material-id", UUID, "--title", "sample", "--credentials", str(credentials)],
            self.root,
        )
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("publish failed", result.stderr)
        self.assertNotIn(secret, result.stdout + result.stderr)

    def test_publish_derives_deterministic_ids(self):
        module = load_script(PUBLISH)
        first = module.derive_key("upload", "abc", "course", "material")
        second = module.derive_key("upload", "abc", "course", "material")
        self.assertEqual(first, second)
        self.assertNotEqual(first, module.derive_key("upload", "abc", "course", "other"))
        material = module.new_material_id("f" * 64, UUID, "Demo guide")
        self.assertEqual(material, module.new_material_id("f" * 64, UUID, "Demo guide"))
        self.assertEqual(len(material), 36)

    def test_package_generator_version_comes_from_skill(self):
        manifest = self.root / "manifest.json"
        result = self.package_manifest(manifest, material_id=UUID)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        data = json.loads(manifest.read_text(encoding="utf-8"))
        skill_version = ""
        for line in SKILL_MD.read_text(encoding="utf-8").splitlines()[:10]:
            if line.startswith("version:"):
                skill_version = line.split(":", 1)[1].strip()
        self.assertEqual(data["build"]["generatorVersion"], skill_version)
        self.assertEqual(data["material"]["id"], UUID)
        self.assertIn(UUID, result.stdout)
        self.assertNotIn("random material id", result.stderr)

    def test_package_warns_about_random_material_id(self):
        manifest = self.root / "manifest.json"
        result = self.package_manifest(manifest)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("random material id", result.stderr)
        data = json.loads(manifest.read_text(encoding="utf-8"))
        self.assertNotEqual(data["material"]["id"], UUID)
        self.assertEqual(len(data["material"]["id"]), 36)

    def test_reader_url_uses_web_ui_base(self):
        module = load_script(PUBLISH)
        self.assertEqual(module.reader_url("http://127.0.0.1:55173/", UUID), "http://127.0.0.1:55173/read/" + UUID)
        self.assertEqual(module.reader_url("https://note.example.com", UUID), "https://note.example.com/read/" + UUID)

    def test_reader_page_status_rejects_non_spa_responses(self):
        module = load_script(PUBLISH)
        page = b'<html><body><div id="root"></div></body></html>'
        self.assertTrue(module.reader_page_status(200, {"Content-Type": "text/html; charset=utf-8"}, page)["ok"])
        self.assertFalse(module.reader_page_status(404, {"Content-Type": "text/html"}, page)["ok"])
        self.assertFalse(module.reader_page_status(200, {"Content-Type": "text/html"}, b"<html>Page not found</html>")["ok"])

    def test_reader_link_verifies_against_separate_ui_origin(self):
        module = load_script(PUBLISH)

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                body = b'<html><body><div id="root"></div></body></html>'
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args):
                pass

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            client = module.Client("http://127.0.0.1:9")
            url = "http://127.0.0.1:" + str(server.server_port) + "/read/" + UUID
            result = module.check_reader_link(client, url)
            self.assertTrue(result["ok"], result)
            self.assertEqual(result["status"], 200)
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=5)

    def test_publish_refuses_plaintext_public_reader_base(self):
        dummy = self.make_zip()
        common = [
            sys.executable,
            str(PUBLISH),
            "--zip",
            str(dummy),
            "--course-id",
            UUID,
            "--material-id",
            UUID,
            "--title",
            "sample",
            "--username",
            "owner",
            "--base",
            "http://127.0.0.1:9",
        ]
        public = run(common + ["--reader-base", "http://example.com"], self.root, {"STUDYHUB_PASSWORD": "x"})
        self.assertEqual(public.returncode, 2, public.stdout + public.stderr)
        self.assertIn("refusing plaintext HTTP", public.stderr)
        invalid = run(common + ["--reader-base", "ftp://example.com"], self.root, {"STUDYHUB_PASSWORD": "x"})
        self.assertEqual(invalid.returncode, 2, invalid.stdout + invalid.stderr)
        self.assertIn("invalid --reader-base", invalid.stderr)

    @unittest.skipUnless((PLATFORM_ROOT / "contracts").is_dir(), "local StudyHub checkout not present")
    def test_contract_checker_against_local_platform(self):
        result = run([sys.executable, str(CONTRACT), "--platform", str(PLATFORM_ROOT)], ROOT)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("compatible with platform publish contract", result.stdout)


if __name__ == "__main__":
    unittest.main()
