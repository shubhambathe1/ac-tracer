# AC Tracer

A Claude skill that checks whether a GitHub pull request satisfies the acceptance criteria (ACs) in its linked Jira ticket and produces a compact, terminal-style traceability report.

## What it does

- **Fetches both sources independently:** Uses Atlassian/GitHub MCP connectors when available, falls back to `gh` CLI / REST API via `scripts/fetch_pr.py`, and degrades gracefully to manual paste/patch upload without ever asking for secrets in chat.
- **Extracts ACs wherever they live:** Supports custom fields, description sections, checklists, comments, sub-tasks, Gherkin scenarios, tables, and prose—mirroring the ticket's own numbering.
- **Classifies the diff:** Tags files as `code`, `test`, `config`, `docs`, `lockfile`, `generated`, or `binary`, weighting tests and code highest and handling large PRs transparently.
- **Layer-aware scoring:** Distinguishes frontend, backend, and full-stack scope so out-of-layer criteria are marked `Deferred (other layer)` rather than false gaps.
- **Honest, glanceable output:** Renders a compact dashboard with a shape strip, discrete counts (no vanity percentages), prioritized gap cards, and a two-line bottom line. Read-only by default.

## Prerequisites

- **Python 3.9+** (standard library only—no external `pip` dependencies required for `scripts/fetch_pr.py`)
- **GitHub access** (any one of):
  - GitHub MCP connector
  - Authenticated [GitHub CLI](https://cli.github.com/) (`gh auth login`)
  - Environment variable `GITHUB_TOKEN` or `GH_TOKEN`
- **Jira access** (any one of):
  - Atlassian MCP connector (recommended)
  - Environment variable `JIRA_TOKEN` or `JIRA_API_TOKEN`
  - Manual paste of the ticket's description and acceptance criteria

## Installation

Clone the repository and symlink (or copy) it into your Claude skills directory:

```bash
git clone https://github.com/shubhambathe1/ac-tracer.git ~/dev/ac-tracer
ln -s ~/dev/ac-tracer ~/.claude/skills/ac-tracer
```

## Usage

Invoke the skill in Claude by providing a GitHub PR and a Jira ticket:

- Full URLs: `"Check https://github.com/org/repo/pull/123 against https://site.atlassian.net/browse/PROJ-456"`
- Shorthand: `"Does org/repo#123 cover PROJ-456?"`
- Casual phrasing: `"AC coverage for PR #123 and PROJ-456"`, `"Is this story done?"`

### Standalone PR fetcher

You can also run the bundled fetcher directly to inspect its JSON output:

```bash
python3 scripts/fetch_pr.py --pr "owner/repo#123"
# GitHub Enterprise Server:
python3 scripts/fetch_pr.py --pr "owner/repo#123" --host github.company.com
# Include full content of touched code/test files:
python3 scripts/fetch_pr.py --pr "owner/repo#123" --full-files
```

## Repository structure

```text
ac-tracer/
├── SKILL.md                        # Core skill instructions and status taxonomy
├── scripts/
│   └── fetch_pr.py                 # GitHub PR metadata/diff fetcher & file classifier
├── references/
│   ├── edge-cases.md               # Edge-case catalog (GHES, huge diffs, multi-PR, etc.)
│   └── output-template.md          # Terminal-dashboard report format and glyphs
├── README.md
├── .gitignore
└── LICENSE
```

## License

MIT