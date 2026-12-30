# M2.1B.3A.1 · Opt-in RI UTC validation for the synthetic C1 consumer

24 December 2026 · Candidate only · [Owner request](https://github.com/OpenRGD/rgd-cognition/pull/21#issuecomment-8013977230) · [RI register](https://github.com/OpenRGD/rgd-reality-ingress/pull/15#issuecomment-8013995979)

The [original session](https://github.com/OpenRGD/rgd-cognition/pull/21) at `3e745b3c66698d55f0de0914ad6dfe314e90e4b3` remains the equality control. Its parser depends on the interpreter for fractional widths. On the [Core example](https://github.com/OpenRGD/openrgd/blob/f658019b4c2a31b56303629ac1ae46762e68553c/docs/reconciliation/core-cons-01/reality-ingress.md#what-crosses-the-consumer-boundary), 3.10 withholds at format and 3.12 at foreign scope. Preserve the default parser and both observations.

## Explicit host choice

A trusted synthetic fixture host can import `UtcProfile` from `rgd_cognition.ri_utc` and pass `utc_profile=UtcProfile.RI_V1` when constructing the existing `AttentionSessionLab` or `CoreBAttentionHost`. Session enablement and the existing lease are still required for the session lab. Default is `None`. Strings, booleans, extra sample fields, a feed binding or a physical cue cannot enable this path. This is a local constructor option, with no wire or schema additions.

The [RI label subset](https://github.com/OpenRGD/rgd-reality-ingress/blob/4f46a27d2ddb55a24a41a5bc8728d753e1de33aa/src/reality_ingress/live_pairing.py#L147-L157) has an ASCII Gregorian date, uppercase T, time through whole seconds 00–59, zero or 1–9 digits after an optional decimal point and exactly Z or +00:00. An empty fractional part after the point is invalid. The fraction stays lexical. The calendar validator receives only whole-second components. Each C1 schema has a separate RI format checker. The host passes the same selection through record, cue, goal projection and the existing Work submission check. Default and opt-in instances coexist without a temporary global override.

The consumer checks the supplied object and retains its exact strings. RI retains responsibility for original body and normalized byte commitments. The C1 fingerprint is over its own parsed observation. A valid date grants no age, binding, freshness or permission. Preserve source equality, the original receipt and exclusive deadline, consent, lease and current-authority checks. Foreign records still terminate before same-domain equality. No B.3B connection, new transport, hardware, installed host change or permission.

## Verification

Run the [session workflow](../.github/workflows/m21b3a-session-fencing.yml) with the existing Core and Core-B pins. It exercises the checkout and installed wheel on Python 3.10 and 3.12, normal and optimized. [Eight added methods](../tests_m2_fence/test_ri_utc.py) include 40 supported and 40 excluded record subcases, 40 cue syntax cases, interleaved defaults, terminal ordering, collision detection, Work revalidation, expiry and denial. Keep the 26 prior session tests intact.

[Source scope](../tools/check_ri_utc_scope.py) checks the exact delta against #21, including the five consumer source blobs. The earlier guard runs in a detached worktree at #21. The accumulated release manifest names the three additional base-source modifications explicitly. Session code was already an addition to that release baseline. No historical commit, schema, runtime service, worker, dependency pin or project version changes. Owner acceptance remains open.
