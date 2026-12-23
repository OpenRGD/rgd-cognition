# COG-AI-01B.3C.2A.8 — Independent Evaluation Runner & Immutable Results Freeze

23 Dec 2026. GO_AUTHORSHIP approved #39 at `dfcc10aa0a9dc3550117a56eb0943b32db2447dd`, methodology SHA256 d03d38f9f3212e9a7bfe082c351fd5a57dc1d8f1025637e90923fbfd86f52b49. Freeze that branch. Add this runner, documentation and CI only; do not modify R1 scoring/contract, #32, prior router/composer, profile or local model admission. No independent questions or gold used in B1. New execution manifest binds approved methodology plus exact new code/docs/workflow, producing a **new final-protocol candidate digest** for reviewer reconfirmation before final gold commitment. Do not use the old approved digest as an execution permit. Exact clean checkout head separately bound; CI merge checkout is not the final external B2 timestamp.

## Practical workflow

Use the existing Fedora venv, approved static corpus/receipt, E5 and Qdrant. No new packages, service, model, index or paid SDK. Commands:
    python -B scripts/cog_benchmark_runner_r1.py protocol
    python -B scripts/cog_benchmark_runner_r1.py author-packet
    python -B scripts/cog_benchmark_runner_r1.py source [source args]
    python -B scripts/cog_benchmark_runner_r1.py prepare --run-dir "$RUN" --public "$PUBLIC" --admission "$ADMISSION" --approve-admission-sha256 EXACT_ADMISSION_SHA [source args]
    python -B scripts/cog_benchmark_runner_r1.py baseline --run-dir "$RUN" [source args] --model-dir "$MODEL_DIR"
    with-robot-openai so101-dev python -B scripts/cog_benchmark_runner_r1.py send --run-dir "$RUN" --batch 1 --approve-plan-sha256 EXACT_PLAN_01_SHA
    # individually approve plans 02..06 in order; no automatic loop or retry
    python -B scripts/cog_benchmark_runner_r1.py stop --run-dir "$RUN" --reference REVIEWED_STOP_REFERENCE
    # stop only if needed; preserves unattempted/uncertain rows, cannot resume
    python -B scripts/cog_benchmark_runner_r1.py freeze --run-dir "$RUN" [source args]
    # give exact freeze hash to reviewer; receive separate B5 acknowledgement
    python -B scripts/cog_benchmark_runner_r1.py score --run-dir "$RUN" --approve-freeze-sha256 EXACT_FREEZE_SHA --reveal-ack "$ACK" --approve-reveal-ack-sha256 EXACT_ACK_SHA --gold "$GOLD" [source args]

Source args: --profile, --corpus, --receipt, --approve-sha256. Baseline alone requires --model-dir. Actual source is checked with inherited receipt lock and projection/receipt validation. Capture 48 complete filtered Qdrant reads once, every payload/rank and exact deterministic envelope/receipt committed; replay uses identical captured evidence across lanes and control, no fresh rank drift. Source rechecked before/after capture and at freeze/score. The scorer, metrics, normalization and semantic gate are exactly R1 functions. Both lanes and always-UNKNOWN control report strict and reason-free paired metrics, per-stratum/language/subtype/severity, raw evidence, severe errors, oracle, latency and reported usage. Never expose source corpus or gold to provider. No new robot observations or action authority.

## Admission / external custody

Real prepare requires one independently documented operator-approved admission file. It records B1/B2/B3/B4/B6 and GO_EXECUTION (B5 comes after both lanes freeze). It binds exact public bytes, gold commitment (NOT bytes), question array hash, execution head and protocol, approved source binding (from source command), reviewer/reference, externally recorded times and gate references. The runner verifies structure and matching hashes; human reviewer/owner must verify the actual external evidence, authorship, timestamps, custody, second annotation, original-public overlap and budget. It cannot authenticate reviewer identities or timestamps from JSON. Never mint a GO from code or use synthetic gate records for real execution. The B6 report/budget reference must be checked externally. No gold in prepare, baseline, send or freeze.

