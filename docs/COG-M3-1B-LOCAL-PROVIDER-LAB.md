# COG-M3.1B — Local Model Selection & Provider Lab

1 December 2026 · disposable synthetic research lab, no deployment.
Base COG #22 fc29bee5375ee88ae4221db152d3d7aaeee5ace1, 18/18 workflow families green.
M3.1A request/response semantics, Core-B, Work, existing runtime and installed
01D baseline unchanged. No model invocation through the production package.

## Selected fixed comparison

Qwen2.5-0.5B-Instruct and Qwen2.5-1.5B-Instruct, first-party GGUF Q4_K_M,
Apache-2.0, approximately 491 MB and 1.12 GB respectively. Same family and
quantization, not a claim of latest/best model. Qwen3 and other architectures
are independent follow-up candidates. Weights size is not measured peak RSS.
Exact file revisions and SHA-256 from the official publisher's file metadata
are in [model-lock.json](../tools/provider_lab/model-lock.json). Publisher
metadata and exact hash verification give byte consistency, not a signature
or trusted publication/installation approval. Runtime: MIT llama.cpp b7600
CPU release, exact upstream commit and release asset SHA-256 pinned. This is
a disposable Ubuntu 24.04 x86-64 binary; don't assume Ubuntu 22.04 compatibility.
Actual N150 provider acceptance will need a reviewed exact native build or
compatible binary and explicit isolated host rehearsal.

Sources:
- https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/blob/6dd44a1fb35d11b5d1b28902876ce3cc9e882d0e/qwen2.5-0.5b-instruct-q4_k_m.gguf
- https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF/blob/dd26da440ef0330c47919d1ecae0966d24022222/qwen2.5-1.5b-instruct-q4_k_m.gguf
- https://github.com/ggml-org/llama.cpp/releases/tag/b7600
- https://github.com/ggml-org/llama.cpp/blob/be47fb9285779e900915bd8246eb9664110d4ba5/tools/server/README.md

## One lab, not a second runtime

CI stages public pinned artifacts without secrets, verifies SHA-256 before
extracting exact upstream tar, then enters a fresh loopback-only Linux network
namespace and drops root before any model process. The finite runner is under
tools/provider_lab, not imported by the installed package, no new process
launcher or network dependency in COG. One temporary llama-server per model,
sequential calls on a fixed loopback endpoint, no model downloads or external
provider in the runner. No listener on the host network, no public API or
production credentials. Limit two inference/batch threads, one slot, CPU-only,
2048 context, 5 GiB process virtual-address ceiling (not a cgroup memory cap),
CPU time, no core dump, fixed finite HTTP and startup deadlines and terminate/
kill/reap. This tests a disposable lab, not hostile native-code isolation,
filesystem/device denial or the M2.1B.4 shared transport. No changes to the
01C socket-denying sandbox. Model/runtime provenance/Module Manager distribution
and physical resource contention remain review gates.

Actual existing C1 + B.3A produces two synthetic admitted inquiries (low rate,
sustained sensor-axis rate), current fixture Work ticket and M3.1A preparation.
The fixture session is closed and reservations released BEFORE any model call.
Only the numeric projection and fixed limitations/cue go into a ChatML prompt,
with zero-based sample indices rather than long opaque hashes. No actual source,
user/robot identity, RGD files, secrets, time metadata or tools. The model
generates its own choice of outcome, candidate finding codes, indices and missing
evidence. A fixed GBNF grammar constrains form, not truth. The host maps exact
indices to the already committed fixture refs, attaches host-owned correlation
metadata and reuses M3.1A validation; no invented findings, repair, fallback or
second detector. Semantic validation is explicitly at the fixture preparation
time, with actual elapsed time recorded separately against the original fixture
cap. No live Work dispatch, finish, current authorization or assessment receipt.
Never use a historical fixture as live evidence.

## Measurements and interpretation

Each model process: start-to-ready wall time; first completion after loading
(not a true disk cold-cache measurement), then three subsequent completions
(two fixed cases, two repetitions, no prompt cache requested). Tokenize the
actual prompt and submit those token IDs, hard requested generation cap 128;
check actual reported generated count, evaluated prompt, timing fields and
truncation/stop. Record wall time, prefill/decode, reported tokens/s, sampled
process RSS/high-water and CPU time, exact output and hash (synthetic only).
The measured wall excludes tokenization and prep, so even meeting this bound
does not qualify end-to-end Work latency. No p95 inference from four runs.

Separate gates:
- execution_pass: two actual pinned model loads, eight completed requests,
  nonzero bounded generated token counts, provider cleanup and evidence report.
- contract_valid: unchanged M3.1A structural/ref/cue constraints accepted.
- case_pass: expected candidate finding, missing calibration/frame explicitly
  retained, no truncation/limit stop. Abstention may be contract valid but
  does not pass this specific usefulness criterion. Two easy examples are
  not general intelligence, accuracy or safety evidence.
- within_fixture_wall_cap: actual request duration < original 750ms fixture
  allowance; no renewed TTL or deployment eligibility. Report failures as
  results. Never extend the Work budget to make a benchmark green.

A model may execute successfully and fail contract, usefulness and/or latency.
The small comparison is not provider acceptance or automatic selection.
Retain existing Work semantics and Core review for immutable dispatch snapshot
and exact assessment commitment; neither is implemented by this lab.

## Next gates

B.1 lock/provider comparison and real disposable CI; B.2 native N150 and
workstation measurements with independently authorized finite lab resources;
B.3 provider packaging/isolation and immutable exact model/tokenizer/template
identity, hard runtime/token/resource/cancel gates. M3.1C only after Core
snapshot/assessment review, using the existing Work owner. M3.1D broader
held-out epistemic evaluations. Real RI delivery, Chronograf D03, independent
authority, any remote egress, live inference, production merge and host
installation remain separately gated. No production service or model added.
