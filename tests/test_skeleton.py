from pathlib import Path

from orchestrate_migrate.parser import scan_assembly
from orchestrate_migrate.skeleton import build_skeleton

FIXTURES = Path(__file__).parent / "fixtures" / "studio_workspace"


def _skel(rel):
    return build_skeleton(scan_assembly(FIXTURES / rel, FIXTURES))


def test_simple_skeleton_has_schedule_trigger_and_ordered_steps():
    s = _skel("INT010_Worker_Snapshot_To_SFTP/assembly.xml")
    assert s["trigger"]["suggested_trigger"] == "schedule"
    orders = [step["order"] for step in s["steps"]]
    assert orders == sorted(orders)
    assert s["steps"], "expected mapped steps"


def test_event_assembly_gets_bp_trigger():
    s = _skel("INT020_New_Hire_Event_Notifier/assembly.xml")
    assert s["trigger"]["suggested_trigger"] == "business-process event"
    assert "Business Process" in s["suggested_template"]


def test_blocker_steps_produce_todos_and_flag():
    s = _skel("INT030_Payroll_Interface_Legacy/assembly.xml")
    assert s["buildable_as_is"] is False
    assert any("[BLOCKER]" in t for t in s["todos"])
    assert any("[MANUAL]" in t for t in s["todos"])
    java_steps = [x for x in s["steps"] if x["studio_component"] == "java"]
    assert java_steps and java_steps[0]["status"] == "BLOCKER"


def test_subassembly_refs_become_subflow_todo():
    s = _skel("INT040_Benefits_Carrier_File/assembly.xml")
    assert any("SUB_Audit_Logger.assembly" in t for t in s["todos"])
    assert s["endpoint_context"]["subassembly_refs"] == ["SUB_Audit_Logger.assembly"]


def test_skeleton_carries_disclaimer():
    s = _skel("INT010_Worker_Snapshot_To_SFTP/assembly.xml")
    assert "not runnable" in s["disclaimer"]
