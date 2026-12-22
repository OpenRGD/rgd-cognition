# COG-AI-01B.3C.2A.4 — Factorized Semantic Interpretation & Deterministic Composition

Frozen parent #35 `527ed68618a00648f6966a236359dd1c9841e994`. Decision B.3C.2A.3 retained: no local candidate admitted. Diagnostic raw evidence showed unconstrained proposal array cardinality and inconsistent entity/scope fields. No claim that llama.cpp violated the original schema. This increment compares exact cardinality control and a factorized two-field classifier, with a deterministic-only control to avoid attributing grammar improvements to the model.

## Pre-registered pilot

Only the original #31 eight development cases, logical SHA256 184a2904ea45551b2c8a753433ed2ed92539b2c39c2005985adcc51783169f4a, question set f7536f3650322b31a8f71b584a0679bb851f934faa93a3837295c09016f5c7c3. Same Qwen3 4B Q4_K_M and llama.cpp b7600, native non-thinking template, 2 CPU threads, 200% CPU, 4 GiB cgroup max, no swap, 8192 context, 1536 output tokens, temperature 0, seed 42, no warmup/cache, 180s generation and 360s unit. Two actual eight-question batches on the same runner, each fresh transient service, fixed order, one sample each. No independent questions, no gold, no new facts or model-specific answer examples.

1. Direct exact-count: original logical instructions and seven fields unchanged, add only minItems=maxItems=8 to proposals JSON schema. The post-validator still checks exact ordered case IDs; cardinality alone cannot enforce correct case coverage.
2. Factorized: same exact count and same operation/property enums, compact instructions for a two-field raw proposal. No model-supplied entities, scope, cardinality, evidence, owner or availability. This changes both task/schema and prompt; cannot attribute any improvement exclusively to one factor.
3. Composer-only: same deterministic grounded frames without model gate. No model inference, no resource qualification for this control. This matters because a full-construction witness often determines the two semantic fields itself. No claim that an LLM adds value unless measured.

Each raw completion must parse strictly and match all eight case IDs; failure retains all eight in denominator. No repair, hidden retry, fallback or scoring malformed partial batches. Separate composition reply schema cannot enter #32 replay. Raw prompts, requests, completion, resource and cleanup receipts preserved. Stage/runner identity and composer code digest bound to plan. No external API or physical device/owner access. Earlier #33–35 experiments unchanged; inherited workflows may rerun when runner changes.

## Grounding and composition

The new host-only composer is a **bounded syntax/grounding candidate**, not arbitrary semantic entailment. Independent of model output and gold, use existing B.3B whole-construction grammar plus a few explicit IT/EN full-construction families (declared description, current visual query, present effort, explicit-region naming hint). Parse complete constructions; reject unknown qualifiers, unsupported punctuation, foreign IDs, compound/negated or unrecognized language instead of discarding words. Exact canonical joint/link IDs and controlled region aliases must be grounded in original question spans (Unicode offsets) and declared inventory. A REGION is a naming hint, not an actual actuator or physical affordance. A hand is not automatically mapped to wrist; unresolved anatomy abstains. Unique mentions and explicit order required for selected entities; unaccounted mentions reject. The inherited ACTION/UNSUPPORTED/BODY/empty-entities contract retains lexical mentions as diagnostics only. Current scope is a requested temporal scope, not an observation. Frame witnesses document exact whole construction, entity spans, rule and typed contract. No nearest-neighbor filling or assumed default property.

When reduced output is malformed, no final proposal. When the model operation/property conflicts with the independently grounded frame or no frame can be supported, emit canonical UNKNOWN with explicit abstention and raw output preserved; this is not repair or a positive reinterpretation. Otherwise compose seven fields from independently supported frame, retain model fields exactly, apply unchanged B.3C check_slots and compare/assess. No new semantic authority; previously unknown language remains SEMANTIC_REVIEW_REQUIRED at the existing semantic gate. Canonical UNKNOWN may be structurally valid but does not score a correct answer if another intent is expected. Full-correct and raw shape counts, abstentions, negative candidate/local overreach reported separately; no admission.

Unchanged final ABI, frozen labels, B.3B and B.3C code. Score against complete synthetic static projection with fixed dense ranking, not a measured Qdrant experiment. Direct and factorized screens use existing threshold >=6/8 full, 8/8 final slots, resource/format PASS, zero negative candidate/local overreach; factorized additionally requires all eight raw two-field shapes valid. A candidate screen is not model admission or proof of generalization. Composer-only scores are a control, never a resource-qualified model. All local run-batch invocations on this candidate are explicitly held pending a new admission decision (historical branches preserved).

## Evidence and operator procedure

Retain `composition-plan.json`, `composition-report.json`, stage receipt and `results/compose-*/` with exact raw artifacts; log both full and reduced field counts, model/frame conflicts, witness spans, paired deltas vs direct and composer-only, resource and format status. Unit tests cover exact entity spans, invalid/foreign/compound/negation, temporal/cardinality, ordered paths, action non-authority, malformed and conflicting reduced proposals, abstention and isolated reply format. Newly authored development grammar tests are not independent model results. CI actual inference is separate from tests. No tuning after measured results; confirmation on new development-only inputs and actual host resource qualification before consideration for independent run. Do not open gold. No merge or production rollout.

    umask 077
    STAGE=$(mktemp -d /var/tmp/openrgd-intent.XXXXXX)
    python -B scripts/cog_semantic_composer.py self-test
    python -B scripts/cog_local_intent_runner.py self-test
    python -B scripts/cog_local_intent_runner.py stage --stage "$STAGE" --model-id qwen3-4b
    SHA=$(sha256sum "$STAGE/stage-receipt.json" | cut -d ' ' -f1)
    python -B scripts/cog_local_intent_runner.py compose-pilot --stage "$STAGE" --model-id qwen3-4b --approve-stage-sha256 "$SHA"

Existing pinned cache can be explicitly used; no robot profile or index needed. No independent benchmark import, no provider calls, no Work or owner connection. Preserve failed attempts. Hosted measurements are not Fedora/N150 measurements.
