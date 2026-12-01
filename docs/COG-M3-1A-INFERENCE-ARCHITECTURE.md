# COG-M3.1A — Cognitive Inference Architecture

1 December 2026 · offline candidate · SESSION_SCOPED · INTERNAL_READ_ONLY.
Based on COG #21 `3e745b3c66698d55f0de0914ad6dfe314e90e4b3` (17/17 workflow families green).
Independent of future RI B.2/B.3B; no live source, provider, new permission,
network, process launcher, deployment or positive Life identity.

## 1. Architecture reconciliation (actual pinned source)

| Existing component | Reuse / boundary |
|---|---|
| Foundation `reasoning.py` / `CognitiveHost` | Historical deterministic Reasoner and input-event turn host. Its post-return budget is not preemption; do not make a second admission/worker pipeline. Keep historical ABI. |
| C1 `ImuAttention` and `CoreBAttentionHost` | Existing evidence fingerprint, uncertainty cue and original TTL. Do not copy detector, threshold or agenda. |
| Core-B `KernelSession` | Sole admission, ticket, generation, budget, state transitions and `finish` / `validate_result_bundle`. No provider is a Work owner. |
| 01A/01B `RuntimeLab` / `WorkerLab` | Reuse lifecycle, one-flight, bounded IPC, process deadline, detach then TERM/KILL/reap. Current private job snapshot and fixed fixture protocol remain historical and unchanged. |
| B.3A `AttentionSessionLab` | Actual current-context and synthetic lease fencing, pre/post checks, heartbeat during silence, terminal close. No live authority claim. |
| RI03/RI04 and RI-LIVE-01 | RI owns original evidence, correlation and access/release. No archive-to-FRESH promotion, copied store, normalizer or port. |
| Core-C/D and EVOL | Context source integrity is not enrollment. No positive identity or Memory/History writer. Oneiric interpretation field cannot carry arbitrary inference text. |
| 01C/N150 lab | Exact installed fixture baseline unchanged; denies new sockets. New provider process/egress profile needs its own review and actual isolation tests. |

Critical gap: 01B sends only refs, then checks a deterministic reference-presence
response. Actual inference needs authorized content, not just identifiers. C1
cue refs commit to exact original normalized records and source scope; the
owner must supply those records while current, never reconstruct values from
hashes, reread unauthorized archive data or extend TTL to wait for a model.

```text
existing RI/current fixture owner -> C1 -> Core-B / Work (ADMIT)
  -> immutable current ticket + owner-approved evidence projection
  -> one bounded provider call in separate execution compartment
  <- untrusted candidate response
  -> structural + evidence + ticket + deadline validation
  -> existing Work.finish / Outcome + CognitiveTraceCoreB
  -> current authority/time check -> optional approved ephemeral disclosure
```

No new Work admission, goal generation from model output, command/effect,
tool use, credentials, conversation history or autonomous retry.

## 2. First task and executable M3.1A seam

Use existing `cog.task.v1:imu-uncertainty`, not a chatbot or general robot
planner. First question: which observations support an investigation and
what remains unknown about the sensor frame/calibration/time? A sensor-axis
rotation hint is an unverified hypothesis, not a body pose, fall diagnosis,
calibration or action. Existing C1 owns the reason; no second detector.

Add pure `inference_fixture.py` with disabled-by-default policy and three
functions: prepare a bounded fixture request from exact existing admitted
goal/detail/current ticket and authorized synthetic sample records; validate
untrusted reply bytes; match an ephemeral candidate to an existing validated
Work outcome/trace. Uses existing cue_goal, CoreBSchema, C1 fingerprint,
bounded codec and Work bundle validator. No IO, worker invocation, model,
store, new Work operation, new shared schema or real release. A pure
PreparedFixture is not an authenticated dispatch ticket or current grant.
Owner must supply actual current snapshots and authorized data; caller is
trusted, reply untrusted. Tests explicitly execute actual Work via B.3A
using one current synthetic job, not a new inference supervisor.

