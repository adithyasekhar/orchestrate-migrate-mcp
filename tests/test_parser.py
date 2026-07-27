from pathlib import Path

from orchestrate_migrate.parser import scan_assembly, scan_workspace

FIXTURES = Path(__file__).parent / "fixtures" / "studio_workspace"


def _category_counts(asm):
    counts: dict[str, int] = {}
    for c in asm.components:
        counts[c.category] = counts.get(c.category, 0) + c.count
    return counts


def test_workspace_scan_finds_all_assemblies():
    inv = scan_workspace(FIXTURES)
    names = {a.name for a in inv.assemblies}
    assert names == {
        "INT010_Worker_Snapshot_To_SFTP",
        "INT020_New_Hire_Event_Notifier",
        "INT030_Payroll_Interface_Legacy",
        "INT040_Benefits_Carrier_File",
        "SUB_Audit_Logger",
    }


def test_simple_assembly_census():
    asm = scan_assembly(
        FIXTURES / "INT010_Worker_Snapshot_To_SFTP" / "assembly.xml", FIXTURES
    )
    cats = _category_counts(asm)
    assert cats["trigger"] == 1
    assert cats["transform_xslt"] == 1
    assert cats["error_handling"] == 1
    assert cats["delivery"] == 2  # sftp-out + email-out
    assert asm.raas_reports == ["INT010_Worker_Snapshot"]
    assert "files.example-vendor.com" in asm.external_hosts
    assert not asm.warnings


def test_wws_service_and_version_extraction():
    asm = scan_assembly(
        FIXTURES / "INT020_New_Hire_Event_Notifier" / "assembly.xml", FIXTURES
    )
    assert "Staffing v40.0" in asm.wws_services
    assert "Human_Resources v40.0" in asm.wws_services
    assert "api.badgevendor.example.com" in asm.external_hosts


def test_complex_assembly_counts_scripting_and_java():
    asm = scan_assembly(
        FIXTURES / "INT030_Payroll_Interface_Legacy" / "assembly.xml", FIXTURES
    )
    cats = _category_counts(asm)
    assert cats["script_mvel"] == 3
    assert cats["custom_java"] == 1
    assert cats["flow_split"] == 1
    assert cats["flow_aggregate"] == 1
    assert cats["async_queue"] == 1
    assert cats["error_handling"] == 4  # 2 handlers + retry + raise-error
    assert asm.subassembly_refs == ["SUB_Audit_Logger.assembly"]


def test_malformed_xml_falls_back_to_regex_with_warning():
    asm = scan_assembly(FIXTURES / "shared" / "SUB_Audit_Logger.assembly", FIXTURES)
    assert asm.name == "SUB_Audit_Logger"
    assert any("Not well-formed XML" in w for w in asm.warnings)
    cats = _category_counts(asm)
    assert cats["trigger"] == 1
    assert cats["state_props"] == 2
    assert cats["delivery"] == 1


def test_flow_preserves_document_order():
    asm = scan_assembly(
        FIXTURES / "INT010_Worker_Snapshot_To_SFTP" / "assembly.xml", FIXTURES
    )
    tags = [s.tag for s in asm.flow]
    assert tags.index("local-in") < tags.index("workday-out") < tags.index("sftp-out")


def test_unreadable_content_never_raises(tmp_path):
    weird = tmp_path / "assembly.xml"
    weird.write_bytes(b"\xff\xfe\x00garbage < not xml at all")
    asm = scan_assembly(weird, tmp_path)
    assert asm.warnings  # degraded, but no exception
