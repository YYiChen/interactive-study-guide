#!/usr/bin/env python3
"""Regression tests for package_material.py and check_page.js --platform."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
PACKAGE = ROOT / "core/scripts/package_material.py"
PUBLISH = ROOT / "core/scripts/publish_material.py"
CHECKER = ROOT / "core/scripts/check_page.js"
FIXTURE = Path(__file__).resolve().parent / "fixtures/platform"


def run(args: list[str], cwd: Path, env_extra: dict | None = None) -> subprocess.CompletedProcess:
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    env.update(env_extra or {})
    return subprocess.run(args, cwd=cwd, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace")


class PlatformToolsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / "pkg"
        shutil.copytree(FIXTURE, self.root)

    def tearDown(self):
        self.tmp.cleanup()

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
        dummy = Path(self.tmp.name) / "dummy.zip"
        with zipfile.ZipFile(dummy, "w") as archive:
            archive.writestr("handwritten.html", "<html></html>")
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
        made = run(
            [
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
            ],
            self.root,
        )
        self.assertEqual(made.returncode, 0, made.stderr + made.stdout)
        data = json.loads(manifest.read_text(encoding="utf-8"))
        data["files"][0]["sha256"] = "0" * 64
        manifest.write_text(json.dumps(data), encoding="utf-8")
        check = run(["node", str(CHECKER), str(self.root / "handwritten.html"), "--platform", "--manifest", str(manifest)], self.root)
        self.assertEqual(check.returncode, 1, check.stdout + check.stderr)
        self.assertIn("sha256 mismatch", check.stdout)


if __name__ == "__main__":
    unittest.main()
