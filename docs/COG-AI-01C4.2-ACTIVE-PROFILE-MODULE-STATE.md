# COG-AI-01C.4.2 — Active Profile & Module Availability

DRAFT · isolated synthetic owner-reader review · live context HOLD.

Base accepted C.4.1 #46 `8121021343dd678f0348e59027ddd6829cfa45c5`. Preserve C.1–C.4.1 and all
their artifacts. No runtime dependency, new owner, schema, transport, SDK,
device, installer, store, provider, or release. No changes to owner branches.

## Existing surfaces reviewed

- [Core #96](https://github.com/OpenRGD/openrgd/pull/96) at
  cff87aea05eaa12820718d0a57126aff20ded5f3: actual ActiveReader begin/recheck,
  existing RuntimeInstance validator, Selection projection and owner generation.
  Its profile/canonical/utils blobs match the frozen COG verifier; source
  assessment and active reader are reviewed external candidate files, not
  imported by COG runtime. The owner must use the same immutable source and
  independently selected expected root for both readers.
- [Manager #21](https://github.com/OpenRGD/rgd-module-manager/pull/21) at
  7c2fc97b4a2775cf36ce710da82c49f15b5be5c0: existing read-only
  lifecycle.status with probe=False, exact legacy key, Core manager-service
  0.1.0 candidate from its UPSTREAM_PINS.json. The stock validated client
  and transport remain the owner-side path. Its local axes are not the
  receipt for an isolated wheel, supervised endpoint, fresh health or grant.
  In particular health=unknown and operational_status=NOT_ESTABLISHED in
  the ABI; do not make a positive availability assertion.
- No new positive owner reply after the C.4 requests. These are owner-code
  conformance increments, not independent owner authorization.

## Consumer

Extend the existing ConnectedContext and Conversation only. The optional
ActiveProfileReview and ModuleStatusReview are trusted-host bindings allowed
only with a synthetic LocalSession. No command-line option reads owner
records, credentials, selection, sockets or module keys from user input.

For each conversation turn when Core review is provisioned, use the actual
Core reader.begin, compare the existing COG verified root, kernel reference,
ordered selected module hashes and eligible disclosure (COG never widens
Core persona/aspiration disclosure). Keep the exact selection privately for
this session. After constructing the reply, revalidate COG and consume
the exact owner turn with reader.recheck, last before local return. Any
change, expiry, withdrawal, mismatch or other failure invalidates the
reader, clears the C.3 focus and closes the session; no fallback to
supplied-profile answers. Even a new generation with identical bytes
requires a new owner-provisioned session. Owner-local selection report
contains root, generation and selected count, not record/instance/boot IDs.
Core's in-memory high-water, local read consistency and this check cannot
provide atomic publication or durable owner ordering; keep physical
identity, active deployment and all authority flags false. The underlying
C.2 body and Orchestra remain supplied declarations, not live posture/mode.

For Manager, the owner selects one exact legacy key and expected
service_instance_id, and supplies a trusted callback using the existing
canonical request/response validation and authenticated local client.
Read only on explicit status/availability questions. No discovery, probe,
generic command, auto-reconnect or retry. Project bounded owner-reported
compatibility, installation, integrity, activation, execution and health
axes, recovery_required, and a reply commitment. No raw service instance,
run ID, file path, grant or response. A changed service instance, error,
or incompatible response withdraws the binding until a new explicit
owner provisioning. Receipt and active deployment not attested;
availability UNKNOWN; authorization NOT_ATTESTED. Do not equate
source_only with installed executable or enabled with available. The
ordinary CLI has no new owner configured. RI C.4.1 is unchanged.

## Acceptance

Reuse the existing installed COG wheel pipeline and C.2 export fixtures.
One focused review of actual #96 ActiveReader in the same pinned Core
verification environment, including identical-byte reselection, release
fence and owner disclosure. One actual Manager owner/client in a separate
test-only CPython environment (jsonschema 4.23.0, packaging 25.0; COG stays
4.26.0). Use the exact Manager UPSTREAM_PINS, existing test_installation
and Registry synthetic source helper, actual InstallationEngine, journal,
read-only service and existing Unix client. A source-only fixture is not
a physical installation; the only subprocesses are test owner and client,
no module starts. Observe passive axes and changed service instance, no
retry or fallback. Reuse the unchanged C.4.1 tests already in CI; no
additional Fedora RI repeat or independent benchmark. No live authority,
owner grant, device access or promotion.

Future owner gates: Core authenticated runtime selection/generation and
atomic publication; Manager independently qualified installed receipt,
supervised process generation, authenticated endpoint/fresh health, and
actor/operation/resource/scope grant. R04 offline descriptor comparison
remains separate from runtime admission. Continue Chronograf, PROP, Memory
and Evolution only at their existing owner boundaries.
