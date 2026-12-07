#!/usr/bin/env python3
"""Check that this skill's publish side is still compatible with the StudyHub publish contract.

This is a compatibility check, not a hash lock. The platform may change contract files
without breaking the skill (optional fields, wording, bridge internals); a changed hash
alone is not a failure. The check fails only when something the packager or the publisher
actually depends on changes:

  * the material-manifest contract (manifestVersion, required fields, enums, hashes)
  * the HTTP operations publish_material.py calls (REQUIRED_OPERATIONS below)
  * this skill's own vendor copy and example staying self-consistent

Usage:
    python core/scripts/check_contract_sync.py
    python core/scripts/check_contract_sync.py --platform <StudyHub repo root>

Exit 0 = compatible; 1 = incompatible or missing files. The platform keeps its own
internal contract tests; this script never runs them and never copies platform source.
Platform checkout paths and deployed URLs are task/environment inputs, not skill constants.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

MANIFEST_VERSION = 1
TOP_LEVEL_REQUIRED = ("manifestVersion", "course", "material", "build", "capabilities", "units", "files")
TOP_LEVEL_EMITTED = TOP_LEVEL_REQUIRED + ("externalLinks", "trustMode")
COURSE_FIELDS = {"id", "code", "title"}
MATERIAL_FIELDS = {"id", "title", "kind", "entrypoint", "language", "adapter"}
MATERIAL_OPTIONAL = {"derivedFromNoteId"}
BUILD_FIELDS = {"sourceRevision", "generator", "generatorVersion", "createdAt"}
CAPABILITIES = ("outline", "selection", "clip-text", "clip-math", "clip-figure", "navigate")
UNIT_FIELDS = {"id", "page", "selector", "label", "anchorKey"}
FILE_FIELDS = {"path", "sha256", "bytes", "mime", "role"}
FILE_ROLES = {"html", "css", "js", "font", "image", "math", "other"}
MATERIAL_KINDS = {"ai-guide", "personal-html", "derived-note"}
ADAPTERS = {"interactive-study-guide-v1", "generic-html-v1"}
TRUST_MODES = {"trusted-interactive", "quarantined-preview"}
SHA256_PATTERN = "^[0-9a-f]{64}$"
REL_PATH_SAMPLES = ("index.html", "site/page-2.html", "assets/diagram.svg")
REQUIRED_OPERATIONS = (
    ("/session", "get"),
    ("/session/login", "post"),
    ("/imports", "post"),
    ("/imports/{id}", "get"),
    ("/imports/{id}/publish", "post"),
    ("/materials/{id}", "get"),
    ("/materials/{id}/versions", "get"),
    ("/materials/{id}/versions/{versionId}/manifest", "get"),
    ("/materials/{id}/versions/{versionId}/units", "get"),
)

SKILL_ROOT = Path(__file__).resolve().parents[2]


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def props(node) -> dict:
    return node.get("properties") or {} if isinstance(node, dict) else {}


def items_of(node) -> dict:
    return node.get("items") or {} if isinstance(node, dict) else {}


def required(node) -> set:
    return {item for item in (node.get("required") or []) if isinstance(item, str)} if isinstance(node, dict) else set()


def enum_of(node) -> set:
    if not isinstance(node, dict):
        return set()
    return {item for item in (node.get("enum") or []) if isinstance(item, str)}


def load_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def parse_openapi_operations(text: str) -> dict:
    """Return {path: {method}} from the paths section of a simple OpenAPI YAML file."""
    operations: dict = {}
    in_paths = False
    current = None
    for raw in text.splitlines():
        if not in_paths:
            if raw.strip() == "paths:":
                in_paths = True
            continue
        line = raw.rstrip()
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        indent = len(line) - len(line.lstrip(" "))
        stripped = line.strip()
        if indent == 2 and stripped.endswith(":") and stripped.startswith("/"):
            current = stripped[:-1]
            operations.setdefault(current, set())
            continue
        if indent == 2 and stripped.endswith(":"):
            break
        if current is not None and indent == 4:
            match = re.match(r"^(get|post|put|patch|delete|head|options):$", stripped)
            if match:
                operations[current].add(match.group(1))
    return operations


def openapi_block(text: str, path: str) -> str:
    lines = text.splitlines()
    start = None
    for index, line in enumerate(lines):
        if line.startswith("  " + path + ":"):
            start = index
            break
    if start is None:
        return ""
    end = len(lines)
    for index in range(start + 1, len(lines)):
        line = lines[index]
        indent = len(line) - len(line.lstrip(" "))
        if indent == 2 and line.strip().startswith("/"):
            end = index
            break
    return "\n".join(lines[start:end])


def check_local(skill_root: Path = SKILL_ROOT) -> tuple:
    """Validate the vendored schema and example this skill ships. Returns (ok_lines, problems)."""
    lines: list = []
    problems: list = []
    schema_path = skill_root / "core/assets/material-manifest.schema.json"
    example_path = skill_root / "core/assets/material-manifest.example.json"
    if not schema_path.is_file():
        return lines, ["MISSING core/assets/material-manifest.schema.json"]
    if not example_path.is_file():
        return lines, ["MISSING core/assets/material-manifest.example.json"]
    try:
        schema = load_json(schema_path)
        example = load_json(example_path)
    except (OSError, json.JSONDecodeError) as error:
        return lines, ["unreadable local manifest files: " + str(error)]

    if schema.get("properties", {}).get("manifestVersion", {}).get("const") != MANIFEST_VERSION:
        problems.append("local schema manifestVersion const must be " + str(MANIFEST_VERSION))
    missing_required = set(TOP_LEVEL_REQUIRED) - required(schema)
    if missing_required:
        problems.append("local schema required is missing: " + ", ".join(sorted(missing_required)))
    missing_top = set(TOP_LEVEL_EMITTED) - set(props(schema))
    if missing_top:
        problems.append("local schema declares no properties for: " + ", ".join(sorted(missing_top)))
    material = props(schema).get("material", {})
    for name, expected in (
        ("course", COURSE_FIELDS),
        ("files", FILE_FIELDS),
    ):
        node = props(schema).get(name, {})
        unknown = required(node) - expected
        if unknown:
            problems.append("local schema " + name + " requires unknown fields: " + ", ".join(sorted(unknown)))
    unknown_material = required(material) - MATERIAL_FIELDS - MATERIAL_OPTIONAL
    if unknown_material:
        problems.append("local schema material requires unknown fields: " + ", ".join(sorted(unknown_material)))
    file_props = props(props(schema).get("files", {}).get("items", {}))
    if file_props.get("sha256", {}).get("pattern") != SHA256_PATTERN:
        problems.append("local schema files.sha256.pattern changed")
    if enum_of(props(schema).get("trustMode", {})) != TRUST_MODES:
        problems.append("local schema trustMode enum changed")
    if enum_of(props(material).get("kind", {})) != MATERIAL_KINDS:
        problems.append("local schema material.kind enum changed")
    if enum_of(props(material).get("adapter", {})) != ADAPTERS:
        problems.append("local schema material.adapter enum changed")
    if enum_of(props(props(schema).get("files", {}).get("items", {})).get("role", {})) != FILE_ROLES:
        problems.append("local schema files.role enum changed")
    if enum_of(items_of(props(schema).get("capabilities", {}))) != set(CAPABILITIES):
        problems.append("local schema capabilities enum changed")

    if example.get("manifestVersion") != MANIFEST_VERSION:
        problems.append("example manifestVersion is not " + str(MANIFEST_VERSION))
    example_units = example.get("units") if isinstance(example.get("units"), list) else []
    if not example_units:
        problems.append("example manifest has no units")
    example_files = example.get("files") if isinstance(example.get("files"), list) else []
    if not example_files:
        problems.append("example manifest has no files")
    for item in example_files:
        sha = item.get("sha256") if isinstance(item, dict) else None
        if not isinstance(sha, str) or re.fullmatch(SHA256_PATTERN, sha) is None:
            problems.append("example manifest file sha256 is not 64 lowercase hex")
            break
    if example.get("trustMode") not in TRUST_MODES:
        problems.append("example manifest trustMode is not a known value")

    if not problems:
        lines.append("OK     local manifest schema v1 (manifestVersion=1, files.sha256=^[0-9a-f]{64}$)")
        lines.append("OK     local manifest example matches the vendored schema constants")
    return lines, problems


def find_contracts(platform: Path) -> Path | None:
    for candidate in (platform / "contracts", platform / "platform" / "contracts"):
        if candidate.is_dir():
            return candidate
    return None


def check_platform(platform: Path, skill_root: Path = SKILL_ROOT) -> tuple:
    """Check the platform publish contract against this skill's assumptions.

    Returns (ok_lines, problems, fingerprint). The fingerprint identifies the contract
    files inspected for the evidence record; it is not a pin and never fails on its own.
    """
    lines: list = []
    problems: list = []
    contracts = find_contracts(platform)
    if contracts is None:
        return lines, ["platform contracts directory not found under " + str(platform)], ""

    schema_path = contracts / "material-manifest.schema.json"
    openapi_path = contracts / "openapi.yaml"
    if not schema_path.is_file():
        problems.append("MISSING platform contracts/material-manifest.schema.json")
    if not openapi_path.is_file():
        problems.append("MISSING platform contracts/openapi.yaml")

    fingerprint_files = [path for path in (schema_path, openapi_path) if path.is_file()]
    fingerprint = ""
    if fingerprint_files:
        raw = "\n".join(name + ":" + digest(contracts / name) for name in sorted(path.name for path in fingerprint_files))
        fingerprint = "sha256:" + hashlib.sha256(raw.encode("utf-8")).hexdigest()

    if schema_path.is_file():
        try:
            schema = load_json(schema_path)
        except (OSError, json.JSONDecodeError) as error:
            problems.append("platform manifest schema unreadable: " + str(error))
            schema = None
        if isinstance(schema, dict):
            version = props(schema).get("manifestVersion", {}).get("const")
            if version != MANIFEST_VERSION:
                problems.append("platform manifestVersion is " + repr(version) + ", but this skill emits " + str(MANIFEST_VERSION))
            extra_required = required(schema) - set(TOP_LEVEL_EMITTED)
            if extra_required:
                problems.append("platform schema now requires top-level field(s) the packager does not emit: " + ", ".join(sorted(extra_required)))
            if schema.get("additionalProperties") is False:
                rejected = set(TOP_LEVEL_EMITTED) - set(props(schema))
                if rejected:
                    problems.append("platform schema rejects field(s) the manifest emits: " + ", ".join(sorted(rejected)))
            material = props(schema).get("material", {})
            extra_material = required(material) - MATERIAL_FIELDS - MATERIAL_OPTIONAL
            if extra_material:
                problems.append("platform schema material requires field(s) the packager does not emit: " + ", ".join(sorted(extra_material)))
            if material.get("additionalProperties") is False:
                rejected = MATERIAL_FIELDS - set(props(material))
                if rejected:
                    problems.append("platform schema material rejects field(s): " + ", ".join(sorted(rejected)))
            missing_kinds = MATERIAL_KINDS - enum_of(props(material).get("kind", {}))
            if enum_of(props(material).get("kind", {})) and missing_kinds:
                problems.append("platform material.kind no longer accepts: " + ", ".join(sorted(missing_kinds)))
            missing_adapters = ADAPTERS - enum_of(props(material).get("adapter", {}))
            if enum_of(props(material).get("adapter", {})) and missing_adapters:
                problems.append("platform material.adapter no longer accepts: " + ", ".join(sorted(missing_adapters)))
            file_props = props(props(schema).get("files", {}).get("items", {}))
            extra_file = required(props(schema).get("files", {}).get("items", {})) - FILE_FIELDS
            if extra_file:
                problems.append("platform schema files require field(s) the packager does not emit: " + ", ".join(sorted(extra_file)))
            pattern = file_props.get("sha256", {}).get("pattern")
            if pattern and pattern.strip() != SHA256_PATTERN:
                problems.append("platform files.sha256.pattern changed to " + repr(pattern) + " (publisher writes 64 lowercase hex)")
            missing_roles = FILE_ROLES - enum_of(file_props.get("role", {}))
            if enum_of(file_props.get("role", {})) and missing_roles:
                problems.append("platform files.role no longer accepts: " + ", ".join(sorted(missing_roles)))
            unit_props = props(props(schema).get("units", {}).get("items", {}))
            extra_unit = required(props(schema).get("units", {}).get("items", {})) - UNIT_FIELDS
            if extra_unit:
                problems.append("platform schema units require field(s) the packager does not emit: " + ", ".join(sorted(extra_unit)))
            if props(schema).get("units", {}).get("items", {}).get("additionalProperties") is False and "anchorKey" not in unit_props:
                problems.append("platform schema units rejects anchorKey, which the packager emits")
            capabilities = enum_of(items_of(props(schema).get("capabilities", {})))
            missing_caps = set(CAPABILITIES) - capabilities
            if capabilities and missing_caps:
                problems.append("platform capabilities no longer accept: " + ", ".join(sorted(missing_caps)))
            trust = enum_of(props(schema).get("trustMode", {}))
            if trust and not TRUST_MODES.issubset(trust):
                problems.append("platform trustMode no longer accepts: " + ", ".join(sorted(TRUST_MODES - trust)))
            rel_pattern = (schema.get("$defs") or {}).get("relPath", {}).get("pattern")
            if rel_pattern:
                try:
                    for sample in REL_PATH_SAMPLES:
                        if re.search(rel_pattern, sample) is None:
                            problems.append("platform relPath pattern rejects " + sample)
                except re.error:
                    lines.append("note   platform relPath pattern is not Python-regex compatible; sample check skipped")
            if not problems:
                lines.append("OK     platform manifest schema accepts this skill's manifest v1 fields and enums")

    if openapi_path.is_file():
        try:
            text = openapi_path.read_text(encoding="utf-8", errors="ignore")
        except OSError as error:
            text = ""
            problems.append("platform openapi.yaml unreadable: " + str(error))
        if text:
            operations = parse_openapi_operations(text)
            missing = [method.upper() + " " + path for path, method in REQUIRED_OPERATIONS if method not in operations.get(path, set())]
            for item in missing:
                problems.append("platform openapi no longer declares " + item)
            publish_block = openapi_block(text, "/imports/{id}/publish")
            if publish_block and "trustMode" not in publish_block:
                problems.append("platform publish endpoint no longer declares trustMode")
            imports_block = openapi_block(text, "/imports")
            if imports_block:
                if "multipart/form-data" not in imports_block:
                    problems.append("platform imports endpoint no longer declares multipart/form-data")
                if "file" not in imports_block:
                    problems.append("platform imports endpoint no longer declares the file field")
            if not missing:
                lines.append("OK     platform openapi declares the " + str(len(REQUIRED_OPERATIONS)) + " publish operations this uploader calls")
            lines.append("note   content readback (/content/{material}/{version}/...) is not declared in openapi; publish_material.py verifies it at runtime")

    return lines, problems, fingerprint


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Check this skill's publish contract compatibility with StudyHub.")
    parser.add_argument("--platform", type=Path, default=None, help="StudyHub repo root (optional; enables the platform contract check)")
    args = parser.parse_args(argv)

    lines, problems = check_local()
    fingerprint = ""
    if args.platform:
        platform_lines, platform_problems, fingerprint = check_platform(args.platform)
        lines += platform_lines
        problems += platform_problems

    for line in lines:
        print(line)
    for problem in problems:
        print("FAIL   " + problem, file=sys.stderr)
    if problems:
        print("incompatible: " + str(len(problems)) + " problem(s)", file=sys.stderr)
        return 1
    if args.platform:
        print("compatible with platform publish contract " + (fingerprint or "(fingerprint unavailable)"))
    else:
        print("note   pass --platform <StudyHub repo root> to check the platform publish contract")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
