# COG-RI-04 — IMU a5 compatibility

29 November 2026 · offline successor candidate · non-actuating.
Stacked on COG #19 `8c5b6ef11e67518bc126edc92bc1bf7f4bcde046`. The installed 01C/N150
soak and same-artifact rollback baseline remain unchanged.

## Exact owner handoff

[RI return](https://github.com/OpenRGD/rgd-cognition/pull/19#issuecomment-7253314651),
[RI #16](https://github.com/OpenRGD/rgd-reality-ingress/pull/16)
at `bb8a48037bd309d739b66ca36132bb2e6b288b38` (10 workflow families green),
[IMU #6 private owner rehearsal](https://github.com/OpenRGD/rgd-imu/actions/runs/46243974693)
both Python jobs green at `b2577f81111fb07c56889515bb94f01defb1c8d0`,
against producer merge `50f2337c6514c3dff925bf67c3c51f4ebc7addfc`.
Console #22 accepted matcher remains at `b331dd32415eeda0d107676920a6dea91170cc4f`.

RI's shared A03 validator owns a5 row/completion checks and is already
reused by A04/A06. A5 requires the completed report digest and exact
original spool byte count before write, distinct from canonical per-row
digest. Do not duplicate these checks in COG or infer authenticated
completion from an A04 read of a pre-existing store. No producer source
or actual private recording is copied into public CI.

## One existing binder, explicit policy

Only `SourceOwnedIMUBinder` changes: its existing immutable
`SourceBindingPolicy` adds a trusted-host-selected
`ri_access_review_commit`. Default remains historical A04 pin
`3b9a9c2e6d7f69aae3dde1e690fc3c90562a1f43` and original Paky/a4
allowlist. To use the separately reviewed successor, an authorized
local host explicitly selects:

```python
policy = SourceBindingPolicy(binding, enabled=True,
    ri_access_review_commit=RI_IMU_COMPAT_02_REVIEW_COMMIT)
```

The successor admits exactly original Paky, a4 and
`rgd-imu/0.1.0a5:IMU-FOUNDATION-01D-candidate`.
Unknown commit/label is rejected. The pin is a compatibility profile
selection, not a credential, dynamic loader or attestation of the
installed dependency. Actual revision is verified in deployment review
and pinned CI. Binder remains disabled by default, no new authority.

Reuse exact original bytes from current authorized A04 checked view,
separate diagnostics/cognition purpose, actual Console matcher (still
Paky-specific), existing C1 numeric/schema/digest and RI01 whole-ref
fingerprint. No relabeling, new parser, storage, normalization, transport
or admission. Existing signed-63 intersection is unchanged; RI native
u64 remains intact. Duplicate content inert; metadata-to-checked
same-ID collision and same-session/sequence conflict remain. The
successor explicitly refuses same_boot_clock_trusted=True for archive
handoffs; even recent receipt remains UNKNOWN. No upgrade of source,
calibration, identity, time or History authority. Cached bytes are not a
new authorized read; trusted host must reauthorize each use.

## Validation and scope

14 distinct public synthetic cases: original label, exact owner pins,
explicit opt-in/default rejection, actual A03/A04/A05/A06 diagnostics plus
separate cognition read and original Console/C1 binding; real Core-B
negative admission from UNKNOWN; completion report rejection by RI,
legacy profiles, future labels, integer limits, metadata collision,
idempotent reimport, revocation/expiry, unsafe archive clock setting,
numeric mismatch, same-sequence conflict and default disabled/access
denied. Use actual pinned owner code; run Python 3.10/3.12 normal/-O and
installed wheels outside checkout. Exact-head CI evidence required.

Historical RI03 and M2.1A keep their old RI pins and rejection tests;
M2.1B scope checked against exact frozen #19 head. Explicit successor
guard permits one existing production file change plus review/test/CI
paths only. No C1/Core-B/Work/service/schema, dependency version,
installed package, scope of permissions or sandbox changes.

GO for source-level offline candidate conformance only after CI;
actual installed a5 producer, generalized source scope, RI A07 and
RI-LIVE-01 D01–D07 / B.2–B.5 remain separately gated. No physical
acquisition, live delivery, worker inference, deployment or merge.
