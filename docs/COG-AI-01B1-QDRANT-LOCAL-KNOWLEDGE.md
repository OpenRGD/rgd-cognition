# COG-AI-01B.1 — Qdrant local knowledge and Memory reconciliation

20 December 2026 — additive, experimental, non-actuating, synthetic qualification only.

## Decisions and exact references

- [Cognition #25](https://github.com/OpenRGD/rgd-cognition/tree/2ecefcfae8f4c0b9e477d602ae434e1a9a90e94e): retain RGDContextResolver, ContextSlice, DisconnectedMemory and existing Work/worker fences. Source integrity is not issuer, identity, registry, calibration or physical verification. The pending N150 evidence archive remains independent.
- [Memory #31](https://github.com/OpenRGD/rgd-memory/tree/3f3e59e83fc3e4e8b9d12ee1471ab961d30c8694): OWNERSHIP assigns L0 to source/runtime, L1 to RI/Vault, L2 to Physics/History, L3/L4 to Memory. Memory owns derived retrieval, dependency and invalidation; candidate research is not an admitted RecallBundle or a real History reader. Keep its exact/temporal/graph and SQLite/FTS5 research baseline; compare Qdrant, do not replace history semantics.
- [Core historical contract](https://github.com/OpenRGD/openrgd/blob/9c313230fd16ab660f5d191d2379494cd1f706fc/contracts/agent/v0.1.0/contracts/03_CHRONON_MEMORY_CONTRACT.md): embeddings, indexes and caches are rebuildable. [Core #67](https://github.com/OpenRGD/openrgd/tree/04aeae888c065f32ff6701a1b35d4f72642a0329) consolidates candidate B/C/D ABI offline; no dependency repin or normative adoption here. Recall remains an owner negotiation.
- Qdrant Server is the reference vector backend candidate; Edge and alternative implementations remain optional. No provider owns the primary corpus. No OpenAI vector store, fleet service, new central DB, duplicate memory, model installer or runtime discovery.
- First target is Fedora SO-101 lab, then N150 resource qualification separately. Knowledge retrieval is not part of the 750 ms Work gate or a safety/control loop. No autonomous network calls from the isolated worker.

## Data ownership and future consumer boundary

| Surface | Authoritative owner | Qdrant role |
| --- | --- | --- |
| RGD declarations, exact revision | Core and reviewed robot profile | Rebuildable selected static document index |
| Installed capabilities | Registry / Manager, with actual lifecycle axes | Optional refs, never installation/availability proof |
| Calibration and morphology | CAL / EVOL | Selected revision-scoped declarations, exact structured data remain owner-owned |
| Current observations | RI / PROP | None in this phase; not a current-state authority |
| Experiences, lessons, recall | History / Memory, current access policy | Optional derived L3/L4 index under Memory ownership; no competing writer |
| Context selection / inference | COG / existing Work | Consumer of bounded owner-qualified retrieval; provider sees selected approved content only |

Cognition's retrieval seam should accept a trusted caller's exact subject/profile root, corpus revision, policy and compatible embedding space, plus bounded query/deadline. Return owner-referenced candidate records with content commitment, provenance, scope and limitations; no authority or positive identity. Validate again against owner-held manifest and current policy before supplying evidence. Qdrant payload filtering is useful but not authorization, authentication or truth. For future real robot data use isolated storage/credentials (separate instances or reviewed collection-scoped permissions), protected local transport, no private paths/raw keys, separate ingestion and query identities. A shared server or a read-only key alone does not isolate tenants. For future Memory access keep DisconnectedMemory until an accepted owner interface supplies lawful evidence and current revocation/time/identity. Do not equate retrieval score with confidence, truth or physical state.

Knowledge projection will reuse Core verification and a reviewed per-revision field allowlist, not put arbitrary JSONC prose or persona/policy instructions into prompts. No hashing replacement, no auto profile upgrade. Profile RGD-SO101-v02 is a legacy local candidate; confirm exact bytes/toolchain and revision before ingesting. Static exact joint/policy values come from structured sources, not nearest neighbors. On change, build a new validated revision, atomically select only a complete owner-reviewed revision, invalidate old access and withhold stale results. A remote mirror is optional, document-based and separately authorized; do not copy vectors across incompatible embedding spaces. BYOK keys stay outside corpora and the index. No synchronization of observations or experiences by default.

## Implemented qualification

scripts/qdrant_local_knowledge_lab.py is a standalone, standard-library operator lab. Explicit --engine runs the official Qdrant 1.20.4 candidate using a local container engine; records actual pulled image ID/digest and checks version, uses fresh temporary container, loopback-only random REST port, two random ephemeral API keys, bounded resources, no profile/robot mounts, no model/API calls, no device access, no persistent service. It runs synthetic exact cosine queries with same-scope/current-revision, foreign subject, old revision, different space and withheld decoys; validates expected returned payload against in-memory fixtures; checks empty results, duplicate upsert count, auth denial and write denial on read-only credential; restarts the same container and repeats read-only retrieval/count. Deletes only its own container and anonymous volumes at exit; downloaded image remains. No deletions of existing collections or containers. The lab tests filtering, not authorization per subject, semantic quality or a production storage/recovery protocol. Vectors are hand-built synthetic fixtures, not a local embedding model. HTTP on loopback with ephemeral synthetic keys only; production TLS/ACL/egress/retention not qualified.

Run offline checks:
    python3 scripts/qdrant_local_knowledge_lab.py --self-test

Explicit container qualification (requires Docker local socket or rootless Podman already available; no sudo):
    python3 scripts/qdrant_local_knowledge_lab.py --engine podman
or:
    python3 scripts/qdrant_local_knowledge_lab.py --engine docker

Image download is the only intended external network operation by the harness. Telemetry disabled; container network egress is not independently fenced in this candidate. Record receipt and review version, digest, scope cases, post-restart persistence and cleanup. No retry/fallback on failed qualification; bounded startup readiness only. A successful smoke does not select an embedding model, admit an actual corpus, change any deployed service, or approve Qdrant for N150. CI and Fedora execution are separate gates.

## Remaining gates

1. Hosted synthetic qualification and Fedora same-scope qualification (version/digest/receipt), review failed attempts instead of claiming acceptance.
2. COG-AI-01B.2: inspect actual local legacy RGD source using existing Core toolchain; reviewed export, exact corpus manifest, model artifact and tokenizer, multilingual embedding retrieval evaluation, compare exact/lexical/hybrid and measure latency/RSS. No raw sensor or personal data indexing. Persist only reviewed static corpus in dedicated local instance after qualification.
3. COG-AI-01B.3: provider-neutral context assembly outside Work until admitted, exact reference/owner checks; separate replay and missing/foreign/stale controls. Use the existing SO-101 development BYOK credential only for separately approved inference.
4. Memory owner review: reuse MEM-PROJECTION-01/MEM-RETRIEVAL-01/MEM-COG-01; no new shared ABI or RecallBundle before actual owner agreement. Integrate Memory's authorized derived indexes separately.
5. Registry/Manager packaging, least privilege and resource accounting; N150 acceptance and optional provider mirror/fleet sync only after explicit review.

References: https://qdrant.tech/documentation/operations/security/ ; https://qdrant.tech/documentation/quickstart/ ; https://api.qdrant.tech/v-1-20-x/api-reference/search/query-points ; https://github.com/qdrant/qdrant/releases/tag/v1.20.4 .
