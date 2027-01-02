# OpenRGD Cognition

## COG-AI-01C.4.2 owner-state review candidate

The existing Conversation can be fenced by the reviewed Core ActiveReader and
consult one exact module through the existing passive Manager lifecycle status.
These optional trusted-host bindings are restricted to a synthetic review
session. Owner generation changes discard the turn and close that session;
Manager loss withdraws the binding. Neither constitutes live selection,
endpoint availability or an operation grant. The normal CLI remains unchanged.
[Scope and acceptance](docs/COG-AI-01C4.2-ACTIVE-PROFILE-MODULE-STATE.md).

## COG-AI-01C.4 connected context candidate

The existing conversation can report which owner context is connected, and a
trusted local host can provision the existing RI metadata reader and reference
consumer for one explicit observation-reference query. Default operation has
no owner connections. No owner grant, sensor, payload, transport or History
store is opened by the CLI. [Scope and owner gates](docs/COG-AI-01C4-CONNECTED-CONTEXT.md).

## COG-AI-01C.3 conversation candidate

`rgd-cognition converse --context-profile-root /approved/source --context-source-root sha256:REVIEWED_ROOT`
uses the existing local runtime and verified profile; no Qdrant or model needed.
`rgd-cognition knowledge play` uses the same conversational adapter for the existing
static corpus. One short-lived typed focus enables bounded follow-ups and evidence
explanations. `/reset` clears it. Ordinary direct provider opt-in remains unchanged;
context-resolved follow-ups and supplied-profile conversation stay local.
[Scope and acceptance](docs/COG-AI-01C3-CONVERSATION.md).

## COG-AI-01C.2 profile awareness candidate

`rgd-cognition self-knowledge --help` reads an explicitly supplied, independently
pinned source through the existing Core-backed resolver. The selected-module
projection is local, read-only and separate from the closed context slice.
Persona and aspiration IDs require explicit local disclosure and kernel selection.
The two RGD Profile default Orchestra weights are optional soft declarations.
The interactive CLI uses this same projection before knowledge retrieval.
See [C.2 ownership and acceptance](docs/COG-AI-01C2-PROFILE-AWARENESS.md).

## COG-AI-01C.1 integration candidate

The existing Foundation, opt-in RI UTC compatibility and grounded knowledge
playground now share one installable wheel. This is a draft read-only local
candidate, not a service, new identity authority or robot deployment.

- `rgd-cognition status`: local status, no credentials or provider call.
- `rgd-cognition profile --help`: existing Core-backed source inspection.
- `rgd-cognition knowledge play --help`: reviewed static knowledge, optional
  explicitly approved provider attempt, local identity/status interception.
- `rgd-cognition knowledge smoke --help`: existing synthetic Qdrant qualification.

See [C.1 scope and acceptance](docs/COG-AI-01C1-RUNTIME-KNOWLEDGE.md).
The Foundation-only historical notes below still describe that isolated path.

**COG-0.1 / 0.1.0a1 — consolidated candidate, non-normative, offline lab.**

The reviewed candidate includes RGD context, C1 Attention, one opt-in Core-B Work
admission, synthetic Core-D Oneiric projection, RI reference/binding and RC02A
lifecycle/result hardening. C0 is a historical lab path, not a second runtime
admission. The default CLI remains the original synthetic Foundation replay.
[Consolidation and packaging](docs/COG-RC-03C.md) · [Milestones](docs/ROADMAP.md).

A first executable foundation for OpenRGD cognitive orchestration, not a complete
intelligent robot, a deployed daemon, or a wrapper that gives an LLM motor access.
The current reasoner is deterministic and deliberately limited. No language model,
Chronon store, physical identity verifier, Voice device or remote GPU is connected.

## Foundation (original laboratory path)

```text
Typed input -> unbound context -> bounded attention queue -> memory availability
            -> deterministic assessment -> CognitiveProposal + CognitiveTrace
```

- Eight strict candidate schema definitions; bounded JSON, unknown-field rejection,
  duplicate-key/nonfinite protection and explicit timestamp validation.
- Reference-only context with distinct robot/life/agent/persona fields. They remain
  null/UNBOUND. A source digest supplied by a caller is DECLARED_ONLY, not verified.
- Two-lane attention queue, bounded deduplication, identity-collision detection,
  per-host alias isolation, local residence TTL and observation-lane fairness.
- Typed unavailable memory boundary, without reimplementing `RecallBundle`.
- Deterministic status/identity/memory replies or abstention. Provider output is a
  constrained assessment, never arbitrary tools, raw commands or a prompt authority.
- Structured trace without transcript, raw audio/video or private chain of thought.
- Synthetic replay and negative tests; no network client, process launcher, CAN,
  serial, Body Adapter, dynamic plugin loader, persistence or auto-install code.

## Run locally in a development environment

Python 3.10+ is the target. Initial dependency installation requires package access;
subsequent execution of the synthetic demo requires no network.

```bash
python -m venv .venv
# Linux/macOS: source .venv/bin/activate
# PowerShell: .\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-ci.txt
python -m pip install --no-build-isolation --no-deps -e .
python -m unittest discover -s tests -v
python -m rgd_cognition demo --events 1000
```

The demo generates only project-owned SYNTHETIC events for `lab-robot`; it never
reads Paky-01, a microphone, a local database, credentials or existing recordings.
All successful outputs say `identity_status=UNBOUND`, `memory_status=NOT_CONNECTED`
and `actuation_interface=false`. These are lab states, not physical attestations.

## Honest limits

This is a synchronous Python library + CLI, **not yet an installed service**.
The queue must be pumped by its caller. TTL is checked on dequeue and before
publication; it is not an autonomous erasure timer. `close()` releases buffered
references, not a secure-memory-erasure guarantee. Deduplication ends when its
bounded cache evicts a key; it is not durable exactly-once delivery.

In-process reasoners are trusted development code. Budget overruns are detected
**after** return, not preempted. Network model adapters require a future bounded
RPC/cancellation design and a separate egress/privacy review. The current code
cannot answer general questions or verify external evidence references.

No claim of N150 performance, physical safety, live voice integration or OS-level
sandbox enforcement is made. `may_actuate=false` alone cannot establish isolation.
See [SECURITY.md](SECURITY.md) and [local verification](docs/VALIDATION.md).

## Architecture and next steps

The five RGD microkernels — Safety, Life, Work, Relation, Imagination — remain
first-class architecture owned by OpenRGD, not subsystems whose authority this
repository absorbs. The COG-local Core-B candidate owns bounded Work admission in its session; no
canonical ABI promotion or Core authority is implied.
Chronograf/Chronon own time/history; Memory owns projections; World providers own
predictions; the independent Somatic safety path owns any future physical execution.

- [Architecture and ownership](docs/ARCHITECTURE.md)
- [Candidate contracts](contracts/README.md) and [maturity](contracts/STATUS.json)
- [Roadmap and review gates](docs/ROADMAP.md)
- [Contribution policy](CONTRIBUTING.md)

All changes are proposed through branches and pull requests. Do not merge/release,
register this module in the Console, create Life identities, or deploy on Paky-01
as a consequence of this foundation PR alone. The protected-main ruleset is active (operator-managed); review and applicable
checks are still required. Documentation alone cannot enforce host isolation or
authorize deployment.
