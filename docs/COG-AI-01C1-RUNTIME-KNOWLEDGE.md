# COG-AI-01C.1 — Runtime & Knowledge Integration

DRAFT / LOCAL READ-ONLY / NO MERGE OR SERVICE ADMISSION.

## Source custody

- RC03 #11 b601674bf3a539ce029e1c2253c2ae4b49e291e9, ancestor in runtime tree.
- Runtime #25 2ecefcfae8f4c0b9e477d602ae434e1a9a90e94e.
- Independent RI UTC #41 af6240d110650c55418c3b1c31d1574799397baa, common #21 3e745b3c66698d55f0de0914ad6dfe314e90e4b3.
- Frozen evaluation #40 aadd053f20fecbb8ef26118171692a5255f509ee.
- Playground #42 6474e97213ff26da7106b4c878ba8556d8eb3103; the AI tree descends from #40.

Three-parent convergence; existing branches remain unchanged. RI source and
tests are retained, no schema, Core pin, effect, grant or default UTC behavior
change. The conflicting historical workflow/scope files are taken from #25;
the old exact review scopes remain scoped to their frozen trees.

## Package and interactive path

One distribution, existing console script, no daemon/autostart/SDK. Setuptools
includes the original named lab Python modules from scripts/ in the wheel;
there are no copied implementations. They retain their historical import names
for compatibility. Only the playground is adapted for the integrated local CLI.
Research entry points and historical provider experiments are not exposed as new
service entry points. Run frozen evaluations from the original exact checkout,
not from an installed wheel or the integrated tree.

LocalSession composes CognitiveHost / RGDGroundedHost and the existing baseline,
then the unchanged Playground, R1 provider transport and evidence resolver.
Known baseline status/identity/recall refusals never go to the provider.
Ordinary knowledge remains a candidate preview; explicit provider approvals,
caps, custody, uncertainty stop and the original semantic gate are retained.
Human-readable output is default; optional diagnostics show receipts.
The existing Qdrant source and E5 model assets remain separately provisioned.
A supplied local Core root is independent of the reviewed static corpus; it is
not an attestation of active selection, physical identity or a corpus-to-robot
binding. The existing SO-101 static projection is deliberately not generalized
in C.1. No persona or aspirations read, no new Memory/History store, no voice
or live observation, no Work admission or action.

## Acceptance

Build the exact source wheel, install it from a per-target dependency wheelhouse
in a fresh environment outside the checkout, no external AI credentials or
calls. Check the original Foundation replay, status and known-identity path,
schema inventory and the existing Qdrant synthetic source smoke. Capture exact
dependency wheel names, versions, hashes, native tags and Python/platform
target. Generated lock is candidate evidence for review, not Manager admission.
Full knowledge dependencies are optional; first qualification is Linux x86_64
Python 3.12. Foundation-only Python 3.10 remains supported. Core profile
inspection uses the existing independently pinned verifier where supplied.

Source-integrity/active-profile limits, C.2, live Memory and Manager/Registry
service admission remain separate. No previous benchmark acceptance is claimed
for this integrated tree; no rerun of paid or independent model benchmarks.

### Historical vs current CI

The historic exact release/scope checks are run on the frozen #25/#41
checkouts, not weakened to accept a different tree. The new C.1 scope check
compares blob identities against the three parents. Required Foundation,
Core/RI and runtime regression jobs remain applicable to the converged tree;
expensive historical native/model experiments are manual. The C.1 hosted
acceptance builds and installs the new wheel outside the checkout and reuses
the existing Qdrant smoke once, now including the same local/knowledge
routing function as the CLI. This does not constitute a real provider call,
a fresh independent benchmark or an active-profile attestation.

### Offline handoff

The Foundation target remains Ubuntu 22.04/Python 3.10; the Knowledge target
includes the optional, separately distributed, pinned Core verifier
(`rgd==0.1.1`, source commit `afe1a831b950a4e6560f0285a0103fc4eaa343b7`) and
its transitive dependencies. The reference profile used for the installed
status check is the existing Core reference source at
`sha256:c049dc3fb91c19e668ef0d35b9b40d9052caf1a458b1a108d58b1896189dd5f9`, not Paky-01's identity or active profile.
Core is built once from the already reviewed source, not downloaded by the
running Cognition service. No change to Core pins or runtime code.

Each CI artifact includes `requirements.lock`, `wheel-inventory.json`,
the complete hash-locked runtime `wheelhouse/`, source commit/tree, build
wheel hashes, installed distributions and local status. Knowledge additionally
includes the Core source commit/tree, verified-profile status and Qdrant
smoke receipt. Install the selected compatible target in its own virtualenv:
`python -m pip install --no-index --find-links wheelhouse --require-hashes -r requirements.lock`.
Do not mix with PERIPH or another environment. Model assets and Qdrant image
are separately pinned by the existing knowledge source; not bundled into
the Python closure. No credentials in artifacts.

Script classification: `rgd-cognition` is the sole Cognition console
entry point (on-demand CLI); `rgd_cognition.service_lab` and
`rgd_cognition.worker_lab` remain historical synthetic lab modules, not
startup services; the 14 AI Python modules retain historical import names
and research entry points, not installation/activation commands. The
optional Core distribution has its own existing `rgd` CLI, not an
alternative Cognition installer. The seven bundled JSON schemas are
unchanged. No service activation, live peer binding or authority is qualified.
