"""Optional Claude refinement layer.

The core assessment is deterministic and never requires an API key. When
``ANTHROPIC_API_KEY`` is set (and the ``anthropic`` package is installed),
this layer asks Claude to write a short migration narrative per assembly:
sequencing advice, risk callouts, and what to prototype first. Claude only
*annotates* — scores, tiers, and recommendations are never changed by it.
"""

from __future__ import annotations

import json
import os

from .models import Assessment

_MODEL = os.environ.get("ORCHESTRATE_MIGRATE_MODEL", "claude-sonnet-4-5")
_MAX_ASSEMBLIES = 25  # keep a portfolio call bounded

_SYSTEM = (
    "You are a Workday integration architect reviewing a static migration "
    "assessment of Workday Studio integrations targeting Workday Orchestrate. "
    "For each assessment you receive, write a 3-5 sentence migration note: "
    "what to prototype first, the riskiest rework item, and any sequencing "
    "advice. Be concrete and reference the actual components listed. Do not "
    "restate the score. Respond with a JSON object mapping assembly name to note."
)


def claude_available() -> bool:
    if not os.environ.get("ANTHROPIC_API_KEY"):
        return False
    try:
        import anthropic  # noqa: F401
    except ImportError:
        return False
    return True


def refine_assessments(assessments: list[Assessment]) -> tuple[list[Assessment], str]:
    """Annotate assessments with Claude notes. Returns (assessments, status).

    On any failure the deterministic results are returned untouched and the
    status string says why — callers can surface it but never crash.
    """
    if not assessments:
        return assessments, "nothing to refine"
    if not claude_available():
        return assessments, (
            "Claude refinement skipped: set ANTHROPIC_API_KEY and "
            "`pip install 'orchestrate-migrate-mcp[claude]'` to enable it."
        )

    import anthropic

    payload = [
        {
            "name": a.name,
            "tier": a.tier,
            "recommendation": a.recommendation,
            "blockers": a.blockers,
            "rework_items": a.rework_items,
            "components": [
                {"tag": f.tag, "count": f.count, "status": f.status}
                for f in a.findings
            ],
        }
        for a in assessments[:_MAX_ASSEMBLIES]
    ]

    try:
        client = anthropic.Anthropic()
        message = client.messages.create(
            model=_MODEL,
            max_tokens=4000,
            system=_SYSTEM,
            messages=[{"role": "user", "content": json.dumps(payload)}],
        )
        text = "".join(b.text for b in message.content if getattr(b, "type", "") == "text")
        start, end = text.find("{"), text.rfind("}")
        notes = json.loads(text[start : end + 1]) if start >= 0 else {}
    except Exception as exc:
        return assessments, f"Claude refinement failed ({exc.__class__.__name__}: {exc})"

    annotated = 0
    for a in assessments:
        note = notes.get(a.name)
        if isinstance(note, str) and note.strip():
            a.claude_notes = note.strip()
            annotated += 1
    return assessments, f"Claude annotated {annotated}/{len(assessments)} assessment(s)."
