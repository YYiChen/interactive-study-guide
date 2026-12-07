#!/usr/bin/env python3
"""Collect an HTML study page and its local assets; optionally write a StudyHub package.

Default is a dry-run report: files, missing references, external runtime links,
size, heading units and duplicate anchors. Nothing is uploaded.

Usage:
    python core/scripts/package_material.py site/index.html
    python core/scripts/package_material.py site/index.html --write out.zip
    python core/scripts/package_material.py site/index.html --write out.zip --manifest manifest.json \
        --course-code DEMO101 --course-title "Demo course" --material-title "Demo guide" \
        --material-id <existing material UUID, or a new UUID you chose>

The manifest follows core/assets/material-manifest.schema.json (StudyHub contract v1).
Pass --material-id for an explicit target: an existing material UUID (new version) or a
UUID chosen for a new material. Without it the manifest gets a random id and a warning is
printed, because a retry would otherwise target a different material.
build.generatorVersion defaults to the version in this skill's SKILL.md.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import mimetypes
import re
import sys
import uuid
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import unquote, urlsplit

SKILL_ROOT = Path(__file__).resolve().parents[2]
VERSION_RE = re.compile(r"^version:\s*['\"]?([0-9][^'\"\s]*)", re.M)


def skill_version() -> str:
    """Version from SKILL.md frontmatter: the default build.generatorVersion."""
    try:
        text = (SKILL_ROOT / "SKILL.md").read_text(encoding="utf-8")
    except OSError:
        return "unknown"
    match = VERSION_RE.search(text)
    return match.group(1) if match else "unknown"


REF_RE = re.compile(r'(src|href|poster|data-src)\s*=\s*"([^"]*)"', re.I)
SRCSET_RE = re.compile(r'srcset\s*=\s*"([^"]*)"', re.I)
CSS_URL_RE = re.compile(r'url\(\s*["\']?([^"\')]+)["\']?\s*\)', re.I)
CSS_IMPORT_RE = re.compile(r'@import\s+(?:url\()?["\']([^"\']+)["\']', re.I)
HEADING_RE = re.compile(r"<h([1-4])((?:\s[^>]*)?)>(.*?)</h\1>", re.S | re.I)
TAG_RE = re.compile(r"<[^>]+>")
HTML_SUFFIXES = {".html", ".htm"}
RESOURCE_ATTRS = {"src", "poster", "data-src", "href", "srcset"}


def is_external(url: str) -> bool:
    raw = url.strip()
    return (
        not raw
        or raw.startswith(("#", "data:", "mailto:", "tel:", "blob:", "javascript:"))
        or raw.startswith(("http://", "https://", "//"))
        or raw.startswith("file://")
        or re.match(r"^[A-Za-z]:[\\/]", raw) is not None
    )


def clean_url(url: str) -> str:
    return unquote(urlsplit(url.strip()).path)


def resolve_ref(page: Path, url: str) -> Path | None:
    if is_external(url):
        return None
    raw = clean_url(url)
    if not raw or raw.startswith("/"):
        return None
    return (page.parent / raw).resolve()


def collect_css_refs(css_path: Path) -> list[Path]:
    try:
        text = css_path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return []
    found: list[Path] = []
    for match in CSS_URL_RE.finditer(text):
        path = resolve_ref(css_path, match.group(1))
        if path:
            found.append(path)
    for match in CSS_IMPORT_RE.finditer(text):
        path = resolve_ref(css_path, match.group(1))
        if path:
            found.append(path)
    return found


def collect_from_html(html_path: Path) -> tuple[list[Path], list[str]]:
    try:
        text = html_path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return [], []
    found: list[Path] = []
    external: list[str] = []
    for match in REF_RE.finditer(text):
        attr, url = match.group(1).lower(), match.group(2)
        if attr not in RESOURCE_ATTRS:
            continue
        if is_external(url):
            if url.strip().startswith(("http://", "https://")) and attr in {"src", "href"}:
                external.append(url.strip())
            continue
        path = resolve_ref(html_path, url)
        if path:
            found.append(path)
    for match in SRCSET_RE.finditer(text):
        for part in match.group(1).split(","):
            url = part.strip().split(" ")[0]
            if is_external(url):
                continue
            path = resolve_ref(html_path, url)
            if path:
                found.append(path)
    return found, external


def choose_root(page: Path, refs: list[Path]) -> Path:
    root = page.parent
    for ref in refs:
        try:
            ref.relative_to(root)
        except ValueError:
            while True:
                if root.parent == root:
                    return page.parent
                root = root.parent
                try:
                    page.relative_to(root)
                    ref.relative_to(root)
                    break
                except ValueError:
                    continue
    return root


def build_collection(entry: Path) -> tuple[Path, list[Path], list[str], list[str]]:
    refs, external = collect_from_html(entry)
    root = choose_root(entry, refs)
    seen: dict[Path, None] = {}
    queue = [entry, *refs]
    missing: list[str] = []
    while queue:
        path = queue.pop(0)
        if path in seen:
            continue
        if not path.is_file():
            missing.append(str(path))
            continue
        seen[path] = None
        suffix = path.suffix.lower()
        if suffix in HTML_SUFFIXES:
            child_refs, child_external = collect_from_html(path)
            external.extend(child_external)
            for child in child_refs:
                if child not in seen:
                    queue.append(child)
        elif suffix == ".css":
            for child in collect_css_refs(path):
                if child not in seen:
                    queue.append(child)
    return root, list(seen.keys()), missing, sorted(set(external))


def sha256_of(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def norm_text(fragment: str) -> str:
    text = TAG_RE.sub(" ", fragment)
    text = (
        text.replace("&nbsp;", " ")
        .replace("&amp;", "&")
        .replace("&lt;", "<")
        .replace("&gt;", ">")
        .replace("&quot;", '"')
    )
    return re.sub(r"\s+", " ", text).strip()


def heading_units(entry: Path, root: Path) -> tuple[list[dict], list[str]]:
    """Mirror StudyHub's heading anchor derivation so the manifest previews real units."""
    page = entry.relative_to(root).as_posix()
    html = entry.read_text(encoding="utf-8", errors="ignore")
    units: list[dict] = []
    keys: list[str] = []
    seen: dict[str, int] = {}
    for match in HEADING_RE.finditer(html):
        level, attrs, inner = match.group(1), match.group(2) or "", match.group(3)
        label = norm_text(inner)[:200] or f"H{level}"
        key_match = re.search(r'data-isg-anchor\s*=\s*"([^"]*)"', attrs)
        id_match = re.search(r'\bid\s*=\s*"([^"]*)"', attrs)
        if key_match:
            anchor = key_match.group(1)
        else:
            base = f"heading:{label}"
            count = seen.get(base, 0)
            seen[base] = count + 1
            anchor = base if count == 0 else f"{base}#{count + 1}"
        element_id = id_match.group(1) if id_match else "isg-h-" + hashlib.sha1((page + anchor).encode()).hexdigest()[:6]
        keys.append(anchor)
        units.append(
            {
                "id": str(uuid.uuid5(uuid.NAMESPACE_URL, f"studyhub-unit:{page}:{anchor}")),
                "page": page,
                "selector": "#" + element_id,
                "label": label,
                "anchorKey": anchor,
                "level": int(level),
            }
        )
    dup = sorted({key for key in keys if keys.count(key) > 1})
    return units, dup


