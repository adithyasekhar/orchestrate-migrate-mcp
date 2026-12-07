"""MCP server mode — drive the assessor from Claude Desktop or Claude Code.

Requires the optional dependency:  pip install "orchestrate-migrate-mcp[mcp]"
Register with:  claude mcp add orchestrate-migrate -- orchestrate-migrate mcp
"""

from __future__ import annotations

import json
from pathlib import Path

try:
    from mcp.server.fastmcp import FastMCP
except ImportError as exc:  # pragma: no cover
    raise SystemExit(
        "MCP mode needs the 'mcp' package: pip install 'orchestrate-migrate-mcp[mcp]'"
    ) from exc

from .claude_layer import refine_assessments
from .models import Assessment, Inventory
from .parser import scan_assembly, scan_workspace
from .report import render_html, render_json, render_markdown
from .scoring import assess_inventory
from .skeleton import build_skeleton

mcp = FastMCP(
    "orchestrate-migrate",
    instructions=(
        "Workday Studio -> Orchestrate migration assessor. Typical flow: "
        "scan_studio_workspace on the user's Studio workspace, then "
        "assess_portfolio, then generate_assessment_report. Use "
        "analyze_assembly / explain_assessment to drill into one integration "
        "and draft_orchestrate_skeleton to get a build checklist. All scoring "
        "is deterministic and evidence-backed; treat recommendations as "
        "planning advice, not effort quotes."
    ),
)

_state: dict = {"inventory": None, "assessments": None}


@mcp.tool()
def scan_studio_workspace(workspace_path: str) -> str:
    """Scan a Workday Studio workspace (folder tree) for assembly files.

    Finds assembly.xml / *.assembly files, parses each tolerantly, and
    returns a JSON inventory: components per assembly, WWS/RaaS/REST
    dependencies, external hosts, and parser warnings.
    """
    root = Path(workspace_path).expanduser()
    if not root.is_dir():
        return json.dumps({"error": f"Not a directory: {root}"})
    inv = scan_workspace(root)
    _state["inventory"] = inv
    _state["assessments"] = None
    return json.dumps(inv.to_dict(), indent=2)


@mcp.tool()
def analyze_assembly(assembly_path: str) -> str:
    """Deep-parse a single Studio assembly file.

    Returns the full component census in document order plus endpoint
    dependencies — useful before drafting a skeleton or challenging a score.
    """
    path = Path(assembly_path).expanduser()
    if not path.is_file():
        return json.dumps({"error": f"Not a file: {path}"})
    return json.dumps(scan_assembly(path).to_dict(), indent=2)


@mcp.tool()
def assess_portfolio(workspace_path: str = "", use_claude: bool = False) -> str:
    """Complexity-score every scanned assembly for Orchestrate migratability.

    Uses the inventory from scan_studio_workspace, or scans workspace_path
    if given. Each assessment carries a deterministic score, LOW/MEDIUM/HIGH
    tier, a MIGRATE_NOW / MIGRATE_WITH_REWORK / DEFER recommendation, and
    per-component evidence. Set use_claude=true (needs ANTHROPIC_API_KEY)
    to add a Claude-written migration note per integration.
    """
    inv: Inventory | None = _state.get("inventory")
    if workspace_path:
        root = Path(workspace_path).expanduser()
        if not root.is_dir():
            return json.dumps({"error": f"Not a directory: {root}"})
        inv = scan_workspace(root)
        _state["inventory"] = inv
    if inv is None:
        return json.dumps({"error": "Run scan_studio_workspace first (or pass workspace_path)."})
    assessments = assess_inventory(inv)
    status = ""
    if use_claude:
        assessments, status = refine_assessments(assessments)
    _state["assessments"] = assessments
    counts: dict[str, int] = {}
    for a in assessments:
        counts[a.recommendation] = counts.get(a.recommendation, 0) + 1
    return json.dumps(
        {
            "summary": counts,
            "claude_status": status,
            "assessments": render_json(assessments),
        },
        indent=2,
    )


@mcp.tool()
def explain_assessment(integration_name: str) -> str:
    """Show the full evidence trail behind one integration's score.

    Run assess_portfolio first. Returns the component mapping findings,
    points, blockers, rework items, and rationale for the named integration.
    """
    assessments: list[Assessment] | None = _state.get("assessments")
    if not assessments:
        return json.dumps({"error": "Run assess_portfolio first."})
    for a in assessments:
        if a.name.lower() == integration_name.lower():
            return json.dumps(a.to_dict(), indent=2)
    return json.dumps({
        "error": f"No assessment named {integration_name!r}.",
        "available": [a.name for a in assessments],
    })


@mcp.tool()
def draft_orchestrate_skeleton(assembly_path: str) -> str:
    """Draft an Orchestrate build checklist for one Studio assembly.

    Returns the suggested template (IST vs Business Process), trigger
    configuration, every Studio step mapped to its Orchestrate equivalent in
    original order, and explicit TODOs for PARTIAL/MANUAL/BLOCKER steps.
    """
    path = Path(assembly_path).expanduser()
    if not path.is_file():
        return json.dumps({"error": f"Not a file: {path}"})
    return json.dumps(build_skeleton(scan_assembly(path)), indent=2)


@mcp.tool()
def generate_assessment_report(output_dir: str, label: str = "") -> str:
    """Write Markdown + HTML + JSON assessment reports to output_dir.

    Run assess_portfolio first. Returns the written file paths.
    """
    assessments: list[Assessment] | None = _state.get("assessments")
    if not assessments:
        return json.dumps({"error": "Run assess_portfolio first."})
    outdir = Path(output_dir).expanduser()
    outdir.mkdir(parents=True, exist_ok=True)
    md = outdir / "migration-assessment.md"
    html = outdir / "migration-assessment.html"
    js = outdir / "assessments.json"
    md.write_text(render_markdown(assessments, label), encoding="utf-8")
    html.write_text(render_html(assessments, label), encoding="utf-8")
    js.write_text(json.dumps(render_json(assessments), indent=2), encoding="utf-8")
    return json.dumps({"written": [str(md), str(html), str(js)]})
