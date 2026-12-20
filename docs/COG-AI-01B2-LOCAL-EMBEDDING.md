# COG-AI-01B.2 — Local embedding and static RGD knowledge index

Candidate operator lab, based on the independent #26 (9ae88c7a263b07d535c12c12ebe4ddc78ffd03ba). No changes to Cognition Work, Core, Memory, robot or shared DB. This is not a new knowledge authority or a runtime ABI. No OpenAI calls, telemetry ingestion, cloud index, or device access.

## Source and knowledge boundary
The installed Fedora legacy profile RGD-SO101-v02 has manifest project_id RGD-so101_new_calib, robot_name so101_new_calib. Actual local file contents have not yet been reviewed. Inventory all seven domains and their exact .jsonc and MANIFESTO.md byte hashes plus outer manifest; this fingerprint is deliberately NOT the canonical Core source root. The canonical resolver at COG #25 is unchanged. This standalone legacy projection uses pinned json5 for selected data, not a normative RGD parser or validation. A mismatch or unrecognized joint map stops; no repair or automatic profile migration. Use actual Core owner verification before admitting the result to Cognition's verified context. All records remain declared-only, even if a template contains wrong robot data; require operator review of actual body association. Selected identifier fields only: body, joint map and connectivity, link names, sensor mounts, actuator mappings, proprioception model ID. No raw module prompts, persona, skills execution, controller gains, calibration/limit values, private memories, RI/PROP observations, or physical assertions. The seven-domain inventory does not imply full semantic projection. The corpus is local-only; review the actual generated facts and its hash explicitly before indexing. Keep approved revision and source receipt together. Exact current data and safety limits must be fetched from their owners, never nearest neighbors.

## Embedding candidate
Official multilingual-e5-small ONNX FP32, 384 dims, CPU only, revision 8d923955b027282ba975c0a4c825486c9ca4c490, exact two published SHA-256 values in fetch and runtime; download verification is mandatory, no fallback, no remote code, no model service. E5 query/passage prefixes, attention-masked mean and L2 normalization, reject over 512 tokens instead of silently truncating. Model about 470 MB, tokenizer 17 MB. No quantization/AVX512 assumption. Top-level dependency pins and image digest are lab candidates, not a complete audited supply-chain lock. Separate venv, not LeRobot. CI uses synthetic records and bilingual rank smoke; not a benchmark of actual SO-101. Model bytes are not bundled in Git.

## Storage
Uses #26 bounded local HTTP helpers, Docker local socket only, pinned previously observed repo digest, fresh named volume labeled with reviewed corpus hash; separate ephemeral writer/reader API keys, loopback-only random REST port, container CPU/RAM limits, no robot mounts. Data stays in volume after container removal; verifies count, filtered query, unknown subject/revision/space/visibility, post-result payload and scope against source projection, then reopens via a new container. Query rechecks approved corpus and live source inventory before and after retrieval, no implicit old-version fallback, no delete/recreate of existing volumes. Only smoke deletes its own synthetic volume. A failed build may leave an unadmitted named volume; no automatic recovery or deletion. Receipt is operator custody metadata, not authenticated identity or access proof. Docker daemon/local privileged users remain trusted, container egress not independently fenced. Not production isolation, memory admission or durable service provisioning.

## Operator commands (Python 3.11–3.14 compatible wheels required)
Use isolated private working directory and exact Git checkout. Install candidate requirements via pip in new venv; model download only explicit via script. Docker image already qualified in B.1; pull the exact digest if needed. No sudo or changes to existing environments.

    umask 077
    python3 -m venv .venv
    .venv/bin/python -m pip install --only-binary=:all: -r requirements/cog-ai-01b2.txt
    bash scripts/fetch_cog_e5_assets.sh model
    .venv/bin/python scripts/cog_local_knowledge.py self-test
    .venv/bin/python scripts/cog_local_knowledge.py smoke --model-dir model
    .venv/bin/python scripts/cog_local_knowledge.py prepare --profile "$HOME/workspace/robotics/embodiments/RGD-SO101-v02" --corpus corpus.json

Review corpus.json locally: exact body association, fact values, omissions and source paths. Do not copy raw profile, telemetry or keys into chat. Only after explicit review, preserve original SHA-256 and execute:

    .venv/bin/python scripts/cog_local_knowledge.py build --profile "$HOME/workspace/robotics/embodiments/RGD-SO101-v02" --corpus corpus.json --approve-sha256 REVIEWED_SHA --model-dir model --receipt index-receipt.json

Repeat with query instead of build and optional --question. Receipt and corpus stay local; no API key. Build preserves a dedicated volume; query starts/removes its own temporary server. No automatic index update on profile changes; build and explicitly review a new revision. For production require approved backend abstraction, resource envelope, exact canonical Core verification, controlled retrieval access, deletion policy and Memory owner integration. Before real model inference review ranking/negative cases; B.3 will compose bounded owner-qualified evidence, never turn raw retrieved text into instructions.
