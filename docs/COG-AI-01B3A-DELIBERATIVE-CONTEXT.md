# COG-AI-01B.3A — Local Retrieval Acceptance & Deliberative Context Qualification

21 December 2026. Additive experimental operator lab, parent #28 49d45dd54fe1f666a30909b652da8ed94fc00ca2. No modification of B.3 router, B.2 projection, local persistent index, RGD profile, Core or Memory. No new packages, cloud vector store, or robot IO. Reuses local receipt, source byte checks, pinned E5/ONNX and Qdrant. This is separate from the 750 ms Work inference gate. No production authorization.

## Prospective challenge

27 questions frozen with this commit before hosted execution: 14 positive, 13 conservative negative/ambiguity cases. Expected record sets refer to known declarations only; path also checks reverse order. Authored by the same developer, not blind independent generalization evidence. Preserve errors, including extra evidence for unsupported exact-ID properties and missing evidence for paraphrases; do not retune against this set. A completed evaluation may report HOLD_GENERALIZATION with successful process exit: CI checks execution and preservation of evidence, not relevance acceptance. The old 20-case suite remains intact. No arbitrary question is admitted to external inference by the new module. Future broader router changes need fresh independent tests.

## Narrow deliberative body pilot

Fixed question "Come sei fatto?" (not a general provider gateway). Build the complete 17-record body context via actual B.3 and existing filtered Qdrant query. Revalidate exact source/receipt before and after read, context hash, every selected source record and complete set. Minimal export: two summaries and seven joint edges (nine evidence records; the summary carries all eight link names). Local references map E01–E09 to exact original IDs/paths/hashes. Export no local identifiers, hardware ID, hashes, paths, raw prose, observations, memory, credentials, other robot data or control parameters. Static declarations and limitations remain explicit. No physical attestation or capability authorization. A lexicon is not evidence of physical affordance.

Plan binds exact question, context SHA256, source revision, corpus hash, receipt hash, provider/endpoint/model/effort, actual canonical wire request bytes/digest, budget and policy. Local plan SHA256 computed over saved bytes. Plan is a review candidate, not an accepted Work ticket or autonomous egress grant. Only explicit operator approval of the exact plan hash and invocation of send admits one lab request; recompute the plan from actual local sources immediately before dispatch. Current profile changes, foreign scope, changed receipt, tamper or synthetic plan stop. No copying context to a provider automatically.

The optional OpenAI adapter uses fixed HTTPS Responses endpoint and gpt-6.3-astra, medium reasoning, no tools, store=false, background=false, 768 max output tokens, 8192-byte wire bound, 60s local wall cap. Byte cap is not tokenizer-based input cap or a guaranteed cost ceiling. Store=false does not guarantee zero retention; provider data policy still applies. Operator uses the previously provisioned SO-101 service key from OS keyring; provider project identity not independently attested by script. No SDK, redirects, retries, automatic model switch or arbitrary endpoint. Local exclusive attempt marker (per plan hash in receipt directory) persists even on failure; no guarantee of distributed exactly-once or cancellation after egress. Only a bounded structured text result with refs from the approved E01–E09 set is retained; no raw reasoning or error bodies, no action paths. Structural/reference validity is not semantic correctness. Manual review required. The reply never enters Work, Memory or any actuating runtime.

References: https://developers.openai.com/api/docs/models/gpt-6.3-astra ; https://developers.openai.com/api/docs/guides/structured-outputs ; https://developers.openai.com/api/docs/guides/your-data .

## Execution

Synthetic CI: original B.3 tests, B.3A normal/-O, real E5/Qdrant synthetic challenge and plan preparation. Never use an API key in CI. Model response parser tested with fabricated replies and negative cases, not actual external API. On Fedora reuse existing environment and approved corpus/receipt. One operator at a time; no concurrent B.2/B.3 volume access. B.3 cooperative receipt lock; Docker opens/removes a temporary container on the existing named volume. No application point mutations in real modes. Source and receipt checked after the query or inference; post-egress source change withholds candidate, cannot recall sent bytes.

Common args: --profile, --corpus, --approve-sha256, --receipt, --model-dir (same values as B.3). Run:
    python -B scripts/cog_deliberative_context.py evaluate [common args]
    python -B scripts/cog_deliberative_context.py prepare [common args] --plan /private/body-plan.json

Review exact printed request and stored plan. If explicitly approved:
    with-robot-openai so101-dev python -B scripts/cog_deliberative_context.py send [common args] --plan /private/body-plan.json --approve-plan-sha256 REVIEWED_PLAN_SHA256

No use of the key for evaluate or prepare. Never post raw private plan/credentials to GitHub. Retain all challenge rows and exact local result. Hosted/Fedora qualification and actual paid call are separate. If generalization is HOLD, do not release the unrestricted router; the fixed complete-body pilot is intentionally independent. Next: review failures, a fresh evaluation set, and provider-neutral contract/owner admission before any live RI/PROP or Memory integration.
