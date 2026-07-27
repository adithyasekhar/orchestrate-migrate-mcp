"""Tolerant parser for Workday Studio assembly XML.

Studio assemblies in the wild vary by Studio version and by how much they
were hand-edited, so this parser never trusts a single strategy:

1. XML parse (namespace-agnostic, local names only) to walk the mediation
   pipeline in document order and classify components against a taxonomy.
2. Targeted regex passes over the raw text for endpoint extraction (WWS,
   RaaS, REST, external hosts) and for anything the XML pass missed.
3. If the file is not even well-formed XML (it happens), fall back to a
   pure-regex component census and record a warning instead of crashing.
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from pathlib import Path

from .models import AssemblyInventory, ComponentUse, FlowStep, Inventory

ASSEMBLY_GLOBS = ("**/assembly.xml", "**/*.assembly")

# ---------------------------------------------------------------------------
# Component taxonomy: category -> local tag names (exact match, lowercased).
# Kept intentionally wide; unknown mediation tags land in "other".
# ---------------------------------------------------------------------------
TAXONOMY: dict[str, frozenset[str]] = {
    "trigger": frozenset({
        "workday-in", "ws-in", "http-in", "local-in", "listener", "scheduled-in", "launch",
    }),
    "workday_call": frozenset({
        "workday-out", "workday-out-rest", "workday-read", "workday-write",
        "workday-raas", "raas", "report-out",
    }),
    "delivery": frozenset({
        "sftp-out", "ftp-out", "ftps-out", "http-out", "email-out", "smtp-out",
        "file-out", "as2-out", "delivery", "attachment-out",
    }),
    "transform_xslt": frozenset({"xslt", "transform", "xsl"}),
    "script_mvel": frozenset({"mvel", "script", "eval"}),
    "custom_java": frozenset({"java", "java-class", "custom-java", "invoke-java"}),
    "flow_split": frozenset({"split", "splitter"}),
    "flow_aggregate": frozenset({"aggregate", "aggregator", "collect"}),
    "flow_route": frozenset({"route", "choice", "when", "otherwise", "filter"}),
    "flow_loop": frozenset({"loop", "foreach", "for-each", "iterate", "while"}),
    "async_queue": frozenset({"queue", "async", "enqueue", "dequeue", "parallel", "spawn"}),
    "subassembly_call": frozenset({"call", "invoke-assembly", "sub-assembly", "subassembly"}),
    "error_handling": frozenset({
        "error-handler", "on-error", "catch", "raise-error", "compensate", "retry", "rethrow",
    }),
    "state_props": frozenset({
        "set-props", "props", "variable", "set-variable", "copy", "write-props",
    }),
    "packaging": frozenset({
        "zip", "unzip", "gzip", "gunzip", "pgp-encrypt", "pgp-decrypt", "encrypt", "decrypt",
        "compress", "decompress", "base64-encode", "base64-decode",
    }),
}

# Structural / documentation tags that are never mediation steps.
_IGNORED = frozenset({
    "assembly", "mediation", "pipeline", "description", "documentation", "doc",
    "layout", "diagram", "notes", "comment", "id", "name", "value", "property",
    "properties", "parameter", "parameters", "header", "headers", "body", "part",
    "input", "output", "expression", "namespace", "namespaces", "attempt",
})

_TAG_TO_CATEGORY: dict[str, str] = {
    tag: cat for cat, tags in TAXONOMY.items() for tag in tags
}

# ---------------------------------------------------------------------------
# Endpoint regexes (tolerant of hand-parameterized URLs).
# ---------------------------------------------------------------------------
_WWS_URL = re.compile(
    r"ccx/service/(?!customreport2)([A-Za-z0-9_\-]+)/([A-Za-z_]+)(?:/(v?[\d.]+))?"
)
_RAAS_URL = re.compile(
    r"ccx/service/customreport2/([A-Za-z0-9_\-]+)/([A-Za-z0-9_\-%.@]+)/([A-Za-z0-9_\-%.]+)"
)
_REST_URL = re.compile(r"ccx/api/([A-Za-z0-9_\-/.{}]+)")
_EXTERNAL_URL = re.compile(r"\b(?:https?|sftp|ftps)://([A-Za-z0-9.\-]+)[^\s\"'<>]*")
_WORKDAY_HOSTS = ("workday.com", "workdaysuv.com", "myworkday.com")
_SUBASSEMBLY_REF = re.compile(r"\b([A-Za-z0-9_\-]+\.assembly)\b")

# Regex fallback census for non-well-formed XML: match opening tags only.
_OPEN_TAG = re.compile(r"<\s*(?:[A-Za-z0-9_.\-]+:)?([A-Za-z][A-Za-z0-9_\-]*)[\s/>]")

_DETAIL_ATTRS = ("name", "url", "endpoint", "address", "file", "class", "ref", "report")


def _local(tag: str) -> str:
    """'{urn:com.workday/esb/assembly}mvel' -> 'mvel'."""
    return tag.rsplit("}", 1)[-1].lower()


def find_assembly_files(root: Path) -> list[Path]:
    files: list[Path] = []
    for pattern in ASSEMBLY_GLOBS:
        files.extend(p for p in root.glob(pattern) if p.is_file())
    return sorted(set(files))


def _integration_name(path: Path, root: Path) -> str:
    """INTxxx_Foo/assembly.xml -> INTxxx_Foo;  SUB_Bar.assembly -> SUB_Bar."""
    if path.name.lower() == "assembly.xml":
        return path.parent.name or path.stem
    return path.stem


def _classify(tag: str) -> str | None:
    """Return the taxonomy category for a local tag, 'other' for unknown
    mediation-looking tags, or None for structural tags to skip."""
    if tag in _IGNORED:
        return None
    if tag in _TAG_TO_CATEGORY:
        return _TAG_TO_CATEGORY[tag]
    # Unknown but shaped like a mediation step (transport-ish suffix/prefix).
    if tag.endswith(("-in", "-out")) or tag.startswith(("wd-", "int-")):
        return "other"
    return None


def _detail_of(elem: ET.Element) -> str:
    for attr in _DETAIL_ATTRS:
        v = elem.get(attr, "").strip()
        if v:
            return f"{attr}={v}"[:120]
    return ""


def _census_from_xml(text: str, asm: AssemblyInventory) -> None:
    root = ET.fromstring(text)
    order = 0
    uses: dict[tuple[str, str], ComponentUse] = {}
    for elem in root.iter():
        tag = _local(elem.tag)
        category = _classify(tag)
        if category is None:
            continue
        order += 1
        detail = _detail_of(elem)
        key = (tag, category)
        use = uses.get(key)
        if use is None:
            use = uses[key] = ComponentUse(tag=tag, category=category, count=0)
            asm.components.append(use)
        use.count += 1
        if detail and len(use.samples) < 3:
            use.samples.append(detail)
        asm.flow.append(FlowStep(order=order, tag=tag, category=category, detail=detail))


def _census_from_regex(text: str, asm: AssemblyInventory) -> None:
    order = 0
    uses: dict[tuple[str, str], ComponentUse] = {}
    for m in _OPEN_TAG.finditer(text):
        tag = m.group(1).lower()
        category = _classify(tag)
        if category is None:
            continue
        order += 1
        key = (tag, category)
        use = uses.get(key)
        if use is None:
            use = uses[key] = ComponentUse(tag=tag, category=category, count=0)
            asm.components.append(use)
        use.count += 1
        asm.flow.append(FlowStep(order=order, tag=tag, category=category))


def _extract_endpoints(text: str, asm: AssemblyInventory) -> None:
    services: dict[str, str] = {}
    for m in _WWS_URL.finditer(text):
        service, version = m.group(2), m.group(3) or ""
        if version and not version.startswith("v"):
            version = f"v{version}"
        if service not in services or (version and not services[service]):
            services[service] = version
    asm.wws_services = sorted(
        f"{svc} {ver}".strip() for svc, ver in services.items()
    )

    asm.raas_reports = sorted({m.group(3) for m in _RAAS_URL.finditer(text)})
    asm.rest_endpoints = sorted({m.group(1).rstrip("/") for m in _REST_URL.finditer(text)})
    asm.external_hosts = sorted({
        m.group(1)
        for m in _EXTERNAL_URL.finditer(text)
        if "." in m.group(1)
        and m.group(1) != "localhost"
        and not any(h in m.group(1) for h in _WORKDAY_HOSTS)
    })
    asm.subassembly_refs = sorted({
        ref for ref in _SUBASSEMBLY_REF.findall(text)
        if ref.lower() != Path(asm.path).name.lower()
    })


def scan_assembly(path: Path, root: Path | None = None) -> AssemblyInventory:
    """Parse one assembly file into an inventory entry. Never raises on
    malformed content — degrades to regex parsing with a warning."""
    root = root or path.parent
    asm = AssemblyInventory(name=_integration_name(path, root), path=str(path))
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        asm.warnings.append(f"Could not read file: {exc}")
        return asm

    try:
        _census_from_xml(text, asm)
    except ET.ParseError as exc:
        asm.warnings.append(
            f"Not well-formed XML ({exc}); component census fell back to "
            "regex scanning — treat counts as approximate."
        )
        _census_from_regex(text, asm)

    _extract_endpoints(text, asm)

    if not asm.components:
        asm.warnings.append(
            "No recognizable mediation components found — file may be a stub, "
            "a diagram artifact, or use an unknown Studio dialect."
        )
    return asm


def scan_workspace(root: Path) -> Inventory:
    """Scan a directory tree for Studio assemblies."""
    inv = Inventory(root=str(root))
    for path in find_assembly_files(root):
        inv.assemblies.append(scan_assembly(path, root))
    return inv
