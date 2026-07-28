# orchestrate-migrate-mcp

[![CI](https://github.com/adithyasekhar/orchestrate-migrate-mcp/actions/workflows/ci.yml/badge.svg)](https://github.com/adithyasekhar/orchestrate-migrate-mcp/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](pyproject.toml)

**Workday Studio → Orchestrate migration assessor** — parse your Studio assembly XML, complexity-score every integration for migratability, and get an evidence-backed portfolio report plus a per-integration Orchestrate build checklist.

Workday Orchestrate went GA in 2025R2, and Workday's guidance is clear: build new integrations in Orchestrate, and rebuild Studio integrations *when they need significant change*. What nobody tells you is **which** of your 40 Studio integrations to rebuild first, which need rework before they can move, and which should stay put. Consulting firms sell that answer as a manual assessment engagement. This tool computes the deterministic half of it from files you already have.

```
┌──────────────────┐   ┌────────────────────┐   ┌─────────────────────────┐
│ Studio workspace │   │ Component census +  │   │ Portfolio report         │
│ assembly.xml /   │──▶│ Orchestrate mapping │──▶│ md + html + json         │
│ *.assembly       │   │ (SUPPORTED→BLOCKER) │   │ 🟢 migrate → 🔴 defer    │
└──────────────────┘   └────────────────────┘   │ + Orchestrate skeletons  │
   tolerant parsing       deterministic score    └─────────────────────────┘
   (messy XML ok)         (auditable evidence)      optional Claude notes
```

> **Unofficial** — not affiliated with, endorsed by, or supported by Workday, Inc. Runs entirely on files you already have (a Studio workspace export). No tenant credentials required. Scores are planning aids, not effort quotes.

## What it does

1. **Scans** a Studio workspace for `assembly.xml` / `*.assembly` files and parses each one tolerantly — namespace-agnostic XML walking plus regex fallback, so hand-edited and even non-well-formed assemblies still produce a (flagged) census instead of a crash.
2. **Maps** every mediation component to its Orchestrate equivalent with an explicit status: **SUPPORTED** (triggers, WWS/REST/RaaS calls, delivery, routing, subflows), **PARTIAL** (XSLT, splitter/aggregator, PGP), **MANUAL** (MVEL, queue/async fan-out), or **BLOCKER** (custom Java). The mapping is a static, reviewable table with sources in [docs/RESEARCH.md](docs/RESEARCH.md).
3. **Scores** complexity deterministically (documented weights + caps in `scoring.py`) and recommends per integration: 🟢 **MIGRATE_NOW**, 🟡 **MIGRATE_WITH_REWORK**, or 🔴 **DEFER** — every recommendation carries its evidence trail.
4. **Drafts** an Orchestrate skeleton per assembly: suggested template (Integration System Template vs Business Process Template), trigger configuration, each Studio step mapped in document order, and explicit TODOs for everything that doesn't map cleanly.
5. **Reports.** Markdown report, self-contained HTML dashboard (traffic-light tiles + drill-down), and machine-readable JSON. With `ANTHROPIC_API_KEY` set, Claude adds a short migration narrative per integration — it annotates, never changes scores.

## Quick start

```bash
git clone https://github.com/adithyasekhar/orchestrate-migrate-mcp.git
cd orchestrate-migrate-mcp
pip install -e .

# one shot on the bundled synthetic workspace: scan + assess + report + skeletons
orchestrate-migrate run tests/fixtures/studio_workspace --label demo --no-claude
open reports/migration-assessment.html
```

Sample output (from the bundled fixtures):

```
🟢 Migrate now: 3   🟡 With rework: 1   🔴 Defer: 1
  [         MIGRATE_NOW] SUB_Audit_Logger                score=9  (LOW)
  [         MIGRATE_NOW] INT010_Worker_Snapshot_To_SFTP  score=16 (LOW)
  [         MIGRATE_NOW] INT020_New_Hire_Event_Notifier  score=16 (LOW)
  [ MIGRATE_WITH_REWORK] INT040_Benefits_Carrier_File    score=28 (MEDIUM)
  [               DEFER] INT030_Payroll_Interface_Legacy score=96 (HIGH)
```

Step by step instead of `run`:

```bash
orchestrate-migrate scan ~/StudioWorkspace -o inventory.json
orchestrate-migrate assess inventory.json -o assessments.json
orchestrate-migrate report --assessments assessments.json --outdir reports/
orchestrate-migrate skeleton ~/StudioWorkspace/INT010/assembly.xml
```

## MCP server

```bash
pip install "orchestrate-migrate-mcp[mcp]"
claude mcp add orchestrate-migrate -- orchestrate-migrate mcp
```

| Tool | What it does |
|---|---|
| `scan_studio_workspace` | Inventory all assemblies under a folder: components, WWS/RaaS/REST deps, external hosts, parser warnings |
| `analyze_assembly` | Deep-parse one assembly — full component census in document order |
| `assess_portfolio` | Score every assembly; tier + recommendation + evidence (optional Claude notes) |
| `explain_assessment` | Full evidence trail behind one integration's score |
| `draft_orchestrate_skeleton` | Orchestrate build checklist for one assembly (template, trigger, mapped steps, TODOs) |
| `generate_assessment_report` | Write Markdown + HTML + JSON reports to a directory |

## Claude refinement (optional)

```bash
export ANTHROPIC_API_KEY=sk-ant-...
pip install "orchestrate-migrate-mcp[claude]"
orchestrate-migrate run ~/StudioWorkspace --claude
```

The deterministic core never requires an API key; Claude only adds per-integration migration notes (what to prototype first, riskiest rework, sequencing).

## Sample data

`tests/fixtures/studio_workspace/` contains **five fully synthetic assemblies** (fictional tenant `acme_gms1`, `*.example.com` hosts, no real PII or customer names) covering the spectrum: a simple RaaS→SFTP extract, a BP-event notifier, a PGP-encrypted carrier file, a deliberately gnarly legacy payroll interface (MVEL + custom Java + queues), and a hand-broken `*.assembly` file that exercises the malformed-XML fallback.

## Roadmap

This is week 1 of an 8-week Workday MCP suite:

1. **orchestrate-migrate-mcp** (this repo) — Studio → Orchestrate migration assessment
2. `eib-toolkit-mcp` — generate/validate/diff EIB load spreadsheets from natural language
3. `payroll-audit-mcp` — pre-close payroll anomaly checks on report extracts
4. `benefits-connector-mcp` — open-enrollment readiness + carrier-file error triage
5. `timetracking-ops-mcp` — timesheet exception digests
6. `cloud-connect-mcp` — packaged-integration config inspection
7. `studio-insights-mcp` — deep Studio analysis: metrics, dependency graphs, anti-patterns
8. Capstone: unified suite in `workday-ai-command-center`

## License

MIT © Adithya Sekhar Gummadi. Workday, Workday Studio, Workday Orchestrate, and related marks are trademarks of Workday, Inc.; this project is an independent community tool.
