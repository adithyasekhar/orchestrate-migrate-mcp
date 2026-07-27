import json
from pathlib import Path

from orchestrate_migrate.cli import main

FIXTURES = Path(__file__).parent / "fixtures" / "studio_workspace"


def test_scan_writes_inventory(tmp_path, capsys):
    out = tmp_path / "inventory.json"
    assert main(["scan", str(FIXTURES), "-o", str(out)]) == 0
    data = json.loads(out.read_text())
    assert len(data["assemblies"]) == 5
    assert "Scanned 5" in capsys.readouterr().out


def test_assess_from_workspace_and_from_inventory(tmp_path):
    inv = tmp_path / "inventory.json"
    a1 = tmp_path / "a1.json"
    a2 = tmp_path / "a2.json"
    assert main(["scan", str(FIXTURES), "-o", str(inv)]) == 0
    assert main(["assess", str(FIXTURES), "-o", str(a1)]) == 0
    assert main(["assess", str(inv), "-o", str(a2)]) == 0
    # Same results whether assessing live or from a saved inventory.
    assert json.loads(a1.read_text()) == json.loads(a2.read_text())


def test_skeleton_command(tmp_path):
    out = tmp_path / "skel.json"
    asm = FIXTURES / "INT030_Payroll_Interface_Legacy" / "assembly.xml"
    assert main(["skeleton", str(asm), "-o", str(out)]) == 0
    skel = json.loads(out.read_text())
    assert skel["orchestration"] == "INT030_Payroll_Interface_Legacy"
    assert skel["todos"]


def test_run_end_to_end(tmp_path, capsys):
    outdir = tmp_path / "reports"
    assert main([
        "run", str(FIXTURES), "--outdir", str(outdir),
        "--label", "cli-e2e", "--no-claude",
    ]) == 0
    assert (outdir / "migration-assessment.md").stat().st_size > 0
    assert (outdir / "migration-assessment.html").stat().st_size > 0
    assert (outdir / "assessments.json").stat().st_size > 0
    skeletons = list((outdir / "skeletons").glob("*.skeleton.json"))
    assert len(skeletons) == 5
    out = capsys.readouterr().out
    assert "Migrate now" in out


def test_report_from_saved_assessments(tmp_path):
    assessments = tmp_path / "assessments.json"
    outdir = tmp_path / "reports"
    assert main(["assess", str(FIXTURES), "-o", str(assessments)]) == 0
    assert main([
        "report", "--assessments", str(assessments),
        "--outdir", str(outdir), "--label", "saved",
    ]) == 0
    md = (outdir / "migration-assessment.md").read_text()
    assert "saved" in md


def test_scan_rejects_missing_directory(tmp_path):
    assert main(["scan", str(tmp_path / "nope")]) == 2
