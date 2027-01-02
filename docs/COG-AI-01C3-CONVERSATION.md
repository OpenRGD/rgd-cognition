# COG-AI-01C.3 — Grounded Conversational Intelligence

DRAFT · foreground local conversation · candidate previews only.

Base: accepted C.2 #44 at `921bf4c489433d9cee18f2e4558c8bf38f97e3f5`, tree
`e522062528dd183594ea7e380484343424955276`. Preserve #43/#44 and their
wheel artifacts. Same CognitiveHost / RGDGroundedHost / RGDContextResolver /
LocalSession, same C.2 disclosure, same Playground, provider wire and evidence
selection. No schema, Core pin, dependency, transport or authority change.

## Behavior

One volatile typed focus per foreground session, 120 seconds from its last
grounded turn. It stores a topic or a single selected joint/body referent,
source/revision and receipt commitments, not prior user text or a new memory
database. Ordinary acknowledgements and source explanations do not extend
freshness. Reset, exit, expiry, failed source check, unrelated or ambiguous
turn, owner-needed/refused action and review-only model output clear or do
not seed focus. The existing private Playground attempt receipts are retained
for their original custody purpose; no new transcript file or durable recall.

The conversation adapter recognizes bounded IT/EN follow-up references, not
general pronoun resolution. A profile follow-up selects an existing C.2 topic;
a corpus follow-up substitutes only the previously selected typed referent in
an exact supported question and reruns the same resolver. The prior focus must
still be fresh at publication; cross-source references are rejected. A generated follow-up
never goes to a provider. Unknown references request clarification. A
provenance question rechecks the source and reports the previous receipt and
selected source hashes. A compact outer reply binds the current question,
resolved question (hash only), prior reply, underlying receipt and source
revision. No authority is granted by baseline agreement, receipt or wording.
Profile replies render only eligible C.2 fields in ordinary sentences; nominal
record counts are not physical topology. The detailed original report remains
available through diagnostics or self-knowledge.

Use `rgd-cognition converse` with the same explicit C.2 profile arguments and
disclosure flags; no Qdrant or external AI. `rgd-cognition knowledge play`
uses this same adapter over the existing corpus and retains the explicit
single-turn BYOK approval path only when unbound. The current direct question
is the only user text sent under that original policy; no prior context,
profile, source records or rewritten follow-up sent. Supplied-profile mode
still blocks provider egress. Separate corpus is labeled, never an identity
binding. /reset clears focus, /exit closes. Default output is conversational;
--diagnostics exposes the candidate envelope and original evidence.

## Acceptance

Keep prior exact-scope checks on frozen C.2/C.1; enforce this exact successor
delta. Reuse existing C.2 actual exported fixtures for one installed
conversation test: profile continuity, source explanation, unselected values
withheld, reset/expiry/session separation, source change, real CLI stdin.
Extend the same Qdrant smoke with four queries for count follow-up and
single-joint current-state boundary; reuse existing model, volume and resolver.
No independent benchmark, new corpus/index, paid model call or new deployment.
Fedora acceptance should use the existing manually exported test profile and
the new exact wheel, in its own env. A real user can ask Chi sei?, E il nome?,
E le preferenze?, Come lo sai?, /reset, E il nome?, /exit.

This is a bounded first conversational capability, not open-domain dialogue,
LLM free prose, durable Memory, live identity/selection, sensor access, Work
admission, service startup or automatic Voice readback. C.4 connects qualified
owner context; broad semantic conversation and any provider policy expansion
need separate evidence. All PRs stay draft/candidate only.