Before projecting, match the full original records to every admitted ref,
including original source scope and order. Provider sees only task, existing
cue reason, opaque request/ticket commitments, exact referenced acceleration
and angular-rate vectors, fixed limitations and proposed limits. No raw
publisher/host IDs, time stamps, source paths, raw RGD profile, roles, secrets,
tokens, arbitrary strings/prompts, user data or full original record. Source
sample labels do not establish physical truth. No provider retrieval or
retention of source data in A.

Candidate replies have a closed local fixture shape (request ID/hash,
ticket digest, one existing Work code, 0–2 typed findings and 0–4 missing
evidence codes). Evidence citations must be from exact projected set, no
duplicate/unknown refs. Calibration unresolved is an allowed candidate;
possible sensor-axis rotation needs existing C1 sustained-rate reason and
its complete evidence window. ANALYSIS_COMPLETE requires supported
candidate findings; INSUFFICIENT_EVIDENCE requires missing evidence;
ABSTAIN has no findings. Preserve existing Work semantics: ABSTAIN completes
unverified; INSUFFICIENT_EVIDENCE pauses with the original remaining
reservation until expiry/explicit close or a separately authorized resume.
No automatic resumption or repeated inference is introduced. Mandatory
unknowns remain host-derived. No free
text, tool, action, next goal, capability, status upgrade or arbitrary
provider return. This is intentionally a small first vocabulary, not a
general explanation language or proof of factual correctness.

Existing Work.finish accepts only code and evidence refs for this task.
Its Outcome/trace remain UNVERIFIED, interpretation null; never overload
Oneiric or canonical History. Pure companion binds response/request hashes
to actual Work trace/outcome commitments and exact ticket/context/generation/
admission, with may_disclose=false, grants_authority=false. It is not a
new authoritative result format or a public release. In particular Work
currently commits code and references, NOT the exact reply or findings.
Two compatible replies can match the same Work outcome; the companion
explicitly sets reply_committed_by_work=false and the negative test
characterizes this gap. Before a real provider result can be released,
require one owner-held exact request/reply commitment, consumed once,
bound through a separately reviewed Core-compatible assessment receipt
at the existing completion boundary; no second Work admission or history.
B.1/B.3 review must
decide actual approved local disclosure and a versioned general assessment
companion with Core, not silently change existing ABI. Owner must recheck
authorization/time after all validation and immediately before disclosure.

## 3. Provider strategy (proposal, no chosen vendor or installed model)

| Profile | Where inference executes | Entry criteria |
|---|---|---|
| FIXTURE | Current isolated synthetic lab | Only test bytes; no model. |
| LOCAL_CPU | Separate bounded worker/service on robot | Exact model/artifact/runtime/tokenizer/prompt revision and memory/CPU/latency acceptance. Default no egress, no sensor/device access. |
| LOCAL_WORKSTATION | Separate inference service on controlled workstation | Reviewed authenticated bounded transport, independent authorization for each export scope, exact remote model revision, quotas and cancellation. LAN is still a data egress boundary. |
| EXTERNAL_API | Separately approved provider | Explicit data disclosure purpose/consent, retention/training/region/cost policy, credentials only in dedicated owner service; deny by default, never automatic fallback. |

Choose a provider **by trusted task/profile policy** before dispatch, not
by model output, runtime discovery, model-supplied path/URL, dynamic import
or silent network fallback. Require reviewed manifest/model provenance,
tokenizer and prompt/template hashes, supported task/output profile,
locality, measured resource envelope and explicit model revision. Reuse
Module Manager for installation/discovery; don't invent a model installer or
trust issuer. Provider authentication is not robot/Life enrollment, RI grant,
or Work admission. Deterministic abstention on unavailable or over-budget
provider; no retry/switch that renews deadline or discloses more data.
No external SDKs, model downloads, prices or vendor integrations selected.

