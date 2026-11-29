# COG-M2.1A — Stored Evidence Grounding & Conformance

29 November 2026 · candidate · no robot modification or deployment. Stacked on
COG-RI-03 #17, exact head `d624b326da817ded9a955913eb6175a0e26f5cd4`. Paky-01's 01D.7B soak
uses the separate 01C wheel; do not replace its installation or override.

## Owner boundaries and executable progress

This increment is cross-owner conformance, not another production ingestion
adapter. Reuse the exact existing RI A03 intake, A04 reader/lease/retention,
A05 selected checkpoint inspection, A06 temporal reviewer and RI-INTEGRATION-02
owner-only `review_record` harness. Do not copy that harness into COG. Reuse
the accepted Console correlation helper and COG-RI-03 binder; no second
normalization, EvidenceStore, reference issuer, planner or Work admission.
No new package/runtime source, transport, sensor access, schema or release.

The test-only orchestration uses public synthetic Console fixture bytes and
a private temporary RI store. A03 preserves the original receipt/ID. The
owner retains the independently selected checkpoint. The existing RI #14
diagnostics review charges two A04 reads and returns only a summary. A
separate explicit cognition lease and a current A04 checked payload read are
required for the existing binder; the diagnostic result is never a grant.
Fixture bytes/ref are compared to their independently held originals. The
tests assume a serialized trusted host and quiescent store; they do not
implement an atomic cross-component authorization transaction. No production
policy is inferred from these fixture grants.

An association remains UNKNOWN freshness, unverified source and calibration,
session-scoped with null Life/Chronon. Even conditional RECENT_RECEIPT in A06
does not authorize live delivery. Test the actual C1/Core-B negative
admission path with UNKNOWN, no proposal, no reservation. Never send A06
report as an ObservationRef/InputEvent; never enable historical same-boot
FRESH, renew original receipt, clear caches, or silently accept metadata to
checked payload transitions. A04 revocation affects new reads, not copies
already returned. The tested owner-only harness is not a stable consumer API.

## Exact reviewed inputs

- RI #14 `30a10bd123e4b8d88a5faae26a5254b4d16cdf4e` (A03–A06 + pilot readiness):
  [owner gate](https://github.com/OpenRGD/rgd-reality-ingress/blob/30a10bd123e4b8d88a5faae26a5254b4d16cdf4e/scripts/pilot_review.py),
  [temporal return handoff](https://github.com/OpenRGD/rgd-reality-ingress/blob/30a10bd123e4b8d88a5faae26a5254b4d16cdf4e/docs/handoffs/RI-A06-TO-CHRONOGRAF-COG.md).
- Console #22 merge `b331dd32415eeda0d107676920a6dea91170cc4f`;
  original matcher, public fixture and normalized schema unchanged.
- Core-B #11 `55a034ceb1cdaab8bed6848fcdde85c9436bc9e0`; use actual existing
  CoreBAttentionHost and KernelSession, not another Work engine.
- Generalized IMU main at review `50f2337c6514c3dff925bf67c3c51f4ebc7addfc`:
  version 0.1.0a5; ri_export derives producer from version.
  Existing RI #14 and COG #17 allow 0.1.0a4 only; no implicit adoption.
  Public CI does not fetch private owner source or actual recordings.

New CI uses exact pins on Python 3.10/3.12, normal/optimized. Historical
RI03 workflow keeps its original A04 pin and freezes its exact-delta check
at #17. Existing release manifest adds only the reviewed test/doc/workflow
and guard paths. CI outcome must be read from exact-head workflow runs.

## M2.1B — owner decisions before live handoff

1. RI A07 G0–G5 owner pilot remains separate: approved exclusive existing
   publisher, G1 synthetic owner parity, G2 read-only host inventory,
   G3 purpose/retention/rollback and explicit G4 30 s acquisition authorization,
   G5 offline review. Do not initiate it from Cognition.
2. RI + IMU explicitly adopt current producer profile (a5) and verify actual
   installed version; no relabeling. Console retains pilot-only matcher until
   owner generalizes it. COG retains signed-63-bit intersection with RI u64.
3. RI and Chronograf own a separately reviewed live receipt/clock/freshness
   handoff with authorized current bytes, exact source/session, original
   timestamps, expiry, replay, missing/withheld/revoked behavior. Stored
   A06 assessments stay archive-only. At minimum agree a purpose-bound
   delivery interface and independent owner authorization before COG receives
   evidence; a grant must not be derived from a report or ID.
4. C1 requires consecutive samples, default 3, max gap 1 s and max age 3 s.
   The bounded export is up to 1 Hz and can skip sequences. Do not interpolate,
   renumber, or retimestamp to make an archived spool satisfy Attention.
   A live owner-approved stream or explicit separately reviewed sampling
   semantics are required; no competing serial/Console polling reader.
5. Core-B live mode needs the real current RGD context, not the synthetic
   context used in these tests; Core owns identity/Life and future History.
   Maintain sole admission, immutable original TTL and non-actuating scope.
6. The current service denies all new sockets, even Unix; any future
   transport and sandbox change require separate review, exact deployment
   profile and tests. No live provider/Voice/Visual or actuation in M2.1A.

On real evidence, no inference or goal generation from this archive path.
M2.1A is a software gate only; it does not complete M2 or approve a hardware
pilot. RC03B independent review/main integration and 01D long soak remain open.
