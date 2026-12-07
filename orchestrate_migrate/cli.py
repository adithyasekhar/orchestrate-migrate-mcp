"""orchestrate-migrate CLI.

Commands:
  scan      Scan a Studio workspace -> inventory.json
  assess    Score an inventory (or workspace) -> assessments.json
  skeleton  Draft an Orchestrate build checklist for one assembly
  report    Render Markdown + HTML assessment reports
  run       scan + assess + report in one shot
  mcp       Start the MCP server (stdio) for Claude Desktop / Claude Code
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .claude_layer import refine_assessments
from .models import Assessment, Inventory
from .parser import scan_assembly, scan_workspace
from .report import render_html, render_json, render_markdown
from .scoring import assess_inventory
from .skeleton import build_skeleton


def _load_inventory(path_or_workspace: str) -> Inventory:
    path = Path(path_or_workspace).expanduser()
    if path.is_dir():
        return scan_workspace(path)
    if path.is_file() and path.suffix == ".json":
        return Inventory.from_dict(json.loads(path.read_text(encoding="utf-8")))
    raise SystemExit(f"Expected a workspace directory or inventory .json, got: {path}")


def _assess(inv: Inventory, use_claude: bool) -> tuple[list[Assessment], str]:
    assessments = assess_inventory(inv)
    if use_claude:
        return refine_assessments(assessments)
    return assessments, ""


def cmd_scan(args: argparse.Namespace) -> int:
    root = Path(args.workspace).expanduser()
    if not root.is_dir():
        print(f"Not a directory: {root}", file=sys.stderr)
        return 2
    inv = scan_workspace(root)
    Path(args.output).write_text(json.dumps(inv.to_dict(), indent=2), encoding="utf-8")
    print(f"Scanned {len(inv.assemblies)} assembly file(s) -> {args.output}")
    for a in inv.assemblies:
        print(f"  {a.name}: {a.total_steps()} steps, "
              f"{len(a.wws_services)} WWS, {len(a.raas_reports)} RaaS, "
              f"{len(a.external_hosts)} external host(s)")
    return 0


def cmd_assess(args: argparse.Namespace) -> int:
    inv = _load_inventory(args.source)
    assessments, status = _assess(inv, args.claude)
    if status:
        print(status, file=sys.stderr)
    Path(args.output).write_text(json.dumps(render_json(assessments), indent=2), encoding="utf-8")
    print(f"Assessed {len(assessments)} integration(s) -> {args.output}")
    for a in assessments:
        print(f"  [{a.recommendation:>20}] {a.name}  score={a.score} ({a.tier})")
    return 0


def cmd_skeleton(args: argparse.Namespace) -> int:
    path = Path(args.assembly).expanduser()
    if not path.is_file():
        print(f"Not a file: {path}", file=sys.stderr)
        return 2
    skeleton = build_skeleton(scan_assembly(path))
    out = json.dumps(skeleton, indent=2)
    if args.output:
        Path(args.output).write_text(out, encoding="utf-8")
        print(f"Skeleton -> {args.output} "
              f"({len(skeleton['steps'])} steps, {len(skeleton['todos'])} TODOs)")
    else:
        print(out)
    return 0


def _write_reports(assessments: list[Assessment], outdir: Path, label: str) -> list[Path]:
    outdir.mkdir(parents=True, exist_ok=True)
    md = outdir / "migration-assessment.md"
    html = outdir / "migration-assessment.html"
    js = outdir / "assessments.json"
    md.write_text(render_markdown(assessments, label), encoding="utf-8")
    html.write_text(render_html(assessments, label), encoding="utf-8")
    js.write_text(json.dumps(render_json(assessments), indent=2), encoding="utf-8")
    return [md, html, js]


def cmd_report(args: argparse.Namespace) -> int:
    data = json.loads(Path(args.assessments).read_text(encoding="utf-8"))
    # Round-trip through dicts: rebuild lightweight Assessment objects.
    from .models import MappingFinding

    assessments = []
    for d in data:
        a = Assessment(
            name=d["name"], path=d["path"], score=d["score"], tier=d["tier"],
            recommendation=d["recommendation"], suggested_template=d["suggested_template"],
            blockers=d.get("blockers", []), rework_items=d.get("rework_items", []),
            rationale=d.get("rationale", []), claude_notes=d.get("claude_notes", ""),
        )
        a.findings = [MappingFinding(**f) for f in d.get("findings", [])]
        assessments.append(a)
    paths = _write_reports(assessments, Path(args.outdir), args.label)
    for p in paths:
        print(f"Wrote {p}")
    return 0


def cmd_run(args: argparse.Namespace) -> int:
    root = Path(args.workspace).expanduser()
    if not root.is_dir():
        print(f"Not a directory: {root}", file=sys.stderr)
        return 2
    inv = scan_workspace(root)
    print(f"Scanned {len(inv.assemblies)} assembly file(s) under {root}")
    use_claude = args.claude and not args.no_claude
    assessments, status = _assess(inv, use_claude)
    if status:
        print(status, file=sys.stderr)
    outdir = Path(args.outdir)
    paths = _write_reports(assessments, outdir, args.label)
    skel_dir = outdir / "skeletons"
    skel_dir.mkdir(exist_ok=True)
    for asm in inv.assemblies:
        skeleton = build_skeleton(asm)
        (skel_dir / f"{asm.name}.skeleton.json").write_text(json.dumps(skeleton, indent=2), encoding="utf-8")
    counts: dict[str, int] = {}
    for a in assessments:
        counts[a.recommendation] = counts.get(a.recommendation, 0) + 1
    print(
        f"\U0001f7e2 Migrate now: {counts.get('MIGRATE_NOW', 0)}   "
        f"\U0001f7e1 With rework: {counts.get('MIGRATE_WITH_REWORK', 0)}   "
        f"\U0001f534 Defer: {counts.get('DEFER', 0)}"
    )
    for a in assessments:
        print(f"  [{a.recommendation:>20}] {a.name}  score={a.score} ({a.tier})")
    for p in paths:
        print(f"Wrote {p}")
    print(f"Wrote {len(inv.assemblies)} skeleton(s) -> {skel_dir}")
    return 0


def cmd_mcp(_args: argparse.Namespace) -> int:
    from .mcp_server import mcp

    mcp.run()
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="orchestrate-migrate",
        description="Assess Workday Studio integrations for migration to Workday Orchestrate.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("scan", help="Scan a Studio workspace into inventory.json")
    p.add_argument("workspace")
    p.add_argument("-o", "--output", default="inventory.json")
    p.set_defaults(func=cmd_scan)

    p = sub.add_parser("assess", help="Score a workspace or inventory.json")
    p.add_argument("source", help="Workspace directory or inventory.json")
    p.add_argument("-o", "--output", default="assessments.json")
    p.add_argument("--claude", action="store_true", help="Refine with the Anthropic API")
    p.set_defaults(func=cmd_assess)

    p = sub.add_parser("skeleton", help="Draft an Orchestrate build checklist for one assembly")
    p.add_argument("assembly", help="Path to assembly.xml / *.assembly")
    p.add_argument("-o", "--output", default="")
    p.set_defaults(func=cmd_skeleton)

    p = sub.add_parser("report", help="Render reports from assessments.json")
    p.add_argument("--assessments", default="assessments.json")
    p.add_argument("--outdir", default="reports")
    p.add_argument("--label", default="")
    p.set_defaults(func=cmd_report)

    p = sub.add_parser("run", help="scan + assess + report in one shot")
    p.add_argument("workspace")
    p.add_argument("--outdir", default="reports")
    p.add_argument("--label", default="")
    p.add_argument("--claude", action="store_true", help="Refine with the Anthropic API")
    p.add_argument("--no-claude", action="store_true", help="Force-disable Claude refinement")
    p.set_defaults(func=cmd_run)

    p = sub.add_parser("mcp", help="Start the MCP server (stdio)")
    p.set_defaults(func=cmd_mcp)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