On N150 measured 01D baseline ~13.5 MiB at regime, ~18.35 MiB peak,
~0.407 core averaged and 11.169 ms p95 offer-to-tick (synthetic only).
Protect existing acquisition/Console/Pulse and safety; model overhead
is separate from these numbers. First compare small CPU model with
a controlled workstation using actual benchmark, not assume a model
fits. Warm model cost, cache, cold start, throughput and peak memory are
distinct from current runtime cost.

## 4. Budgets / cancellation

Existing first IMU goal has 1000 ms wall budget and two steps, original
C1 max age 3 s. Do not extend these just to fit LLM response time. A's
proposed fixture cap is 750 ms, hard max 1000 ms, 4096 B request and reply,
up to eight evidence records, requested 2048 input and 128 output tokens
(hard 256 output), one invocation per current ticket by future supervisor.
These are **proposals**, not tokenizer measurement or enforced real
compute/token budgets. Request/reply byte limits are not token limits.
Compute cap from min(original Work deadline, independently provided
authority expiry, actual remaining per-job wall allowance, profile cap),
floor whole ms, half-open expiry. Never use model wall time/UTC or arrival
to renew TTL. First profile requires full original eligible Work lifetime
within the authority window. Future actual execution additionally needs
independent real monotonic deadline, tokenization before dispatch, hard
generation limit, resource reservations and cancellation. No model-specific
quota reset, auto-resume, repeated inference or remote cost assumption.

Current Work lacks a public immutable per-job dispatch snapshot.
01B uses a narrow version-bound private reader. Request a reviewed
public accessor through Core/COG, or explicit owner-controlled snapshot
integration, not another private reader or duplicated reservation ledger.
A's test harness has only one job; uses aggregate remaining reservation
only in that fixture. It does NOT generalize aggregate budget to one
of several jobs. No worker path calls these pure functions automatically.

Retain B.3A/D04 terminal revoke/expiry/loss/generation/context fences,
continuous deadline supervision when no input, actual Work ticket before
finish, current authority before dispatch and after validation, no cached
result release. Internal completion before detected revocation is withheld,
not undone; already disclosed bytes cannot be recalled. Remote cancellation
and actual egress/retention guarantees require separately verified provider
and transport. Cancellation/cleanup failure must fault, not auto-restart.

## 5. Milestones and acceptance

| Increment | Deliverable / gate |
|---|---|
| M3.1A | Provider-neutral architecture and pure synthetic request/result conformance. Actual C1/Core-B/Work and B.3A, malicious reply tests, no model. |
| M3.1B | Exact local model/runtime/tokenizer selection and isolated provider lab, real model inference on synthetic fixtures, measured cold/warm latency, token/CPU/RAM budgets and failure cases. No automatic dispatch/live data. |
| M3.1C | Reviewed public Work snapshot and one-flight bounded execution/result integration with existing cancellation, real provider deadlines and D04 current checks. No change to historical runtime or schemas without explicit successor review. |
| M3.1D | Epistemic evaluation suite (grounding, abstention, missing/contradictory evidence, malformed/adversarial replies, unsupported claims), N150 vs controlled workstation benchmark. Separate resource acceptance; no actuation. |
| M3.1E | Optional remote-provider policy/egress and authenticated transport after owner approval, bounded costs and explicit data use; not required for local inference. |

A test suite (21 distinct methods): exact cue/admission/ticket/evidence association, changed data,
foreign scope, original and budget deadlines, actual Work completion and
trace association, negative reply parsing/bindings/unknown refs/authority
fields, conditional findings, abstention, revocation and no second completion.
Python 3.10/3.12 normal/-O/installed wheel with pinned actual Core source and
Core-B schema. No real inference, model accuracy, tokenizer/cost, process
cancellation, RI delivery, physical acceptance, or production performance
inferred. All prior source/schema/CI pins and installed candidate preserved.
RI B.2/B.3B/B.4, Chronograf D03, Core authority, M0 review, actual-host
burst-load acceptance and M4/M5 remain independent gates.
