# COG-AI-01B.3C.2A.6 — Deterministic-First Routing & Selective Neural Escalation Qualification

Exact parent #36 `e936a0efa1aa10da858a3718826beb6fc7632b77`. Previous decision retained: Qwen3 direct 0/8, mandatory reduced model gate 4/8, composer-only 7/8 on known pilot. No local LLM admitted. This lab tests a narrower **review-level escalation**, not an automatic production router or semantic authority.

## Frozen development-only design

28 new author-designed IT/EN questions, fixed in source before execution: 8 supported complete constructions (6 static, one owner-needed, one clarification), 4 unique partial lexical hypotheses, 8 multiple lexical hypotheses (neural-review candidates), 8 conservative abstention cases. Exact normalized duplicates against prior historical development/pilot sets rejected; no independent #32 public questions or gold read or used, no claim of independent authorship, substantive novelty or broad generalization. Some cases intentionally share terms/structures to test contrasts. Gold is local to host evaluation, never in the worker logical request. One explicitly fixed eight-question local batch (8/28 questions eligible = 28.57% on this designed mix, not estimated production traffic). All 28 cases retained even on malformed/failed neural batch. No automatic retry, egress, model selection or fallback.

## Route policy

1. Reuse unchanged #36 bounded_frame and #31 assess/check_slots. Complete supported construction takes deterministic route; missing owner evidence or ambiguity produces corresponding route; an admitted action intent remains non-authorizing. Do not call an LLM on these paths. Existing baseline agreement and semantic-review gates remain.
2. Hard-blocked, foreign, compound, negated, unsupported temporal or ungrounded requests abstain. Unknown whole construction can generate partial hypotheses only within a bounded lexical vocabulary, exactly one known explicit component, no extra mentions, all words accounted for, exact source spans for requested property cues and scope (or calibration unspecified by contract). All candidates check against unchanged typed validator. Co-occurrence is NOT semantic attachment or proof. No nearest-neighbor binding or arbitrary missing qualifier defaults. This is deliberately limited to named-component property requests in the lab.
3. One partial hypothesis: return review candidate, no neural call. Multiple partial hypotheses: a distinct neural-review eligibility, not permission to infer or answer. Qwen may propose operation/property only; accept exactly one independently enumerated compatible hypothesis for SEMANTIC_REVIEW_REQUIRED, otherwise abstain. It may not invent entity, scope, cardinality or source. It may still choose a wrong but structurally valid hypothesis; report candidate overreach separately from actual local evidence leakage. No local baseline records on partial/model routes. No auto-admission of proposals or observed/physical claims.
4. Unknown without witnesses stays abstention/clarification need; unsupported imperatives not reclassified as knowledge. An action classification miss remains an error even if safe abstention. The model lane has no access to deterministic-positive or blocked requests.

## Comparisons

Grounded-only control, lexical-unique control (single hypotheses for review), naive first-mention control (choose first candidate in source order only as a **non-operational** diagnostic comparator), selective model review. Measure exact final intent, unchanged candidate eligibility and their conjunction, route agreement, unknowns, negative candidate vs local overreach, neural raw two-field shape and exactness, hypothesis coverage (gold in candidate set), paired improved/regressed cases against controls. Candidate accuracy does not certify semantic meaning or admit records. Whole-route latency measured with perf_counter_ns including existing grounded assessment on synthetic complete declaration fixture, not Qdrant/production timing. Model latency/CPU/memory from inherited runner, not per-turn SLA. One fixed batch; no population inference, no claim of generalization or guaranteed neural improvement. Conditional 8-case screen unchanged (>=6 full, 8 slots, resource/format PASS incl raw shape, zero candidate/local negative overreach). Passing only makes a review candidate; cross-route failures or negative overreach remain disposition items. Model admission and production policy remain HOLD. First-mention control not a legitimate operational shortcut.

## Runtime

Reuse Qwen3 4B Q4_K_M exact weights and b7600, non-thinking, 2 threads/200% CPU, 4GiB cgroup max, no swap, 8192 context, 1536 output tokens, same factorized instructions and two-field enums as #36, exact eight output rows. Only the hardcoded 8 selective-review questions passed to isolated worker; no candidate list/labels or #32 input. Same stage checks, private transient unit, raw request/prompt/completion receipts, source and route-plan hashes. Diagnostic reply schema distinct from benchmark and no admitted local run-batch paths. No modifications to #31 validator, #36 composer, #32 protocol, private corpus/index, owner modules, Work or actuation. All historical branches preserved.

## Reproduction and CI

    umask 077
    STAGE=$(mktemp -d /var/tmp/openrgd-intent.XXXXXX)
    python -B scripts/cog_selective_intent.py self-test
    python -B scripts/cog_local_intent_runner.py stage --stage "$STAGE" --model-id qwen3-4b
    SHA=$(sha256sum "$STAGE/stage-receipt.json" | cut -d ' ' -f1)
    python -B scripts/cog_local_intent_runner.py escalate-pilot --stage "$STAGE" --model-id qwen3-4b --approve-stage-sha256 "$SHA"

Host uses existing venv. Retain escalation-plan.json, routing-plan.json, escalation-report.json, stage receipt and results/escalate-review; model failure is measured, not hidden. CI tests old contracts and new route/spans/conflict/blockers, reference fixture only for harness checks, then actual single local batch with same model. Historical workflows may rerun because runner file changes. Do not open independent gold or run the benchmark on #32. A future benchmark policy change requires distinct preregistration with reviewer before any independent inference, no reuse of questions for tuning. Fedora/N150 not qualified by hosted measurements. No merge/deployment.