def role_of(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix in HTML_SUFFIXES:
        return "html"
    if suffix == ".css":
        return "css"
    if suffix == ".js":
        return "js"
    if suffix in {".woff", ".woff2", ".ttf", ".otf"}:
        return "font"
    if suffix in {".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".ico"}:
        return "image"
    if suffix in {".mml", ".tex"}:
        return "math"
    return "other"


def mime_of(path: Path) -> str:
    mime, _ = mimetypes.guess_type(path.name)
    if mime:
        return mime
    return "application/octet-stream"


def make_manifest(args, entry: Path, root: Path, files: list[Path], units: list[dict], external: list[str]) -> dict:
    entrypoint = args.entrypoint or entry.relative_to(root).as_posix()
    course_id = args.course_id or "00000000-0000-0000-0000-000000000000"
    material_id = args.material_id or str(uuid.uuid4())
    uuid.UUID(course_id)
    uuid.UUID(material_id)
    return {
        "manifestVersion": 1,
        "course": {"id": course_id, "code": args.course_code, "title": args.course_title},
        "material": {
            "id": material_id,
            "title": args.material_title,
            "kind": args.kind,
            "entrypoint": entrypoint,
            "language": args.language,
            "adapter": args.adapter,
        },
        "build": {
            "sourceRevision": args.source_revision or "local",
            "generator": "interactive-study-guide",
            "generatorVersion": args.generator_version or skill_version(),
            "createdAt": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        },
        "capabilities": ["outline", "selection", "clip-text", "clip-math", "clip-figure", "navigate"],
        "units": [
            {key: unit[key] for key in ("id", "page", "selector", "label", "anchorKey")}
            for unit in units
        ],
        "files": [
            {
                "path": path.relative_to(root).as_posix(),
                "sha256": sha256_of(path),
                "bytes": path.stat().st_size,
                "mime": mime_of(path),
                "role": role_of(path),
            }
            for path in files
        ],
        "externalLinks": [{"url": url, "purpose": "resource"} for url in external],
        "trustMode": args.trust_mode,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Dry-run or package an HTML study page for StudyHub import.")
    parser.add_argument("entry", type=Path, help="entry HTML file")
    parser.add_argument("--write", type=Path, default=None, help="write ZIP to this path (omitted = dry-run)")
    parser.add_argument("--root", type=Path, default=None, help="override the package root")
    parser.add_argument("--entrypoint", default=None, help="entrypoint path inside the package")
    parser.add_argument("--manifest", type=Path, default=None, help="write material manifest JSON")
    parser.add_argument("--course-id", default=None, help="course UUID (default zero UUID)")
    parser.add_argument("--course-code", default="", help="course code for the manifest")
    parser.add_argument("--course-title", default="", help="course title for the manifest")
    parser.add_argument("--material-id", default=None, help="explicit target: existing material UUID (new version) or a new UUID")
    parser.add_argument("--material-title", default="", help="material title for the manifest")
    parser.add_argument("--kind", default="ai-guide", choices=["ai-guide", "personal-html", "derived-note"])
    parser.add_argument("--language", default="zh")
    parser.add_argument("--adapter", default="interactive-study-guide-v1", choices=["interactive-study-guide-v1", "generic-html-v1"])
    parser.add_argument("--source-revision", default="")
    parser.add_argument("--generator-version", default=None, help="build.generatorVersion (default: the version in SKILL.md)")
    parser.add_argument("--trust-mode", default="trusted-interactive", choices=["trusted-interactive", "quarantined-preview"])
    parser.add_argument("--list", action="store_true", help="list every packaged file")
    args = parser.parse_args(argv)

    entry = args.entry.resolve()
    if not entry.is_file():
        print(f"entry not found: {entry}", file=sys.stderr)
        return 2
    root, files, missing, external = build_collection(entry)
    if args.root:
        root = args.root.resolve()
    units, dup_anchors = heading_units(entry, root)
    total = sum(path.stat().st_size for path in files)

    print(f"root       {root}")
    print(f"entrypoint {args.entrypoint or entry.relative_to(root).as_posix()}")
    print(f"files      {len(files)} ({total / 1024 / 1024:.2f} MiB uncompressed)")
    print(f"units      {len(units)} heading(s), {len(dup_anchors)} duplicate anchorKey")
    for unit in units[:8]:
        print(f"  H{unit['level']} {unit['anchorKey']} -> {unit['selector']}")
    if len(units) > 8:
        print(f"  ... {len(units) - 8} more")
    if args.list:
        for path in files:
            print(f"  {path.relative_to(root).as_posix()}")
    if external:
        print("external runtime links:")
        for url in external[:20]:
            print(f"  {url}")
    if missing:
        print("missing references:", file=sys.stderr)
        for item in missing[:40]:
            print(f"  {item}", file=sys.stderr)
    if dup_anchors:
        print("duplicate anchors: " + ", ".join(dup_anchors), file=sys.stderr)

    manifest = None
    if args.manifest:
        missing_meta = [
            name
            for name, value in (
                ("--course-code", args.course_code),
                ("--course-title", args.course_title),
                ("--material-title", args.material_title),
            )
            if not value
        ]
        if missing_meta:
            print("manifest requires: " + ", ".join(missing_meta), file=sys.stderr)
            return 2
        manifest = make_manifest(args, entry, root, files, units, external)
        args.manifest.parent.mkdir(parents=True, exist_ok=True)
        args.manifest.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"manifest   {args.manifest}")
        print(f"material-id {manifest['material']['id']}")
        if not args.material_id:
            print(
                "warning    no --material-id given: this manifest uses a random material id; a retry would target a different material",
                file=sys.stderr,
            )

    if args.write:
        args.write.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(args.write, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
            for path in files:
                archive.write(path, path.relative_to(root).as_posix())
            if manifest is not None:
                archive.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2))
        print(f"zip        {args.write} ({args.write.stat().st_size / 1024 / 1024:.2f} MiB)")
    else:
        print("dry-run    no zip written (use --write <path>)")

    return 1 if missing or dup_anchors else 0


if __name__ == "__main__":
    raise SystemExit(main())
