#!/usr/bin/env python3
"""Scans source for hardcoded paths/URLs/credentials. Zero tolerance (with allowlists)."""
from __future__ import annotations

import re
import sys
from pathlib import Path

def _default_root() -> Path:
    # Prefer CWD when it looks like a product root (has scripts/check_hardcodes or .git)
    cwd = Path.cwd()
    if (cwd / "scripts" / "check_hardcodes.py").is_file() or (cwd / ".git").exists():
        return cwd
    return Path(__file__).resolve().parent.parent


ROOT = _default_root()

ALLOW_FILE = Path(__file__).resolve().parent.parent / ".hardcode-allow.json"


def _allow_exact() -> set[str]:
    """Exact-match exemptions from a config owned by the tool repo, never by the product."""
    try:
        import json

        data = json.loads(ALLOW_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return set()
    return {v for v in (data.get("allow_exact") or []) if isinstance(v, str) and v}


ALLOW = _allow_exact()
SKIP_DIRS = {
    ".git",
    "node_modules",
    "__pycache__",
    ".agents",
    "logs",
    "vendor",
    ".antigravitycli",
    ".venv",
    "venv",
    ".mypy_cache",
    ".pytest_cache",
    "infra",
    "cache",
    "var",
    "evidence",  # local dumps; SoT is vault agent-tasks/evidence
    # Portable skill markdown often cites external docs URLs
    "skills",
    # Sample configs / fixtures (product-specific paths)
    "examples",
    # Product content / ingested data (URLs are the data, not secrets)
    "content",
    "secrets",
    "vault",  # second-brain wiki/raw under product checkout
    "test-results",
    "playwright-report",
    "playwright-results",
    "coverage",
    "htmlcov",
    "dist",
    "build",
    "out",
    "target",  # rust/cargo + foundry
    "generated",
    "fixtures",
    "testdata",
    "test_data",
}
# Vendored copies of harness skill scripts. The harness copy is the source of
# truth and is synced separately; policing nine stale copies flagged the same
# literal nine times and hid the product's own violations.
VENDORED_HARNESS = (
    "scripts/challenge.py",
)

SKIP_FILES = {
    "ALL_PRINCIPLES.md",
    "PRODUCTION_GAP_ANALYSIS.md",
    "README.md",
    "CHANGELOG.md",
    "DEPLOYMENT_GUIDE.md",
    "BACKEND_ROADMAP.md",
    "RELEASE_RUNBOOK.md",
    "PR_DRAFT.md",
    "WORKFLOW_DOCUMENTATION.md",
    "AGENTS.md",  # product intent often cites clone paths / public site URLs

    # Lockfiles always list package registries
    "package-lock.json",
    "yarn.lock",
    "pnpm-lock.yaml",
    "poetry.lock",
    "Cargo.lock",
    # Browser/session dumps (should be gitignored; never scan if present)
    "storage.json",
    "cookies.json",
    "token.json",
    "credentials.json",
    ".rustc_info.json",
}
# Path substrings (posix) — vendored / artifact trees
SKIP_PATH_SUBSTR = (
    "contracts/lib/",
    "node_modules/",
    "/lib/forge-std/",
    "/lib/openzeppelin",
    "app/test-results/",
    "solana/programs/",  # build artifacts under programs/*/target already via target/
)

# Absolute home paths (not ~/ relative)
ABS_HOME = re.compile(r"/home/[a-zA-Z0-9_-]+", re.I)
WIN_HOME = re.compile(r"C:\\{1,2}Users\\{1,2}", re.I)
INLINE_SECRET = re.compile(
    r"(?<![_\w])(password|secret|api_key|token)\s*=\s*['\"][^'\"]{6,}['\"]",
    re.I,
)
# Placeholders in docs / examples are not real secrets
INLINE_SECRET_PLACEHOLDER = re.compile(
    r"(your-?key|changeme|xxx+|placeholder|example|dummy|todo|insert)",
    re.I,
)
EXPOSED_KEY = re.compile(r"\b[A-Z0-9]{16}\b")
CREDENTIAL_ASSIGNED = re.compile(
    r"([a-z0-9_]*key|secret|token|password|passwd|bearer|authorization)",
    re.IGNORECASE,
)
# Any http(s) URL — then filtered by allowlist
ANY_URL = re.compile(r"https?://[\w.-]+\.\w{2,}[^\s)\]'\"`]*", re.I)

# Documentation / public project URLs are not secrets
URL_HOST_ALLOW = re.compile(
    r"^https?://("
    r"localhost|127\.0\.0\.1|example\.com|"
    r"app\.example\.com|"
    r"api\.venice\.ai|"
    r"(www\.)?github\.com|"
    r"raw\.githubusercontent\.com|"
    r"pols\.dev|"
    r"(www\.)?lucide\.dev|"
    r"pypi\.org|"
    r"docs\.python\.org|"
    r"(www\.)?npmjs\.com|"
    r"registry\.npmjs\.org|"
    r"fonts\.google\.com|"
    r"fontshare\.com|"
    r"api\.telegram\.org|"
    r"(www\.)?googleapis\.com|"
    r"oauth2\.googleapis\.com|"
    r"accounts\.google\.com|"
    r"console\.cloud\.google\.com|"
    r"api\.openai\.com|"
    r"api\.wise\.com|"
    # NVD public API (CVE feed consumers; not secrets)
    r"([\w.-]+\.)?nist\.gov|"
    r"[\w.-]+\.apihub\.citi\.com|"
    r"sandbox\.apihub\.citi\.com|"
    # SVG / XML public namespaces (not secrets; common in exported JSON)
    r"(www\.)?w3\.org|"
    # Product / public content platforms (not secrets)
    r"([\w-]+\.)?catalyxt\.(xyz|ltd|com)|"
    r"(www\.)?artauthenticity\.xyz|"
    r"(www\.)?x\.com|"
    r"(www\.)?twitter\.com|"
    r"api\.twitter\.com|"
    r"arxiv\.org|"
    r"(www\.)?news\.ycombinator\.com|"
    r"lobste\.rs|"
    r"([\w-]+\.)?substack\.com|"
    r"substackcdn\.com|"
    r"([\w.-]+\.)?amazonaws\.com|"
    # Public market-data hosts used by scripts/watchlist_golden_drift.py.
    # Not credentials; same class as other public API hosts above.
    r"query1\.finance\.yahoo\.com|"
    r"(www\.)?finance\.yahoo\.com|"
    r")([/:?]|$)",
    re.I,
)

# Host-bound deploy units and tests may contain machine paths
ALLOW_PREFIXES = (
    "config/settings.py",
    "config/newsjack/",  # RSS feed lists + setup docs (URLs are data, not secrets)
    "tests/",
    "test_",
    "conftest.py",
    "migration/deploy/",
    "deploy/",
    "docs/",  # operator manuals may show clone URLs and path examples
    "INSTALL.md",
    "USAGE.md",
    "CONTRIBUTING.md",
    ".github/",  # CI paths often use runner home paths
    "product_plugin.example.yaml",  # template only
    "data/weeks/",  # figure-it-out weekly curriculum JSON (SVG xmlns noise)
    # CEO declared-host inventory — URLs/hosts are the data, not secrets
    "scripts/surface_inventory.py",
)


def _allowed_rel(rel: str) -> bool:
    norm = rel.replace("\\", "/").lstrip("./")
    name = Path(norm).name
    for a in ALLOW_PREFIXES:
        if a == "test_":
            if name.startswith("test_"):
                return True
        elif a.endswith("/"):
            if norm.startswith(a) or f"/{a}" in f"/{norm}":
                return True
        elif "/" in a:
            if norm == a:
                return True
        elif name == a or norm == a:
            return True
    return False


def _skip_path(rel: str, parts: tuple[str, ...]) -> bool:
    if any(s in parts for s in SKIP_DIRS):
        return True
    # Recorded/generated data files (nightly data outputs, podcast notes,
    # golden fixtures) legitimately carry real-world URLs and are inputs to
    # tests, not hardcoded config — skip any directory literally named "data".
    # Part-exact match (not substring) so "metadata/" etc. still gets scanned.
    if "data" in parts:
        return True
    low = rel.replace("\\", "/").lower()
    return any(s in low for s in SKIP_PATH_SUBSTR)


def scan_root(root: Path) -> int:
    hits = 0
    for p in root.rglob("*"):
        if not p.is_file():
            continue
        # Skip by relative path parts only: absolute p.parts can contain a
        # SKIP_DIRS name ABOVE the scan root (e.g. TMPDIR under .../cache/...),
        # which would silently skip every file and mask real leaks.
        rel_parts = tuple(p.relative_to(root).parts)
        if any(s in rel_parts for s in SKIP_DIRS):
            continue
        if p.name in SKIP_FILES:
            continue
        if any(str(p).replace("\\", "/").endswith(v) for v in VENDORED_HARNESS):
            continue
        if p.suffix not in {".py", ".md", ".json", ".yaml", ".yml", ".toml"}:
            continue
        # Never scan local OAuth / credential dumps (should be gitignored)
        if p.name in {
            "token.json",
            "credentials.json",
            "client_secret.json",
        } or p.name.startswith("google-credentials"):
            continue
        try:
            try:
                text = p.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError):
                # root-owned or binary file: not this product's source
                continue
        except UnicodeDecodeError:
            continue
        rel = str(p.relative_to(root)).replace("\\", "/")
        if _skip_path(rel, rel_parts):
            continue
        if _allowed_rel(rel):
            continue

        for m in ABS_HOME.finditer(text):
            line = text[: m.start()].count("\n") + 1
            if m.group(0)[:60] in ALLOW:
                print(f"↷ allow {rel}:{line} [absolute_user_path] {m.group(0)[:60]} (container path)")
                continue
            print(f"❌ {rel}:{line} [absolute_user_path] {m.group(0)[:60]}")
            hits += 1
        for m in WIN_HOME.finditer(text):
            line = text[: m.start()].count("\n") + 1
            print(f"❌ {rel}:{line} [windows_user_path] {m.group(0)[:60]}")
            hits += 1
        for m in INLINE_SECRET.finditer(text):
            if INLINE_SECRET_PLACEHOLDER.search(m.group(0)):
                continue
            line = text[: m.start()].count("\n") + 1
            print(f"❌ {rel}:{line} [inline_secret] {m.group(0)[:60]}")
            hits += 1
        for m in ANY_URL.finditer(text):
            url = m.group(0)
            if URL_HOST_ALLOW.search(url):
                continue
            line = text[: m.start()].count("\n") + 1
            print(f"❌ {rel}:{line} [external_url] {url[:60]}")
            hits += 1
        for m in EXPOSED_KEY.finditer(text):
            # digit-only 16-char often false positive; require a letter
            if not re.search(r"[A-Z]", m.group(0)):
                continue
            # Env var names are not keys (e.g. PYTHONUNBUFFERED)
            if m.group(0).isalpha() and m.group(0).isupper() and "_" not in m.group(0):
                # still could be a key; skip known long env-style tokens
                if m.group(0) in {
                    "PYTHONUNBUFFERED",
                    "GOOGLE_APPLICATION_CREDENTIALS",
                }:
                    continue
            if m.group(0) == "PYTHONUNBUFFERED":
                continue
            # Any 16-char lettered token outside the allowlisted metadata files is
            # treated as an exposed key: bare OneDrive drive_id / parent_id values
            # live only in allowlisted data/ metadata files (path-based allow).
            line = text[: m.start()].count("\n") + 1
            print(f"❌ {rel}:{line} [exposed_api_key] {m.group(0)[:60]}")
            hits += 1

    if hits:
        print(f"❌ {hits} hardcode violation(s)")
        return 1
    print("✅ no hardcodes")
    return 0


def main(argv: list[str] | None = None) -> int:
    import argparse

    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "--root",
        type=Path,
        default=None,
        help="Repo root to scan (default: cwd if product-like, else script parent)",
    )
    args = ap.parse_args(argv)
    root = (args.root or _default_root()).resolve()
    return scan_root(root)


if __name__ == "__main__":
    sys.exit(main())
