# COG-M2.1B — Authorized Live Attention Handoff

29 November 2026 · consumer-side design and executable boundary
characterization, **not live delivery approval**. Stacked on M2.1A #18
`95595a1786b451d94c86d9f453aadb238ec33833` (all fourteen workflow families passed).

Single joint contract proposal: RI-owned
[RI-LIVE-01 #15](https://github.com/OpenRGD/rgd-reality-ingress/pull/15),
`c11d1dde299bc27e3d5f05c8c9bef9a4451dd41c`,
[exact review document](https://github.com/OpenRGD/rgd-reality-ingress/blob/c11d1dde299bc27e3d5f05c8c9bef9a4451dd41c/docs/handoffs/RI-LIVE-01-COG-M21B.md).
Do not create a second copy of its contract/schema in Cognition. RI owns
the actual stream port; IMU/Console own the accepted sample fan-out and
normalization; Core/Chronograf own authority/context/clock semantics.
The separate archive path and M2.1A remain unchanged.

## Executable consumer findings / review request

Tests use the exact existing pinned RGD context resolver and Core-B
schema, actual C1/CoreBAttentionHost/KernelSession, local controlled
fixture clocks and synthetic Console-shaped samples. The configured
AUTHORIZED_LOCAL_FEED branch can admit a DERIVED epistemic goal with
current context and an owner-provided fresh receipt. Its cue labels
origin PHYSICAL by configuration, not verified physical provenance.
No worker, actual sensor or authenticated live transport is exercised.

The proposed RI/host interface must close these precise gaps:
- Existing C1's caller-provided receipt/freshness cannot itself establish
  source clock relation or genuine live presentation. Passing an arrival
  receipt instead of the original conservative receipt would extend the
  cue/Work deadline. Characterize this unsafe mapping; never adopt it.
- 1 Hz decimated export with original sequence gaps never forms a C1
  window. Do not renumber or synthesize missing samples.
- Input consent denial clears the attention window but DOES NOT cancel a
  previously running Work job. The external owner must fence/close the
  existing Work session on revocation/loss; no new admission or late
  result. Current Work lifetime does not independently know external RI
  lease deadlines. A valid stream lease must cover the eligible lifetime
  or a separately reviewed earlier-expiry integration must be provided.
- Explicit existing host.close releases reservations and refuses old
  tickets. Current RGD context invalidation refuses late outcomes.
  These are local API guarantees, not asynchronous cancellation of a
  remote provider. Do not enable automatic resume or session rollover.
- WorkerLab remains synthetic-only, and ServiceLoop is not a live
  dispatcher. No physical-origin task execution until M3. Current
  sandbox denies all new sockets; L4 must choose/review transport
  separately. No new service, root permissions or store mount.

## Scope and acceptance

No production runtime, schema, policy, existing source pin or package
version changes. No second reader, parser, normalization, store, grant
issuer, clock verifier or Work planner. Eleven new distinct tests
run on Python 3.10/3.12 normal/optimized; exact-head CI required.
Some tests characterize intentionally unsupported misuse; a PASS in
those tests confirms the gap, not permission to use it. Historical
M2.1A CI scope check is frozen to the reviewed commit; exact M2.1B
delta and global release scope still enforced.

RI-LIVE-01 gates L0–L5 need owner dispositions, then implementation and
conformance on the actual RI release port (including deny/revoke before
release, original receipt, replay, correlation and independent transport
tests). This PR is only the COG consumer requirement/characterization.
Do not call the actual hardware path, alter the Paky-01 soak test,
or treat a fixture authorization as a real grant. RC03B, 01D and the
RI A07 finite acquisition gate remain separate.
