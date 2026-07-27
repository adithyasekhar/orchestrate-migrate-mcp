from pathlib import Path

from orchestrate_migrate.models import (
    REC_DEFER,
    REC_MIGRATE_NOW,
    REC_MIGRATE_WITH_REWORK,
    TIER_HIGH,
    TIER_LOW,
    TIER_MEDIUM,
)
from orchestrate_migrate.parser import scan_workspace
from orchestrate_migrate.scoring import (
    TEMPLATE_BP,
    TEMPLATE_IST,
    assess_assembly,
    assess_inventory,
)

FIXTURES = Path(__file__).parent / "fixtures" / "studio_workspace"


def _assessments():
    return {a.name: a for a in assess_inventory(scan_workspace(FIXTURES))}


def test_simple_extract_is_green_and_low():
    a = _assessments()["INT010_Worker_Snapshot_To_SFTP"]
    assert a.score == 16
    assert a.tier == TIER_LOW
    assert a.recommendation == REC_MIGRATE_NOW
    assert a.suggested_template == TEMPLATE_IST
    assert not a.blockers


def test_event_listener_suggests_bp_template():
    a = _assessments()["INT020_New_Hire_Event_Notifier"]
    assert a.suggested_template == TEMPLATE_BP
    assert a.recommendation == REC_MIGRATE_NOW


def test_custom_java_is_a_blocker_and_defers():
    a = _assessments()["INT030_Payroll_Interface_Legacy"]
    assert a.tier == TIER_HIGH
    assert a.recommendation == REC_DEFER
    assert any("Java" in b or "java" in b for b in a.blockers)
    assert a.score >= 90


def test_mvel_forces_rework_recommendation():
    a = _assessments()["INT040_Benefits_Carrier_File"]
    assert a.score == 28
    assert a.tier == TIER_MEDIUM
    assert a.recommendation == REC_MIGRATE_WITH_REWORK
    assert any("mvel" in r for r in a.rework_items)


def test_portfolio_sorted_best_candidates_first():
    ranked = assess_inventory(scan_workspace(FIXTURES))
    recs = [a.recommendation for a in ranked]
    assert recs == sorted(
        recs,
        key=lambda r: {REC_MIGRATE_NOW: 0, REC_MIGRATE_WITH_REWORK: 1, REC_DEFER: 2}[r],
    )
    assert ranked[-1].name == "INT030_Payroll_Interface_Legacy"


def test_every_finding_carries_evidence():
    for a in _assessments().values():
        for f in a.findings:
            assert f.evidence, f"finding {f.tag} in {a.name} has no evidence"


def test_scores_are_deterministic():
    inv = scan_workspace(FIXTURES)
    first = {a.name: a.score for a in map(assess_assembly, inv.assemblies)}
    second = {a.name: a.score for a in map(assess_assembly, inv.assemblies)}
    assert first == second
