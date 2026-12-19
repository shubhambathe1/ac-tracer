#!/usr/bin/env python3
"""Fetch a GitHub PR's metadata and diff, classify files, emit JSON.

Resolution order: `gh` CLI (if authenticated) -> REST API with a token from the
environment (GITHUB_TOKEN / GH_TOKEN). Works with github.com and GitHub Enterprise
Server (pass --host, or use a full enterprise URL).

No token is ever read from arguments or stdin — only the environment — so credentials
never land in a command line or chat transcript.

Exit codes (so the caller can react precisely):
  0  success
  2  authentication failure (bad/again missing credentials)
  3  not found (404 — wrong link or no permission)
  4  rate limited (403 with rate-limit headers)
  5  could not parse the PR identifier
  1  any other error
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.error
import urllib.request

LOCKFILES = {
    "package-lock.json", "yarn.lock", "pnpm-lock.yaml", "npm-shrinkwrap.json",
    "poetry.lock", "Pipfile.lock", "Cargo.lock", "composer.lock", "go.sum",
}
GENERATED_HINTS = ("/dist/", "/build/", "/.next/", "/coverage/", ".min.js", ".min.css",
                   ".snap", ".generated.", "/__generated__/")
BINARY_EXT = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".pdf", ".woff",
              ".woff2", ".ttf", ".eot", ".zip", ".gz", ".mp4", ".mov", ".bin"}
TEST_DIRS = {"test", "tests", "__tests__", "spec", "__test__"}
CONFIG_EXT = {".json", ".yml", ".yaml", ".toml", ".ini", ".env", ".cfg"}
DOC_EXT = {".md", ".mdx", ".rst", ".txt"}

MAX_PATCH_CHARS = 20000  # patches longer than this are flagged + truncated, not dropped
MAX_FILE_CHARS = 60000   # cap on full-file content fetched via --full-files


def parse_pr(pr: str, host_override: str | None) -> dict:
    """Return {host, api_base, owner, repo, number} from a URL or owner/repo#n shorthand."""
    pr = pr.strip()
    m = re.match(r"^https?://([^/]+)/([^/]+)/([^/]+)/pull/(\d+)", pr)
    if m:
        host, owner, repo, num = m.group(1), m.group(2), m.group(3), int(m.group(4))
    else:
        m = re.match(r"^([^/\s]+)/([^/\s#]+)#(\d+)$", pr)
        if not m:
            return {}
        host = host_override or "github.com"
        owner, repo, num = m.group(1), m.group(2), int(m.group(3))
    api_base = ("https://api.github.com" if host == "github.com"
                else f"https://{host}/api/v3")
    return {"host": host, "api_base": api_base, "owner": owner, "repo": repo, "number": num}


def _is_test(path: str, base: str) -> bool:
    lower = path.lower()
    segments = lower.split("/")
    if any(seg in TEST_DIRS for seg in segments[:-1]):
        return True
    name = base.rsplit(".", 1)[0]           # strip extension, keep original case
    low = name.lower()
    if ".test." in base.lower() or ".spec." in base.lower():
        return True
    if low.startswith("test_") or low.endswith("_test") or low == "test":
        return True
    # CamelCase suffix: FooTest / FooSpec (avoid "latest", which is lowercase before "test")
    if re.search(r"(?:[a-z0-9])(Test|Spec)$", name):
        return True
    return False


def classify(path: str) -> str:
    lower = path.lower()
    base = path.rsplit("/", 1)[-1]
    ext = "." + base.rsplit(".", 1)[-1] if "." in base else ""
    if base in LOCKFILES:
        return "lockfile"
    if any(h in lower for h in GENERATED_HINTS):
        return "generated"
    if ext in BINARY_EXT:
        return "binary"
    if _is_test(path, base):
        return "test"
    if ext in DOC_EXT:
        return "docs"
    if ext in CONFIG_EXT:
        return "config"
    return "code"


def _gh_available() -> bool:
    return shutil.which("gh") is not None


def fetch_via_gh(ref: dict) -> dict | None:
    """Try the gh CLI. Returns None if gh isn't usable so the caller can fall back."""
    if not _gh_available():
        return None
    repo = f"{ref['owner']}/{ref['repo']}"
    env = dict(os.environ)
    if ref["host"] != "github.com":
        env["GH_HOST"] = ref["host"]
    try:
        meta = subprocess.run(
            ["gh", "pr", "view", str(ref["number"]), "--repo", repo, "--json",
             "title,body,state,isDraft,mergeable,baseRefName,headRefName,url"],
            capture_output=True, text=True, env=env, timeout=60,
        )
        if meta.returncode != 0:
            err = meta.stderr.lower()
            if "authentication" in err or "gh auth login" in err or "not logged" in err:
                raise AuthError(meta.stderr.strip())
            if "not found" in err or "could not resolve" in err:
                raise NotFoundError(meta.stderr.strip())
            return None  # unknown gh problem -> let REST try
        pr = json.loads(meta.stdout)
        files = subprocess.run(
            ["gh", "api", "--paginate",
             f"repos/{repo}/pulls/{ref['number']}/files"],
            capture_output=True, text=True, env=env, timeout=120,
        )
        if files.returncode != 0:
            return None
        # --paginate concatenates JSON arrays; normalize to one list
        raw = files.stdout.strip()
        file_items = _merge_paginated_arrays(raw)
        return _assemble(ref, pr, file_items, source="gh-cli")
    except (AuthError, NotFoundError):
        raise
    except Exception:
        return None