Admission JSON fields:
    {
      "schema":"cog-r1-execution-admission-v1","decision":"GO_EXECUTION",
      "head":"exact execution commit","protocol_sha256":"final reconfirmed execution digest",
      "methodology_sha256":"d03d38f9f3212e9a7bfe082c351fd5a57dc1d8f1025637e90923fbfd86f52b49",
      "public_sha256":"exact public bytes","gold_sha256":"declared gold bytes commitment",
      "questions_sha256":"canonical public.questions SHA256",
      "source_binding": {"subject":"...","revision":"...","corpus_sha256":"...","receipt_sha256":"...","space":"...","synthetic":false},
      "reviewer":"external reviewer/session","review_reference":"external dated acceptance",
      "execution_frozen_at":"offset-aware ISO timestamp","gold_committed_at":"...","public_delivered_at":"...",
      "gates":{"B1":{"status":"PASS","reference":"..."},"B2":{"status":"PASS","reference":"..."},"B3":{"status":"PASS","reference":"..."},"B4":{"status":"PASS","reference":"..."},"B6":{"status":"PASS","reference":"..."}},
      "b6":{"probe_sha256":"exact probe report bytes SHA","budget_reference":"explicit approved budget","max_calls":6,"max_total_output_tokens":24576,"max_request_bytes":32768},
      "synthetic":false
    }

B2 timestamp precedes final gold commitment and public delivery. Reconfirm digest after B1/B6 before final commitment. Author may prepare privately under #39 GO but must not give drafts to developer/executor. The author-packet command carries candidate execution digest with same clean guide/instructions; release only after final reconfirmation. Gold file lives outside shared repo/project. B5 reveal acknowledgement is separate:
    {"schema":"cog-r1-reveal-ack-v1","decision":"GO_GOLD_REVEAL","freeze_sha256":"exact freeze file SHA",
     "head":"...","protocol_sha256":"...","public_sha256":"...","gold_sha256":"...",
     "reviewer":"...","reference":"external timestamped reviewer acknowledgement",
     "acknowledged_at":"offset-aware ISO timestamp","accepted_uncertain_batches":[],"synthetic":false}

Only score reads gold after verifying the complete freeze and exact approved B5 acknowledgement; reviewer resolves or explicitly records uncertain attempts. Exact gold commitment checked, not modified. Private score report, no publishing gold or row labels to GitHub. All 48 cases preserved even on failure. Do not call score until both lanes closed and reviewer acknowledgement obtained.

## Transport and freeze

Reuse R1 wire builder and old #32 source/receipt/custody patterns. Adapt only fixed HTTPS transport to approved R1 32768-byte request/4096 output limits (old sender capped at 8192). One explicit exact plan approval each, exclusive fsynced attempt marker before HTTPS, no redirect, SDK, retry, arbitrary endpoint or automatic fallback. Raw response committed before parsing. Valid terminal provider failure with usage (e.g. incomplete or refusal/wrong order) counts 8 nulls; can continue to next preapproved batch. Unknown processing/charge or transport failure stops further calls; close remaining with operator reference, interrupted marker stays, no repair/retry. If crash before result persisted, stop explicitly marks uncertain, preserves available raw. Files private 0700, exclusive creation, cooperative process lock, replay raw responses and deterministic receipts before freeze and again before score. Freeze manifest commits all expected files, source, execution head, protocol, public and gold; reject extra run artifacts. This is content-addressed tamper detection and a write-once-by-runner policy, not hardware WORM or defense against a user who rewrites everything before external commitment. External acknowledgement pins freeze bytes; no claim of trusted host, timestamp, provider billing or reviewer identity. Actual resource/cost observed in operator environment; output/request ceilings do not guarantee dollars or input-token cost.

## B6 ready, not executed

Same runner supports one separate development-only probe, no independent input, no Qdrant required:
    python -B scripts/cog_benchmark_runner_r1.py probe-prepare --probe-dir "$PROBE"
    # inspect exact printed wire and plan hash; explicit paid approval only
    with-robot-openai so101-dev python -B scripts/cog_benchmark_runner_r1.py probe-send --probe-dir "$PROBE" --approve-plan-sha256 EXACT_PROBE_PLAN_SHA

Eight known development questions with revised shared instructions/schema, fixed model/effort, 4096 output, no tools/store/retry, 60s local deadline. Retain raw response/usage/report; actual provider schema feasibility on this sample and measured token headroom, not proof every independent batch fits. Reviewer records B6 decision/budget; no automatic PASS. Probe never counts as independent model score. If limits change, reconfirm execution digest before final gold commitment.

## B1 qualification

One CI lifecycle with real pinned E5/ONNX and Qdrant on synthetic legacy projection; actual 48 scoped reads and deterministic receipts, fabricated provider transport only (three complete batches, one confirmed incomplete, one uncertain, one explicitly not sent), replay/freeze with tamper check, wrong B5 blocks gold loader, correct synthetic B5 then score all 96 plus 48 control rows using unchanged R1. Unit checks exact protocol, parser including wrong semantic fields, no retry and admission mismatch. Synthetic results are plumbing, not independent performance. No paid calls, real data intake, external custody attestation, gold access, merge or deployment. B1 technical result after successful CI; B2–B6 remain external/unqualified; B6 operator probe available without another implementation iteration.
