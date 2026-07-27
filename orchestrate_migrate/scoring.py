"""Deterministic complexity scoring and migration recommendation.

Score model (documented so results are reproducible and arguable):

* Each component category contributes ``points * min(count, count_cap)``
  from the mapping table (mapping.py).
* A size factor adds ``total_steps // 10`` points so a 60-step assembly of
  "easy" components still reads as bigger than a 6-step one.
* Tiers:  LOW < 20  <= MEDIUM < 50 <= HIGH.

Recommendation:

* Any BLOCKER category present            -> DEFER (red)
* Any MANUAL category present, or HIGH    -> MIGRATE_WITH_REWORK (yellow)
* Otherwise                               -> MIGRATE_NOW (green)

Every finding carries evidence strings so the report is auditable.
"""

from __future__ import annotations

from .mapping import rule_for
from .models import (
    BLOCKER,
    MANUAL,
    REC_DEFER,
    REC_MIGRATE_NOW,
    REC_MIGRATE_WITH_REWORK,
    TIER_HIGH,
    TIER_LOW,
    TIER_MEDIUM,
    AssemblyInventory,
    Assessment,
    Inventory,
    MappingFinding,
)

TIER_MEDIUM_AT = 20
TIER_HIGH_AT = 50

# Trigger tags that indicate an event/listener entry point -> BP template.
_EVENT_TRIGGER_TAGS = frozenset({"ws-in", "http-in", "listener"})

TEMPLATE_BP = "Business Process Template (event-triggered orchestration)"
TEMPLATE_IST = "Integration System Template (scheduled / file-based orchestration)"


def _tier(score: int) -> str:
    if score >= TIER_HIGH_AT:
        return TIER_HIGH
    if score >= TIER_MEDIUM_AT:
        return TIER_MEDIUM
    return TIER_LOW


def suggested_template(asm: AssemblyInventory) -> str:
    for c in asm.components:
        if c.category == "trigger" and c.tag in _EVENT_TRIGGER_TAGS:
            return TEMPLATE_BP
    return TEMPLATE_IST


def assess_assembly(asm: AssemblyInventory) -> Assessment:
    findings: list[MappingFinding] = []
    blockers: list[str] = []
    rework: list[str] = []
    rationale: list[str] = []
    score = 0

    for use in sorted(asm.components, key=lambda c: (c.category, c.tag)):
        rule = rule_for(use.category)
        counted = min(use.count, rule.count_cap)
        points = rule.points * counted
        score += points
        finding = MappingFinding(
            category=use.category,
            tag=use.tag,
            count=use.count,
            status=rule.status,
            orchestrate_equivalent=rule.orchestrate_equivalent,
            note=rule.note,
            points=points,
            evidence=[
                f"{use.count}x <{use.tag}> in {asm.name}"
                + (f" (scored {counted}, capped)" if use.count > rule.count_cap else "")
            ] + [f"sample: {s}" for s in use.samples],
        )
        findings.append(finding)
        if rule.status == BLOCKER:
            blockers.append(f"<{use.tag}> x{use.count}: {rule.note}")
        elif rule.status == MANUAL:
            rework.append(f"<{use.tag}> x{use.count}: {rule.note}")

    size_points = asm.total_steps() // 10
    if size_points:
        score += size_points
        rationale.append(
            f"Size factor: {asm.total_steps()} mediation steps add {size_points} point(s)."
        )

    tier = _tier(score)
    if blockers:
        recommendation = REC_DEFER
        rationale.append(
            "BLOCKER component(s) present — Orchestrate cannot represent them today."
        )
    elif rework or tier == TIER_HIGH:
        recommendation = REC_MIGRATE_WITH_REWORK
        if rework:
            rationale.append("MANUAL rework item(s) must be redesigned before migrating.")
        if tier == TIER_HIGH:
            rationale.append(f"Complexity score {score} is in the HIGH tier (>= {TIER_HIGH_AT}).")
    else:
        recommendation = REC_MIGRATE_NOW
        rationale.append(
            f"All components map to Orchestrate equivalents; score {score} "
            f"is {tier} complexity."
        )

    for w in asm.warnings:
        rationale.append(f"Parser warning: {w}")

    return Assessment(
        name=asm.name,
        path=asm.path,
        score=score,
        tier=tier,
        recommendation=recommendation,
        suggested_template=suggested_template(asm),
        findings=findings,
        blockers=blockers,
        rework_items=rework,
        rationale=rationale,
    )


def assess_inventory(inv: Inventory) -> list[Assessment]:
    """Assess every assembly; sorted best migration candidates first."""
    order = {REC_MIGRATE_NOW: 0, REC_MIGRATE_WITH_REWORK: 1, REC_DEFER: 2}
    assessments = [assess_assembly(a) for a in inv.assemblies]
    assessments.sort(key=lambda a: (order.get(a.recommendation, 3), a.score, a.name))
    return assessments