def _merge_paginated_arrays(raw: str) -> list:
    items: list = []
    decoder = json.JSONDecoder()
    idx = 0
    while idx < len(raw):
        while idx < len(raw) and raw[idx] in " \n\r\t":
            idx += 1
        if idx >= len(raw):
            break
        obj, end = decoder.raw_decode(raw, idx)
        if isinstance(obj, list):
            items.extend(obj)
        idx = end
    return items


class AuthError(Exception):
    pass


class NotFoundError(Exception):
    pass


class RateLimitError(Exception):
    pass


def _api_get(url: str, token: str | None) -> object:
    req = urllib.request.Request(url, headers={
        "Accept": "application/vnd.github+json",
        "User-Agent": "pr-acceptance-check",
        "X-GitHub-Api-Version": "2022-11-28",
        **({"Authorization": f"Bearer {token}"} if token else {}),
    })
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return json.loads(resp.read().decode()), resp.headers
    except urllib.error.HTTPError as e:
        if e.code == 401:
            raise AuthError("401 Unauthorized") from e
        if e.code == 404:
            raise NotFoundError("404 Not Found") from e
        if e.code == 403:
            if e.headers.get("X-RateLimit-Remaining") == "0":
                raise RateLimitError("403 rate limited") from e
            raise AuthError("403 Forbidden (token scope or SSO)") from e
        raise


def fetch_via_rest(ref: dict) -> dict:
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    base = f"{ref['api_base']}/repos/{ref['owner']}/{ref['repo']}/pulls/{ref['number']}"
    pr, _ = _api_get(base, token)
    files: list = []
    page = 1
    while True:
        batch, _ = _api_get(f"{base}/files?per_page=100&page={page}", token)
        if not batch:
            break
        files.extend(batch)
        if len(batch) < 100:
            break
        page += 1
    norm_pr = {
        "title": pr.get("title"), "body": pr.get("body"),
        "state": pr.get("state"), "isDraft": pr.get("draft"),
        "mergeable": pr.get("mergeable"),
        "baseRefName": (pr.get("base") or {}).get("ref"),
        "headRefName": (pr.get("head") or {}).get("ref"),
        "url": pr.get("html_url"),
    }
    return _assemble(ref, norm_pr, files, source="rest-api")


def _repo_layer_hint(repo: str) -> str | None:
    """Soft frontend/backend guess from repo naming conventions. Hint only — never
    authoritative; the AC content, file paths, and any user statement override it."""
    r = repo.lower()
    fe = ("-fe", "_fe", "-frontend", "frontend", "-web", "-ui", "-client", "-app")
    be = ("-be", "_be", "-backend", "backend", "-api", "-server", "-svc", "-service")
    has_fe = any(t in r for t in fe)
    has_be = any(t in r for t in be)
    if has_fe and not has_be:
        return "frontend"
    if has_be and not has_fe:
        return "backend"
    return None


def _assemble(ref: dict, pr: dict, file_items: list, source: str) -> dict:
    files = []
    for f in file_items:
        path = f.get("filename") or f.get("path")
        patch = f.get("patch")
        truncated = False
        if patch and len(patch) > MAX_PATCH_CHARS:
            patch = patch[:MAX_PATCH_CHARS]
            truncated = True
        files.append({
            "path": path,
            "status": f.get("status"),
            "additions": f.get("additions"),
            "deletions": f.get("deletions"),
            "kind": classify(path or ""),
            "patch": patch,
            "patch_truncated": truncated,
            "previous_path": f.get("previous_filename"),
        })
    total_add = sum((f["additions"] or 0) for f in files)
    total_del = sum((f["deletions"] or 0) for f in files)
    semantic = [f for f in files if f["kind"] in ("code", "test", "config")]
    return {
        "source": source,
        "pr": {**ref, **pr},
        "stats": {
            "files_changed": len(files),
            "additions": total_add,
            "deletions": total_del,
            "semantic_files": len(semantic),
            "large": len(files) > 60 or (total_add + total_del) > 3000,
            "repo_name_layer_hint": _repo_layer_hint(ref.get("repo", "")),
        },
        "files": files,
    }
    

