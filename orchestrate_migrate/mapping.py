"""Studio component -> Workday Orchestrate capability mapping.

The mapping is the heart of the assessment and is deliberately a static,
reviewable table. Statuses:

* SUPPORTED — a first-class Orchestrate equivalent exists (score cheap).
* PARTIAL   — an equivalent exists but the logic must be rebuilt, not moved.
* MANUAL    — no equivalent; the pattern needs a redesign in Orchestrate terms.
* BLOCKER   — cannot be represented in Orchestrate today; keep in Studio or
              redesign the integration around it.

Point weights feed the complexity score (see scoring.py). They encode
relative rebuild effort per occurrence, calibrated against the public
guidance summarized in docs/RESEARCH.md.
"""

from __future__ import annotations

from dataclasses import dataclass

from .models import BLOCKER, MANUAL, PARTIAL, SUPPORTED


@dataclass(frozen=True)
class MappingRule:
    status: str
    orchestrate_equivalent: str
    note: str
    points: int          # effort points per occurrence
    count_cap: int = 5   # occurrences beyond the cap stop adding points


MAPPING: dict[str, MappingRule] = {
    "trigger": MappingRule(
        SUPPORTED,
        "Orchestration trigger (scheduled, business-process event, or API call)",
        "Orchestrate supports scheduled, BP-event, and API-triggered launches; "
        "BP Cancel/Rescind triggers are actually richer than Studio's.",
        2,
    ),
    "workday_call": MappingRule(
        SUPPORTED,
        "Workday connector step (WWS SOAP, REST, RaaS)",
        "Orchestrate calls WWS SOAP and Workday REST natively; RaaS via HTTP step.",
        1,
    ),
    "delivery": MappingRule(
        SUPPORTED,
        "IST delivery / connector step (SFTP, HTTP, email)",
        "The Integration System Template covers flat-file retrieval and delivery.",
        2,
    ),
    "transform_xslt": MappingRule(
        PARTIAL,
        "Orchestrate data-transform steps",
        "XSLT does not port as-is; each stylesheet must be rebuilt as "
        "Orchestrate transform logic. Budget per stylesheet.",
        5,
    ),
    "script_mvel": MappingRule(
        MANUAL,
        "Orchestrate expressions / functions",
        "MVEL scripting has no runtime in Orchestrate; every script needs a "
        "hand rewrite and re-test.",
        8,
    ),
    "custom_java": MappingRule(
        BLOCKER,
        "None — no custom Java runtime in Orchestrate",
        "Custom Java steps cannot run in Orchestrate. Either redesign the "
        "logic natively or keep this integration in Studio.",
        20,
        count_cap=3,
    ),
    "flow_split": MappingRule(
        PARTIAL,
        "Loop / iterate over collections",
        "Simple splits map to loops; high-volume streaming splits are a "
        "Studio strength and need a volume test in Orchestrate first.",
        6,
    ),
    "flow_aggregate": MappingRule(
        PARTIAL,
        "Collect results within loop scope",
        "Re-aggregation must be re-modeled; verify memory behavior at volume.",
        6,
    ),
    "flow_route": MappingRule(
        SUPPORTED,
        "Condition / branch steps",
        "Routing and choice map directly to Orchestrate conditions.",
        1,
    ),
    "flow_loop": MappingRule(
        SUPPORTED,
        "Loop steps",
        "Bounded loops are first-class in Orchestrate.",
        2,
    ),
    "async_queue": MappingRule(
        MANUAL,
        "Chained orchestrations / subflows",
        "Queue-based async fan-out has no direct primitive; redesign as "
        "chained orchestrations or accept sequential execution (48h runtime "
        "makes that viable more often than Studio's 20-minute-era habits assume).",
        10,
    ),
    "subassembly_call": MappingRule(
        SUPPORTED,
        "Reusable subflow",
        "Sub-assembly calls map to Orchestrate reusable subflows.",
        2,
    ),
    "error_handling": MappingRule(
        PARTIAL,
        "Error boundaries + status-based custom messages",
        "Error semantics differ; each handler must be re-modeled per step, "
        "though Orchestrate's status messages simplify many cases.",
        3,
    ),
    "state_props": MappingRule(
        SUPPORTED,
        "Flow variables",
        "Properties/variables map to orchestration variables.",
        1,
        count_cap=3,
    ),
    "packaging": MappingRule(
        PARTIAL,
        "Delivery configuration (PGP, zip) where available",
        "PGP/compression are delivery-level config in ISTs; verify the exact "
        "cipher/format is offered before committing.",
        3,
    ),
    "other": MappingRule(
        MANUAL,
        "Unmapped — review manually",
        "Component not recognized by the taxonomy; inspect the assembly and "
        "classify it by hand.",
        4,
    ),
}


def rule_for(category: str) -> MappingRule:
    return MAPPING.get(category, MAPPING["other"])
