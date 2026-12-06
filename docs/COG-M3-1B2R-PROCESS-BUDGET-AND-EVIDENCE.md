# COG-M3.1B.2R — Process Budget & Partial Evidence Recovery

6 December 2026 · synthetic diagnostic candidate, no deployment.
Frozen parent COG #24 15aad68016c31a98a253271d9ecd1014d240d100, 20/20 CI.
Actual N150 trial: https://github.com/OpenRGD/rgd-cognition/pull/24#issuecomment-7456982893.
The original report SHA-256 is
aea552cfa775da81b2ce9fad15c6a806b8c72744e6962544fc6e4ed1c751e49a.
Seven completed requests, eighth timed out, execution_pass=false. 0.5B
four persisted rows; 1.5B three log-only rows. All completed responses fail
the contract/usefulness/750ms criteria. CPU exhaustion is a hypothesis:
155.67 CPU seconds after the third 1.5B request, previous sustained case
56.56 CPU seconds, original process RLIMIT_CPU=(180,185). The timeout did
not preserve the exit signal. Do not assert the historical cause.

## Original evidence recovery

Keep exact parent checkout, build receipt, binary, models, venv and results.
Read the original report and service.log; verify known original report
hash, canonical projection SHA-256 of all seven rows from the operator's pasted
terminal (281c1f7b6f958e57af4ee2a0d0cef7a174270234ea3fb4a7f94b8cd2306fee99),
original scope/failure flags, bounded seven rows and order, original
prompt hashes, output hashes, negative gates and the four report/log rows
equality. Produce a new historical-recovery.json with distinct origins
REPORT_AND_LOG and LOG_ONLY, source hashes and an explicit missing eighth
row (TIMEOUT_NO_COMPLETION). No invented completion, modified original,
authority, or claim that local hashes authenticate the operator.

## Diagnostic sequence and evidence

A separate checkout under stage/diagnostic-code supplies the successor.
Use native_host's actual original build receipt, pins, cgroup/namespace
checks, model hashes and binary. Do not rebuild or reinstall on the N150.
The only new execution is two predeclared independent 1.5B sessions:
session 0 LOW_RATE then SUSTAINED_RATE; session 1 same two cases in a fresh
process. Each process has the same 180/185 CPU seconds, 45s HTTP and 60s
startup deadline, 128 generated tokens, 2048 context and two threads.
Same 750ms cognitive criterion, prompt hashes, grammar, model, evaluator.
No automatic retry, no 0.5B rerun, no pooling with the original 7/8.
Failure ends the diagnostic plan. Fresh process per pair is an explicit
experimental design, not an operational Work quota reset or extension.
Both sessions must complete for diagnostic execution PASS; original
four-consecutive-request experiment stays incomplete regardless.

Existing baseline has no per-request observation API. A narrow, versioned
diagnostic companion reuses baseline HTTP, limits, model prompt, fixture
generation, evaluator, resource probe and native stage verification;
its observed request/response sequence preserves the original fields and
checks. Historical files and runtime remain unchanged, no new production
provider/scheduler. Verify actual process RLIMIT_CPU before requests.
Record per-request CPU/RSS samples, remaining observed soft/hard CPU allowance,
phase and phase elapsed time, failure type, HTTP deadline,
observed child returncode before cleanup, signals requested by supervisor,
final returncode, cleanup error and reaped-child CPU delta. SIGXCPU observed before
cleanup indicates receipt of that signal, not proof who sent it. SIGKILL
alone is ambiguous. If child is still alive at HTTP failure, do not call
it a CPU limit failure. Record supervisor TERM/KILL separately. No stderr
capture; actual source of a signal or a stalled provider can remain unknown.
No stronger process-tree sandbox claim than the existing systemd cgroup.

Exclusive finite JSONL events with sequence, previous record SHA-256,
record digest and fsync per event. Completed responses checkpointed before
next request. New results directory; never append to a prior attempt.
After failure record cleanup, no next model; incomplete/torn final record
or missing terminal event never implies PASS. Inspect reads committed
prefix without repair or restarting. Digest chain is content consistency,
not an authenticated durable audit ledger or power-loss guarantee.
Derived summary separates execution, quality, latency and original failure.
The entire previous result remains preserved; source code/runtime/Work,
authorization/TTL, RI and installed service unchanged.

## Acceptance and operation

CI runs offline recovery/tamper/torn-tail/real test-child SIGXCPU and TERM,
partial timeout with real sleeping child, exact scope and shell checks on
Python 3.10/3.12. Separate Ubuntu22.04 native CI stages frozen #24 and tests
the actual two short 1.5B sessions with the new diagnostic checkout.
The CI profile has no historical N150 report and skips historical recovery.
Real N150 operator execution requires exact reviewed successor CI and a
fresh 5GiB MemAvailable check; same transient service and resource caps,
writable new results directory only. Retain all artifacts on failure.
Inspect and send historical-recovery.json, events.jsonl, diagnostic-report.json
if produced, service.log and hashes; confirm unit inactive. No automatic
reruns or changes to original report. Separate M3.1B.3 packaging and
M3.1C assessment/snapshot gates; neither model is eligible. No physical
work or live input.
