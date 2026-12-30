# COG-AI-01B.3C.2 — Local LLM Runner & Resource Qualification

Additive to #32 exact `f65b22b3605687337be9751996280d22217df4bf`. No changes to the previous 77 questions, eight-question Astra pilot, independent question/gold protocol, ontology, resolver, robot profile, E5 index, Work or owner interfaces. Real local runner replaces the *unattested external replay producer* for the local lane; #32 import and scoring remain unchanged.

## Candidate choice and exact artifacts

Reuse the public runtime/model pins from historical M3.1B (#24/#25), not a new inference stack:
- llama.cpp b7600, commit be47fb9285779e900915bd8246eb9664110d4ba5; exact published Ubuntu x64 archive, 21,536,723 bytes, SHA256 8704a2a6e593592c5187f8616dadcc8d3a61ce5d4aad8583c7d0534e355a8e67.
- Qwen2.5 1.5B Instruct GGUF Q4_K_M, revision dd26da440ef0330c47919d1ecae0966d24022222; 1,117,320,736 bytes, SHA256 6a1a2eb6d15622bf3c96857206351ba97e1af16c30d7a74ee38970e434e9407e, Apache-2.0.
- Official sources: https://github.com/ggml-org/llama.cpp/releases/tag/b7600 ; https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF/tree/dd26da440ef0330c47919d1ecae0966d24022222 ; pinned server contract https://github.com/ggml-org/llama.cpp/blob/be47fb9285779e900915bd8246eb9664110d4ba5/tools/server/README.md .

Prior N150 test of smaller models did not meet the 750ms Work gate. This is a separate **deliberative classification** path. Select 1.5B initially for comparison with the historical CPU baseline, not a claim that it is the best model or meets quality/latency targets. Fedora/Ubuntu x86-64 compatibility of this prebuilt artifact is measured, not inferred from its name. Native local source build from the same commit is a separate fallback qualification if binary compatibility fails; do not silently substitute. No Ollama, model registry, GPU service, dependency installation or daemon.

Staging: private unprivileged /var/tmp/openrgd-intent.XXXXXX; exact size/hash checks before extraction; Python tar data filter, bounded inventory, all executable/library file commitments and internal symlink targets; exact runner source commitment. Reuse explicitly supplied cache directory only if artifact bytes match; downloads allowed only during staging, HTTPS only, bounded bytes/time. No scripts from downloaded weights. Receipt includes exact archive and model pins, extracted runtime inventory, runner and configuration identity. Hash check on every use. This is local artifact custody, not reproducible source-build or independent software supply-chain attestation.

## Inference and isolation

Linux x86_64, Python >=3.12 (system Python for worker), cgroup v2, sudo/systemd available, >=5 GiB MemAvailable and >=2 GiB free disk preflight. Existing venv is used for host-side benchmark helpers only. A transient systemd service runs as the invoking non-root user (sudo only creates the transient unit); private network, private devices, home inaccessible, filesystem read-only except stage results, no new privileges, no effective capabilities, constrained address families. Fresh random unit, no persistent service installed. Worker verifies distinct loopback-only network namespace, no default IPv4 route, missing representative robot/GPU device paths, capability/no-new-privilege status and exact effective cgroup v2 limits. These controls are not a formal hostile-code sandbox or hardware certification. No OpenAI key, robot source, Qdrant, gold or external endpoint supplied to service. Clean environment, local HTTP only inside private namespace; no host port.

CPU: 2 threads, quota 200%, one slot, GPU layers 0/device none. MemoryHigh 3 GiB, MemoryMax 4 GiB, swap max 0, TasksMax 32. Context 8192, 1536 output-token cap (same as Astra), no warmup, prompt cache disabled, no context shift, seed 42, temperature 0. Local server startup 60s cap; one completion 180s local wall cap; service lifetime 360s. Model loading, prompt template/tokenization, prefill, decode, generation wall, cgroup peak memory/CPU/events and cleanup reported separately. cgroup memory peak includes entire service and artifact verification/page cache, not just model RSS; CPU is service delta, not inference-only. Host stage/download/hash time and systemd launch overhead are outside per-generation latency. No guaranteed per-turn latency or low-power result. Different backend sampling/tokenizers and cold-start conditions mean token and latency comparisons require context. No automatic retry after attempt marker.

Use the same eight-case logical instructions/questions/schema as #31 for qualification, then the exact #32 logical plan for each independent batch. Apply the pinned model chat template with /apply-template; tokenize with bounded input and encode literal angle brackets in question JSON as escapes to avoid control-token injection. /completion receives the same JSON schema as constrained decoding, no extra answer hints. Wrong but bounded proposal fields are retained; wrong case order, malformed or truncated batch = FAILED, all eight counted by #32, raw completion preserved if received. No repair, hidden retry, model substitution or gold exposure. Host qualification checks structural validity and targeted pilot exact intents separately, requires resource/format PASS before independent batch; perfect quality is not a condition or claim. Model label binds runtime inventory, model hash, runner and configuration so #32 one-model lane rejects mixed configurations. Independent batch files include exact logical digest and a runtime report referencing raw response and worker report hashes. Host verifies parsed proposal/raw correspondence. #32 still marks imported execution_verified=false; artifact/runner receipts are supporting evidence, not cryptographic remote attestation. External reviewer should inspect actual run receipts.

## Operator commands (Fedora or eligible lab host)

Exact checkout of this PR, reuse prior venv or system Python for host; no reinstall. Stage directory retained; if already staged, reuse exact receipt rather than repeat download. If incomplete staging, preserve it and use new stage with --cache-dir pointing to verified old assets. No delete/retry on interrupted run.

    STAGE=$(mktemp -d /var/tmp/openrgd-intent.XXXXXX)
    python3 -B scripts/cog_local_intent_runner.py self-test
    python3 -B scripts/cog_local_intent_runner.py stage --stage "$STAGE"
    # inspect verified stage receipt; use exact printed stage SHA
    python3 -B scripts/cog_local_intent_runner.py qualify --stage "$STAGE" --approve-stage-sha256 STAGE_SHA

Qualify invokes sudo systemd-run; review unit properties first. Result qualification.json plus results/pilot-v1/{attempt.json,worker-report.json,reply.json,completion-raw.json if received,server.log}. PASS_RESOURCE_AND_FORMAT does not guarantee independent semantic quality. HOLD if model malformed/timed out, incomplete resource measurement, OOM, version/sandbox mismatch or missing result. Worker status/output retained; infrastructure failure exits nonzero. No fallback or automatic retry.

After independent public question set and plans are prepared under #32 (no gold), record chosen model/config before inference and inspect qualification:
    python3 -B scripts/cog_local_intent_runner.py run-batch --stage "$STAGE" --approve-stage-sha256 STAGE_SHA --approve-qualification-sha256 QUALIFICATION_SHA --run-dir "$RUN" --batch 1 --approve-plan-sha256 EXACT_PLAN_01_SHA
    python3 -B scripts/cog_independent_benchmark.py import-local --run-dir "$RUN" --batch 1 --approve-plan-sha256 EXACT_PLAN_01_SHA --reply EXACT_PRINTED_REPLY_PATH

One batch at a time; each has a new private transient process and exclusive attempt directory tied to public file digest and batch number. Preserve failures and raw artifacts; no automatic API calls or local-to-cloud fallback. All three lanes must be frozen before gold release. This module never reads gold, never runs Qdrant or connects to owner modules. Local inference cannot admit model proposals, observations or actions.

## CI and release gates

Normal/-O unit tests, inherited #32 tests, actual pinned runtime and model under transient resource-limited systemd service on hosted Ubuntu24.04. Known pilot only, no independent questions or model labels derived from gold. Preserve actual quality/format/latency failures rather than tune. Report exact runtime/model/version, resource/format and exact pilot scores; CI green for successful measured negative result is not model eligibility. Fedora and N150 are distinct host qualifications. No merging or production deployment without cumulative owner/reviewer disposition.