def _decode_contents(obj: object) -> str | None:
    """The contents API returns a single file as {content: <b64>, encoding: 'base64'}."""
    if isinstance(obj, dict) and obj.get("encoding") == "base64" and obj.get("content"):
        import base64
        try:
            return base64.b64decode(obj["content"]).decode("utf-8", "replace")
        except Exception:
            return None
    return None


def _content_via_rest(ref: dict, path: str, head: str | None) -> str | None:
    from urllib.parse import quote
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    url = (f"{ref['api_base']}/repos/{ref['owner']}/{ref['repo']}/contents/"
           f"{quote(path)}")
    if head:
        url += f"?ref={quote(head)}"
    try:
        obj, _ = _api_get(url, token)
    except Exception:  # noqa: BLE001 — degrade gracefully, file just stays unfetched
        return None
    return _decode_contents(obj)


def _content_via_gh(ref: dict, path: str, head: str | None) -> str | None:
    repo = f"{ref['owner']}/{ref['repo']}"
    env = dict(os.environ)
    if ref["host"] != "github.com":
        env["GH_HOST"] = ref["host"]
    endpoint = f"repos/{repo}/contents/{path}"
    if head:
        endpoint += f"?ref={head}"
    try:
        r = subprocess.run(["gh", "api", endpoint], capture_output=True, text=True,
                           env=env, timeout=60)
        if r.returncode != 0:
            return None
        return _decode_contents(json.loads(r.stdout))
    except Exception:  # noqa: BLE001
        return None


def attach_full_files(ref: dict, result: dict) -> dict:
    """Fetch the full current content of touched code/test files at the PR head.

    Used to resolve criteria that hinge on unchanged code the patch doesn't show
    (e.g. an existing test that already asserts the behavior). Failures degrade
    silently — the file simply keeps `full_content: null`.
    """
    head = (result.get("pr") or {}).get("headRefName")
    fetch = _content_via_gh if result.get("source") == "gh-cli" else _content_via_rest
    included = 0
    for f in result["files"]:
        if f["kind"] not in ("code", "test") or f["status"] == "removed":
            f["full_content"] = None
            continue
        content = fetch(ref, f["path"], head)
        if content is None:
            f["full_content"] = None
            continue
        truncated = len(content) > MAX_FILE_CHARS
        f["full_content"] = content[:MAX_FILE_CHARS] if truncated else content
        f["full_content_truncated"] = truncated
        included += 1
    result["stats"]["full_files_included"] = included
    return result


def main() -> int:
    ap = argparse.ArgumentParser(description="Fetch and classify a GitHub PR diff.")
    ap.add_argument("--pr", required=True, help="PR URL or owner/repo#number")
    ap.add_argument("--host", help="GitHub Enterprise host (e.g. github.company.com)")
    ap.add_argument("--full-files", action="store_true",
                    help="Also fetch full current content of touched code/test files at "
                         "the PR head. Use when a criterion can't be judged from the patch "
                         "alone (e.g. it depends on unchanged existing code/tests). Costs "
                         "extra API calls and context.")
    args = ap.parse_args()

    ref = parse_pr(args.pr, args.host)
    if not ref:
        print(json.dumps({"error": "Could not parse PR identifier. Use a full PR URL "
                          "or owner/repo#number."}), file=sys.stderr)
        return 5
    try:
        result = fetch_via_gh(ref)
        if result is None:
            result = fetch_via_rest(ref)
        if args.full_files:
            result = attach_full_files(ref, result)
        json.dump(result, sys.stdout, indent=2)
        print()
        return 0
    except AuthError as e:
        print(json.dumps({
            "error": "auth", "detail": str(e),
            "remedy": "Authenticate once: run `gh auth login`, or set GITHUB_TOKEN in the "
                      "environment. Do not paste a token into chat. If this is GitHub "
                      "Enterprise, confirm the --host and SSO authorization.",
        }), file=sys.stderr)
        return 2
    except NotFoundError as e:
        print(json.dumps({
            "error": "not_found", "detail": str(e),
            "remedy": "Check the PR link is correct and your account has access to that "
                      "repository. A 404 here usually means no permission rather than a "
                      "missing PR.",
        }), file=sys.stderr)
        return 3
    except RateLimitError as e:
        print(json.dumps({
            "error": "rate_limited", "detail": str(e),
            "remedy": "Authenticated requests have a much higher limit — set GITHUB_TOKEN, "
                      "or wait for the limit to reset.",
        }), file=sys.stderr)
        return 4
    except Exception as e:  # noqa: BLE001
        print(json.dumps({"error": "other", "detail": repr(e)}), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
    