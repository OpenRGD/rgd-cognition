# COG-M3.1B.2 — Native N150 Inference Benchmark

1 December 2026 · disposable synthetic research lab · no deployment.

## Reference and scope

Frozen COG #23 df8e9d980bad437edf89c79e2c6c689ef82f1ec9: all 19 workflow
families green; actual Ubuntu 24.04 comparison executed 4/4 calls/model.
0.5B mean 4.409s, 29.66 decode tokens/s, VmHWM max 657076 KiB.
1.5B mean 9.293s, 17.13 decode tokens/s, VmHWM max 1902216 KiB.
Both 0/4 contract/usefulness/750ms; do not promote. See
https://github.com/OpenRGD/rgd-cognition/pull/23#issuecomment-7328112061
and report artifact 15526413845. Preserve exact prompt, grammar, weights,
numeric projection, validation, scenarios, repetitions, token cap, thread
count, original fixture wall cap and timeout settings. No prompt tuning in
this increment.

## Stage and build

Require Ubuntu 22.04 x86-64, Intel N150 for actual host profile, system Python
3.10 with venv, CMake, GCC/G++, make, git, curl, timeout, systemd/cgroup v2.
At least 5 GiB MemAvailable and 8 GiB free disk at staging; no concurrent COG
lab/soak/native benchmark. Do not start during physical operation or
resource-sensitive tests. Missing prerequisite stops; no apt installation or
global dependency change. Stage in a new private /var/tmp/rgd-cog-native.*
directory; clone COG at exact reviewed successor head in cog/. Stage
unprivileged using stage_native.sh. Fetch exact Core/Core-B/llama.cpp pins,
version-pinned venv dependencies, official GGUF weights with existing hashes.
No third-party model conversion. This is not a hash-locked Python supply chain.
Resolve CMake to its absolute executable path before entering the restricted
build environment; the disposable runner may locate CMake outside /usr/bin.
The existing compiler and PATH restrictions remain. Build llama-server from same b7600 commit with GGML_NATIVE=ON, static ggml/llama
libraries (not a fully static OS executable), CPU only, two parallel build
jobs and nice 10. CMake configuration and binary digest captured in local
receipt; shallow checkout build number may differ from published b7600,
commit must match. No cmake install, service install or /opt changes.
Build is unprivileged with bounded parallelism and timeout, not a hard cgroup
resource limit. Inspect actual host workload and stop if necessary.
CI uses separate UBUNTU22_CI_COMPAT profile; CI never substitutes for N150.

## Benchmark

run_native.sh starts one distinct temporary systemd unit
rgd-cog-native-bench.service, no persistent service definition, no automatic
restart. PrivateNetwork, PrivateDevices, protected system/home,
no capabilities/no-new-privileges, no AF_UNIX/CAN, writable results only
within the stage (also the explicit TMPDIR for the context resolver), 200% CPU quota, 3 GiB high/4 GiB max memory, zero swap,
32 tasks, 900s service cap, control-group kill. No interface to real sensors,
Docker, RI, Console, Voice, installed runtime or new model services.
Actual unprivileged service checks network namespace and applied cgroup
limits before inference. The user account is retained for access to private
stage; no claim that this is a full hostile native-code sandbox or secure
provider packaging, and no new privileges granted. Existing service untouched.
Compare verifies exact source/configuration/binary/weights again, reuses
M3.1B.1 run_model with original fixtures. Same 45s HTTP and 60s startup caps
and 180s CPU soft cap per model; a slower host may fail the execution gate
rather than relax limits. An incomplete/failed run must not be called PASS;
partial JSON lines in service.log and report are retained. The wrapper never
reopens Work after fixture creation. Native profiling logs CPU model/kernel,
CMake flags, binary hash, cgroup memory/CPU stats, per-model RSS/HWM and CPU,
load average, available memory, individual token counts and completion times.
No host identification/credentials/real data are published automatically.
Stop with sudo systemctl stop rgd-cog-native-bench.service (separate terminal).
If a failure occurs, preserve the stage/logs and inspect before rerun; no
automatic retries of model calls. No deletion of weights/source/results.

## Acceptance

Execution success is all eight completed requests and reaped providers;
contract/usefulness/750ms criteria remain independent. Compare against
same prompt hashes and exact lock, report build/compiler differences.
Four runs/model are a small sample, not p95 or general quality.
Timing of completion excludes tokenizer and setup; not end-to-end cognitive
deadline. CI Ubuntu22.04 compatibility only verifies that environment,
not the actual N150, contention, thermal performance, or product safety.
Operator runs native stage and benchmark, supplies native-report.json and
service.log or failure output with SHA-256. No installed candidate,
source schema, real authority, Work, provider dispatch or actuation changes.
M3.1B.3 isolated packaging and M3.1C Core-B snapshot/assessment gates separate.
