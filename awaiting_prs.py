#!/usr/bin/env python3
"""Check fork branches stacked behind a pull request creation block.

Reads a JSON manifest of awaiting PR creations and checks each fork
branch live via the GitHub API.

Manifest format: a JSON list, or an object with an "awaiting" list.
Each entry is an object with:
  repo        owner/name of the upstream repo, e.g. "octocat/hello-world"
  branch      branch name on the fork
  fork_owner  GitHub user who owns the fork (optional, default: repo owner
              is not assumed; if omitted the repo owner is used only when
              "fork_repo" is also omitted, see below)
  fork_repo   owner/name of the fork repo (optional, overrides fork_owner)
  sha         expected commit SHA at the branch tip (optional; prefix ok)

Exit codes:
  0  every entry checked OK
  1  at least one entry is missing or has a SHA mismatch
  2  usage error, unreadable manifest, or API error

No token is needed for public repos. Set GITHUB_TOKEN to raise rate
limits or to check private repos.
"""
import argparse
import json
import os
import sys
import urllib.error
import urllib.request

API_BASE = "https://api.github.com"


def build_request(url, token=None):
    req = urllib.request.Request(url)
    req.add_header("Accept", "application/vnd.github+json")
    req.add_header("User-Agent", "awaiting-prs")
    if token:
        req.add_header("Authorization", "Bearer " + token)
    return req


def fetch_branch_sha(fork_repo, branch, token=None, opener=None):
    """Return (sha, None) on success or (None, error_string)."""
    url = f"{API_BASE}/repos/{fork_repo}/branches/{branch}"
    req = build_request(url, token)
    open_fn = opener or urllib.request.urlopen
    try:
        with open_fn(req) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return None, "missing"
        return None, f"http-{exc.code}"
    except Exception as exc:  # network, decode, mocked openers in tests
        return None, f"error:{exc}"
    sha = ((data.get("commit") or {}).get("sha")) if isinstance(data, dict) else None
    if not sha:
        return None, "no-sha-in-response"
    return sha, None


def normalize_entries(raw):
    if isinstance(raw, dict):
        raw = raw.get("awaiting") or raw.get("entries") or []
    if not isinstance(raw, list):
        raise ValueError("manifest must be a JSON list or an object with an 'awaiting' list")
    entries = []
    for i, item in enumerate(raw):
        if not isinstance(item, dict):
            raise ValueError(f"entry {i} is not an object")
        repo = item.get("repo")
        branch = item.get("branch")
        if not repo or "/" not in repo:
            raise ValueError(f"entry {i} missing valid 'repo' (owner/name)")
        if not branch:
            raise ValueError(f"entry {i} missing 'branch'")
        fork_repo = item.get("fork_repo")
        if not fork_repo:
            fork_owner = item.get("fork_owner") or item.get("owner")
            if fork_owner:
                fork_repo = f"{fork_owner}/{repo.split('/', 1)[1]}"
            else:
                fork_repo = repo
        entries.append({
            "repo": repo,
            "branch": branch,
            "fork_repo": fork_repo,
            "sha": item.get("sha") or item.get("expected_sha"),
        })
    return entries


def check_entries(entries, token=None, opener=None):
    """Return list of result dicts with status OK / MISMATCH / MISSING / ERROR."""
    results = []
    for e in entries:
        sha, err = fetch_branch_sha(e["fork_repo"], e["branch"], token, opener)
        if err == "missing":
            status = "MISSING"
        elif err:
            status = "ERROR"
        elif e["sha"] and not sha.startswith(e["sha"]) and not e["sha"].startswith(sha):
            status = "MISMATCH"
        else:
            status = "OK"
        results.append({**e, "actual_sha": sha, "error": err, "status": status})
    return results


def main(argv=None, opener=None):
    parser = argparse.ArgumentParser(prog="awaiting-prs", description=__doc__.splitlines()[0])
    parser.add_argument("manifest", help="path to JSON manifest, or - for stdin")
    parser.add_argument("--json", action="store_true", help="emit results as JSON")
    args = parser.parse_args(argv)
    try:
        text = sys.stdin.read() if args.manifest == "-" else open(args.manifest, encoding="utf-8").read()
        entries = normalize_entries(json.loads(text))
    except Exception as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    try:
        results = check_entries(entries, token=token, opener=opener)
    except Exception as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if any(r["status"] == "ERROR" for r in results):
        code = 2
    elif any(r["status"] != "OK" for r in results):
        code = 1
    else:
        code = 0
    if args.json:
        print(json.dumps(results, indent=2))
    else:
        for r in results:
            extra = f" expected={r['sha']}" if r["status"] == "MISMATCH" and r["sha"] else ""
            extra += f" actual={r['actual_sha']}" if r["actual_sha"] else ""
            print(f"{r['status']:8} {r['fork_repo']}@{r['branch']}{extra}")
        ok = sum(1 for r in results if r["status"] == "OK")
        print(f"{ok}/{len(results)} OK")
    return code


if __name__ == "__main__":
    sys.exit(main())
