# COG-M2.1B.3A — Attention Session Lifecycle & Work Fencing

29 November 2026 · offline synthetic consumer lab, not a live adapter.
Base COG #20 `99132874426718c6a42ca392573bc8e74d558a7b`. Single shared contract remains
[RI-LIVE-01 #15](https://github.com/OpenRGD/rgd-reality-ingress/pull/15)
and [D01–D07 register](https://github.com/OpenRGD/rgd-reality-ingress/pull/15#issuecomment-7253396248).
[B.3 owner disposition D04](https://github.com/OpenRGD/rgd-reality-ingress/pull/15#issuecomment-7253916976)
agrees terminal fencing and full evidence authorization coverage.
B.1 joint confirmation and B.2 owner release implementation remain open.
PERIPH #3 C.4B.2A has provider design only; no real grant or transport here.

## One existing Work owner

Add an opt-in **AttentionSessionLab** (fixture-only). It constructs the existing
CoreBAttentionHost with the actual current RGDContextResolver and fixed existing
synthetic binding, default AttentionPolicy and existing Work Limits. No worker,
service, transport, new admission, authority issuer, schema, or second goal
scheduler. Nothing calls it from existing runtime. Existing C1, Core-B,
RI04, worker, service, schemas and installed baseline unchanged.

The synthetic host supplies a synchronous `read_current(scope)` returning
one immutable `FixtureLease` or denial. This internal fixture projection is
not a proposed wire ABI or real credential. It uses one fixed scope, generation
and monotonic expiry, covering ALL contributing samples, max 60 s; no per-item
delegation, refresh or renewal. Scope includes local runtime, attention session,
fixture binding, current context revision and purpose cognition. No source or
model provides the authority. Actual external validation/qualified mapping/
authentic revocation notices belong to owners and B.3B/B.4, not this module.

Each owner-thread operation re-reads current authority before and after calling
the existing Work/Attention methods. Same-domain original fixture receipt
must equal original sample host receipt. Every sample's full C1 max age must
fit within the unchanged lease (a deliberately stricter sufficient condition
than checking only the oldest cue). Stale or too-short sample withheld,
transient window invalidated; no restamping, no shorter fabricated TTL.
The existing C1 handles gaps/replay/quotas and Core-B owns lifetime projection,
admission, tickets, budget, outcome and context checks. An explicit gap clears
only the existing attention window. One small map retains only admitted goal
deadlines for post-operation release checks; no parallel job state. It is
bounded by the existing finite Work/Attention quotas.

On denial, expiry, scope/generation/deadline change, confirmed stream loss,
invalid clock/context or failed Work transition, latch terminal, detach and
call actual existing host.close(), purge the companion deadlines and check
zero reservations. No restart of the object. Explicit new fixture host needs a
separate current owner decision and new runtime/attention session; a stale
ticket cannot resume. Caller-pumped heartbeat (including NO_SAMPLE) performs
current authority and Work expiry checks without injecting input. No independent
timer or asynchronous cancellation. Resource state remains explicit. Result
finish requires a currently running Work ticket before the existing idempotency
path; no cached re-disclosure. Post-check evidence deadline also bounds returned
cue/goal/ticket/result. Heartbeat returns the post-check Work state; a ticket
is withheld if the post-check consumes its running budget or changes generation. A revoke during a Work call can leave an internal
admission/completion before the post-check; it is withheld and the session
closed, not retroactively undone. Already returned bytes cannot be recalled.
No externally linearizable authorization or distributed revocation latency
claim. Trusted callbacks must return within their owner-reviewed bound;
this lab cannot forcibly interrupt them. Foreign/reentrant owner calls fail
before mutation. Cleanup failure reports FAULT, not a clean pass.

## Validation

Actual pinned Core source `afe1a831b950a4e6560f0285a0103fc4eaa343b7`
and Core-B `55a034ceb1cdaab8bed6848fcdde85c9436bc9e0`, synthetic clock,
existing fixture data, no sensor, network, device or provider. CI Python
3.10/3.12 normal/-O and installed wheel outside checkout. 26 distinct tests cover valid
single admission and UNVERIFIED completion, short lease and exact bound,
original receipt, gaps/replay, heartbeat expiry, revocation before/during
admission/finish, post-result deadline, scope/generation, no late disclosure,
context/clock invalidation, explicit stream loss and new session, foreign
thread/reentry. These are local ordering and closure tests; not RI port
conformance, permission or host acceptance. All prior pins and regressions
preserved with exact historical RI04 check and new successor scope.

## Related owner handoff / next

EVOL-D2-03 [Core #39 handoff](https://github.com/OpenRGD/openrgd/blob/4a14e72e0642d4a9345641f5aad70893daf20e8a/contracts/evolution/v0.2.0/EVOL_D2_OWNER_HANDOFF.md):
ACCEPT design, HOLD positive identity. Current context SESSION_SCOPED/null
Life stays unchanged. A future separately reviewed versioned context must
bind exact accepted body/binding and current activation/fence/lease/policy;
source root alone insufficient. Existing close/fence semantics remain the
consumer's enforcement; no EVOL-issued grant or identity injection.

B.3B will consume the actual RI B.2 owner interface only after review, including
per-release and per-consumption actual authority checks, delivery/clock mapping,
loss/revoke/expiry without input, all contributing authorizations and race
tests. B.4 chooses one transport jointly with RI/PERIPH and tests actual
isolation. Current lab has no provider, worker, real lease, operational data
release or hardware. Do not deploy or repin. No modification to accepted
01D synthetic installation; independent review/main integration still pending.
