"""Data models for the Studio -> Orchestrate migration assessor.

Everything is a plain dataclass with a ``to_dict`` so outputs stay
JSON-serializable and auditable end to end.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

# Migration-mapping statuses, ordered from best to worst.
SUPPORTED = "SUPPORTED"
PARTIAL = "PARTIAL"
MANUAL = "MANUAL"
BLOCKER = "BLOCKER"

STATUS_ORDER = (SUPPORTED, PARTIAL, MANUAL, BLOCKER)

# Complexity tiers.
TIER_LOW = "LOW"
TIER_MEDIUM = "MEDIUM"
TIER_HIGH = "HIGH"

# Portfolio recommendations (traffic-light).
REC_MIGRATE_NOW = "MIGRATE_NOW"        # green  — strong rebuild candidate
REC_MIGRATE_WITH_REWORK = "MIGRATE_WITH_REWORK"  # yellow — plan rework items first
REC_DEFER = "DEFER"                    # red    — keep in Studio until redesigned


@dataclass
class ComponentUse:
    """One kind of Studio component observed in an assembly."""

    tag: str                      # local XML tag as seen (e.g. "mvel", "sftp-out")
    category: str                 # taxonomy category (e.g. "script_mvel")
    count: int = 1
    samples: list[str] = field(default_factory=list)  # short evidence snippets

    def to_dict(self) -> dict[str, Any]:
        return {
            "tag": self.tag,
            "category": self.category,
            "count": self.count,
            "samples": self.samples,
        }


@dataclass
class FlowStep:
    """A step in document order — used to draft the Orchestrate skeleton."""

    order: int
    tag: str
    category: str
    detail: str = ""              # name/endpoint/attr summary when available

    def to_dict(self) -> dict[str, Any]:
        return {"order": self.order, "tag": self.tag, "category": self.category,
                "detail": self.detail}


@dataclass
class AssemblyInventory:
    """Everything we could statically learn about one Studio assembly."""

    name: str
    path: str
    components: list[ComponentUse] = field(default_factory=list)
    flow: list[FlowStep] = field(default_factory=list)
    wws_services: list[str] = field(default_factory=list)      # "Human_Resources v34.0"
    raas_reports: list[str] = field(default_factory=list)
    rest_endpoints: list[str] = field(default_factory=list)
    external_hosts: list[str] = field(default_factory=list)
    subassembly_refs: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def component(self, category: str) -> ComponentUse | None:
        for c in self.components:
            if c.category == category:
                return c
        return None

    def total_steps(self) -> int:
        return sum(c.count for c in self.components)

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "path": self.path,
            "components": [c.to_dict() for c in self.components],
            "flow": [s.to_dict() for s in self.flow],
            "wws_services": self.wws_services,
            "raas_reports": self.raas_reports,
            "rest_endpoints": self.rest_endpoints,
            "external_hosts": self.external_hosts,
            "subassembly_refs": self.subassembly_refs,
            "warnings": self.warnings,
        }


@dataclass
class Inventory:
    """A scanned workspace: one entry per assembly found."""

    root: str
    assemblies: list[AssemblyInventory] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {"root": self.root, "assemblies": [a.to_dict() for a in self.assemblies]}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Inventory:
        inv = cls(root=data.get("root", ""))
        for a in data.get("assemblies", []):
            asm = AssemblyInventory(name=a["name"], path=a["path"])
            asm.components = [
                ComponentUse(tag=c["tag"], category=c["category"], count=c["count"],
                             samples=c.get("samples", []))
                for c in a.get("components", [])
            ]
            asm.flow = [
                FlowStep(order=s["order"], tag=s["tag"], category=s["category"],
                         detail=s.get("detail", ""))
                for s in a.get("flow", [])
            ]
            asm.wws_services = a.get("wws_services", [])
            asm.raas_reports = a.get("raas_reports", [])
            asm.rest_endpoints = a.get("rest_endpoints", [])
            asm.external_hosts = a.get("external_hosts", [])
            asm.subassembly_refs = a.get("subassembly_refs", [])
            asm.warnings = a.get("warnings", [])
            inv.assemblies.append(asm)
        return inv


@dataclass
class MappingFinding:
    """How one component category of one assembly maps onto Orchestrate."""

    category: str
    tag: str
    count: int
    status: str                   # SUPPORTED / PARTIAL / MANUAL / BLOCKER
    orchestrate_equivalent: str
    note: str
    points: int                   # contribution to the complexity score
    evidence: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "category": self.category,
            "tag": self.tag,
            "count": self.count,
            "status": self.status,
            "orchestrate_equivalent": self.orchestrate_equivalent,
            "note": self.note,
            "points": self.points,
            "evidence": self.evidence,
        }


@dataclass
class Assessment:
    """The migration assessment for one assembly."""

    name: str
    path: str
    score: int
    tier: str                     # LOW / MEDIUM / HIGH
    recommendation: str           # MIGRATE_NOW / MIGRATE_WITH_REWORK / DEFER
    suggested_template: str
    findings: list[MappingFinding] = field(default_factory=list)
    blockers: list[str] = field(default_factory=list)
    rework_items: list[str] = field(default_factory=list)
    rationale: list[str] = field(default_factory=list)   # evidence sentences
    claude_notes: str = ""        # optional Claude-written migration narrative

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "path": self.path,
            "score": self.score,
            "tier": self.tier,
            "recommendation": self.recommendation,
            "suggested_template": self.suggested_template,
            "findings": [f.to_dict() for f in self.findings],
            "blockers": self.blockers,
            "rework_items": self.rework_items,
            "rationale": self.rationale,
            "claude_notes": self.claude_notes,
        }
