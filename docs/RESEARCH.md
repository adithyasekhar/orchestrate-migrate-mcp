# Research notes — Studio → Orchestrate migration assessment (July 2026)

Compiled before building this tool, to validate the scope against what the
market and Workday itself already cover.

## What Orchestrate is, and where it stands

- **Workday Orchestrate went GA on September 20, 2025 (2025R2)** as Workday's
  third integration tool alongside EIB and Studio. The public guidance is
  explicitly *not* rip-and-replace: "Use EIB for simple bulk loads. Keep
  Studio for complex legacy integrations you already run and trust. Use
  Orchestrate for everything new" — and rebuild Studio integrations in
  Orchestrate "when they need significant change."
  ([Incubane — Workday Orchestrate is generally available](https://www.incubane.com/insights/workday-orchestrate-is-generally-available))
- **Capabilities have grown fast through 2025–2026**: Copilot-assisted flow
  building in Orchestration Builder, visual step-replay debugging, API
  polling, integration triggers/chaining, runtime extended from 20 minutes to
  **48 hours**, REST + SOAP support, and a centralized developer platform at
  developer.workday.com.
  ([Agilysis — Workday Orchestrate updates](https://www.agilysis.com/workday-orchestrate-updates/))
- **Practitioners report the transition is easier than expected** for common
  patterns: the Integration System Template (IST) directly covers Studio's
  bread and butter (flat-file retrieval/delivery, post-processing, scheduled
  or manual launches), and the Business Process Template can trigger on BP
  Cancel/Rescind — something Studio cannot do directly.
  ([i8CLOUD — Orchestrate vs. Studio integrations](https://www.i8cloudconsulting.com/blog/workday-orchestrate-vs-studio-integrations-easier-than-you-think))
- Workday's broader platform push (Illuminate agents, agent platform) is
  aimed at HR/finance work, not at assessing legacy Studio estates.
  ([Workday newsroom — Illuminate expansion](https://newsroom.workday.com/2025-09-16-Workday-Illuminate-TM-Expands-with-New-AI-Agents-for-HR,-Finance,-and-Industry),
  [CIO — new agents, new cloud, developer platform](https://www.cio.com/article/4057792/workday-unveils-new-agents-a-new-cloud-and-a-developer-platform.html))

## The gap this tool fills

Everything above is about **building new flows**. Nothing public — from
Workday or from partners — takes a customer's *existing Studio workspace*
and answers the portfolio question every integration team now faces:

> Of our N Studio integrations, which should be rebuilt in Orchestrate
> first, which need rework before they can move, and which should stay in
> Studio for now?

Consulting firms sell this as a manual "integration readiness" assessment
engagement ([INSPYR — Workday integration readiness](https://www.inspyrsolutions.com/workday-integration-readiness/)),
which confirms both the demand and the absence of tooling. Orchestrate's
Copilot drafts new flows from prompts; it does not read `assembly.xml`.

So this MCP does the deterministic half of that engagement from files you
already have: parse Studio assembly XML (tolerantly — real assemblies are
hand-edited and messy), census the mediation components, map each component
to its Orchestrate equivalent with an explicit status
(SUPPORTED / PARTIAL / MANUAL / BLOCKER), score complexity, and emit an
evidence-backed portfolio report plus a per-integration Orchestrate build
checklist ("skeleton").

## Mapping assumptions baked into `mapping.py`

Derived from the sources above; revisit each release cycle:

| Studio pattern | Orchestrate status | Basis |
|---|---|---|
| Scheduled/file-based flows, SFTP/HTTP/email delivery | SUPPORTED | IST covers retrieval, delivery, post-processing (i8CLOUD) |
| BP-event entry points | SUPPORTED | BP Template, incl. Cancel/Rescind (i8CLOUD) |
| WWS SOAP / REST / RaaS calls | SUPPORTED | SOAP + REST support, 48h runtime (Agilysis) |
| Routing/branching, bounded loops, subflows | SUPPORTED | Orchestrate conditions, loops, reusable subflows (Incubane) |
| XSLT transforms | PARTIAL | No XSLT runtime; rebuild as transform steps |
| Splitter/aggregator at volume | PARTIAL | Loops exist; large-volume streaming unproven vs Studio |
| PGP/zip packaging | PARTIAL | Delivery-level config; verify cipher coverage |
| MVEL scripts | MANUAL | No MVEL runtime; hand rewrite |
| Queue/async fan-out | MANUAL | No queue primitive; redesign (48h runtime often makes sequential viable) |
| Custom Java | BLOCKER | No custom Java runtime in Orchestrate |

Point weights and tier thresholds are documented in `scoring.py`; they are
planning aids calibrated to relative rebuild effort, not effort quotes.

## Scope decisions

- **Files in, files out.** No tenant credentials; runs on a Studio workspace
  export you already have on disk. Matches the conventions of
  [release-impact-agent](https://github.com/adithyasekhar/release-impact-agent).
- **Deterministic core, optional Claude layer.** Scores and recommendations
  never depend on an LLM; with `ANTHROPIC_API_KEY` set, Claude adds a short
  migration narrative per integration (sequencing, risks, what to prototype).
- **Skeletons are checklists, not code.** Orchestrate flows are authored
  tenant-side in Orchestration Builder; generating pseudo-flow JSON that maps
  each Studio step keeps the output honest and immediately usable.
