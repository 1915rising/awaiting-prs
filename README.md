# awaiting-prs

Check fork branches stacked behind a pull request creation block.

When PR creation is blocked but branch pushes still work, fixes pile up
as branches on forks with no PR attached. This tool answers one question
reliably: is every branch I pushed still there, at the commit I expect?

## Usage

Create a JSON manifest:

```json
[
  {
    "repo": "octocat/hello-world",
    "branch": "fix/example",
    "fork_owner": "your-user",
    "sha": "0123456789abcdef0123456789abcdef01234567"
  }
]
```

Fields per entry:

- `repo` (required): upstream repo as `owner/name`
- `branch` (required): branch name on the fork
- `fork_owner` (optional): fork owner; the fork repo is assumed to have
  the same name as the upstream repo
- `fork_repo` (optional): full `owner/name` of the fork, overrides
  `fork_owner`
- `sha` (optional): expected tip commit; a prefix is accepted

Run it:

```
python3 awaiting_prs.py manifest.json
python3 awaiting_prs.py manifest.json --json
cat manifest.json | python3 awaiting_prs.py -
```

Output is one line per entry with a status, plus a summary line.

## Exit codes

- `0`: every entry is OK
- `1`: at least one entry is missing or has a SHA mismatch
- `2`: usage error, unreadable manifest, or API error

## Auth

No token is needed for public repos. Set `GITHUB_TOKEN` (or `GH_TOKEN`)
to raise rate limits or to check private repos.

## Tested envelope

- Python 3.10+ standard library only, no dependencies.
- Unit tests mock the HTTP layer completely; no network is used in tests.
- Tested against manifest list form and the `{"awaiting": [...]}` object
  form, exact and prefix SHA matching, missing branches (404), and API
  errors (500).
- Not tested against the live GitHub API in the test suite, and branch
  names containing characters that need URL encoding beyond slashes are
  passed through as-is.

## License

MIT. See LICENSE.
