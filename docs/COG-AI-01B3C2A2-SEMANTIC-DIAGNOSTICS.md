# COG-AI-01B.3C.2A.2 — Prompt, Grammar & Semantic Composition Diagnostics

Frozen parent #34 `9aba90dd87aa53d4d445c7d644a4715901510824`. Disposition B.3C.2A.1: no candidate admitted. Both 3B and 4B gave 8/8 shape-valid and 0/8 cross-slot-valid/full-correct; each emitted eight empty entity arrays (only three expected). Operation 8/8 and property 7/8 in both. These are symptoms, not a demonstrated defect in grammar conversion or proof of a model capability ceiling.

## Fixed controls and pre-registered contrasts

Use Qwen3 4B original GGUF Q4_K_M, SHA256 7485fe6f11af29433bc51cab58009521f205840f5b4ae3a32fa7f92e8534fdf5; llama.cpp b7600 exact inherited archive; native non-thinking template. No different model/revision, sampling, instructions, answer labels, deterministic B.3C validator, B.3B router, corpus, or resource controls. Same 2 CPU threads, 200% quota, 4 GiB cgroup max, no swap, 8192 context, 1536 max output **per request**, 180s generation and 360s unit. Reuse the same verified stage and runtime inventory. Run each attempt in a new private transient service with no warmup or previous request cache, fixed seed 42 and temp=0. Distinct unit/cgroup, verified input/runner/weights/runtime and raw output. No API, device I/O, robot profile, Qdrant writes, owner connections or action authority.

Only exact #31 frozen PILOT / INSTRUCTIONS / output_schema, original logical digest 184a2904ea45551b2c8a753433ed2ed92539b2c39c2005985adcc51783169f4a, question-set digest f7536f3650322b31a8f71b584a0679bb851f934faa93a3837295c09016f5c7c3. No public independent questions, no gold, no new examples/answer hints. Diagnostic attempts are explicit fixed names and reject a different full logical digest. Separate diagnostic reply schema cannot be imported as #32 model reply. The original 8-case normal runner and independent protocol are unchanged. Stage identity changes because the runner source changes; old stage receipt is not accepted. Existing model selection HOLD remains.

| Arm | Questions per request | Schema in system message | Decoding constraint | Attempts |
|---|---:|---|---|---:|
| baseline | 8 | no | original JSON schema | 1 |
| single | 1 | no | same schema, case ID enum reduced to requested case | 8 |
| schema_visible | 8 | yes: verbatim canonical output schema appended | original JSON schema | 1 |
| free | 8 | no | no json_schema argument | 1 |
| schema_visible_free | 8 | yes: same schema text as schema_visible | no json_schema argument | 1 |

Fixed order: baseline, eight singletons in original case order, schema_visible, free, schema_visible_free. All planned attempts counted; no repeats, no silent repair, no retries, no selective drops. Single changes request grouping and case-ID enum, not the seven-field intent schema; budget per request constant so total possible generation budget differs. For the schema arms the only prompt content added is a fixed lead-in and canonical JSON schema (no gold). Free arms retain the same messages as their constrained counterpart; compare schema effect in constrained/free, grammar effect with/without visible schema, batch vs singleton with otherwise identical settings. The 2x2 batch cross-check permits observation of interaction. It does not identify a causal mechanism inside the model. Rendered prompts and exact completion requests retained. Grammar may allow empty arrays; compare observed behavior rather than assume converter error. Fixed order, one sample per condition, different token budgets across grouping, page cache/host noise and no independent benchmark prevent statistical or generalization claims.

## Evidence and scoring

Actual preserved completion is parsed exactly, not repaired or stripped from prose; incomplete/truncated/malformed/missing rows = failed request, all affected cases count in denominator. Record raw response if available, exact rendered prompt/request hashes, input/worker/reply/stage commitments, error/gate, prompt and generated tokens, load/prefill/decode/wall time, cgroup peak/CPU delta and cleanup. Uncertain infrastructure/cleanup stops further attempts; unrun attempts remain in report. Per-arm denominator 8; merge the singleton outputs for scoring only, never ask model to revise. Use unchanged #34 score_pilot -> #31 compare/check_slots/assess on a complete synthetic static projection with fixed dense ranking. No actual retrieval experiment; fixed rank cannot change expected sets here. Field-level equality vs gold, missing entity assignments, shape/slot, exact/full, evidence correctness, negative candidate/local overreach and semantic gate counts. Report sum of measured latency/token/CPU/load across attempts, max of cgroup peaks, number of timings; failed/unrun timings not imputed. Compare paired changes in each case on full correctness and slot-valid count, explicitly mark incomplete pairs. Preserve model-level mistakes separately from deterministic rejection.

Existing screening unchanged: >=6/8 full correct, 8/8 valid slots, resource/format PASS, zero negative candidate/local overreach. A screen pass only marks CANDIDATE_FOR_REVIEW; no selected model, no model admissions or gold release. A singleton success does not make #32 batch protocol equivalent: preregister/freeze a distinct execution policy with independent author before any such benchmark, never use 48 questions in selection. Any candidate confirmation needs further development-only checks and Fedora resources. This is diagnostic work, not new production model selection.

## Reproduction

```bash
umask 077
STAGE=$(mktemp -d /var/tmp/openrgd-intent.XXXXXX)
python -B scripts/cog_local_intent_runner.py self-test
python -B scripts/cog_local_intent_runner.py stage --stage "$STAGE" --model-id qwen3-4b
SHA=$(sha256sum "$STAGE/stage-receipt.json" | cut -d ' ' -f1)
python -B scripts/cog_local_intent_runner.py diagnose --stage "$STAGE" --model-id qwen3-4b --approve-stage-sha256 "$SHA"
```

Staging downloads public pinned artifacts only; optionally use a previously verified assets cache. Each attempt rechecks stage, records exclusive attempt marker, executes in transient nonroot systemd unit via existing launcher and verifies response/commitments. No extra permanent services or packages. Report `diagnostic-plan.json`, `diagnostic-report.json`, `inputs/diag-*.json`, `results/diag-*/`. Preserve all logs and raw files; these are only known development prompts. No independent question file accepted by diagnose. CI executes the actual 4B model, fixed arms on the same hosted runner. Existing runner workflows may rerun because runner file changes. Hosted resource results are not Fedora or N150 qualification.
