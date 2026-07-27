from pathlib import Path

from orchestrate_migrate.parser import scan_workspace
from orchestrate_migrate.report import render_html, render_markdown
from orchestrate_migrate.scoring import assess_inventory

FIXTURES = Path(__file__).parent / "fixtures" / "studio_workspace"


def _assessments():
    return assess_inventory(scan_workspace(FIXTURES))


def test_markdown_report_contains_every_integration_and_disclaimer():
    md = render_markdown(_assessments(), label="unit-test")
    for name in (
        "INT010_Worker_Snapshot_To_SFTP",
        "INT030_Payroll_Interface_Legacy",
        "SUB_Audit_Logger",
    ):
        assert name in md
    assert "unit-test" in md
    assert "not affiliated with Workday, Inc." in md
    assert "Migrate now" in md and "Defer" in md


def test_markdown_shows_blockers_for_deferred_integration():
    md = render_markdown(_assessments())
    assert "Blockers" in md
    assert "java" in md.lower()


def test_html_report_is_self_contained_and_escaped():
    html = render_html(_assessments(), label="<script>alert(1)</script>")
    assert "<script>alert(1)</script>" not in html  # label is escaped
    assert "&lt;script&gt;" in html
    assert "http" not in html.split("</style>")[0].split("<style>")[-1]  # no external CSS
    assert "INT040_Benefits_Carrier_File" in html


def test_claude_notes_render_when_present():
    assessments = _assessments()
    assessments[0].claude_notes = "Prototype the RaaS pull first."
    md = render_markdown(assessments)
    html = render_html(assessments)
    assert "Prototype the RaaS pull first." in md
    assert "Prototype the RaaS pull first." in html
