"""M2.1B: characterize actual C1/Core-B consumer seams, NOT a live producer.

All source values and lease deadlines in these tests are synthetic. The local
AUTHORIZED_LOCAL_FEED binding label exercises the existing code path; it is
not a physical source claim, external authorization or production transport.
No RI-LIVE implementation is supplied by Cognition.
"""
from dataclasses import replace
import os
from pathlib import Path
import unittest
from unittest.mock import patch

from rgd_cognition.attention_c1_demo import FixtureClock, fixture_binding, fixture_sample
from rgd_cognition.context import context_slice
from rgd_cognition.core_b_adapter import BridgeError, Limits
from rgd_cognition.core_b_c1 import CoreBAttentionHost
from rgd_cognition.rgd_context import RGDContextResolver

CORE = Path(os.environ["RGD_CORE_CHECKOUT"])
SCHEMA = (Path(os.environ["CORE_B_CHECKOUT"]) /
          "contracts/kernel/v0.1.0/schemas/kernel-goal-effect.schema.json").read_bytes()
ROOT = "sha256:c049dc3fb91c19e668ef0d35b9b40d9052caf1a458b1a108d58b1896189dd5f9"
AGE_NS = 3_000_000_000

class LiveConsumerBoundaryTests(unittest.TestCase):
    def make(self):
        clock = FixtureClock()
        resolver = RGDContextResolver(CORE, local_alias="lab-robot",
                                      expected_source_root=ROOT, clock=clock)
        self.assertEqual(resolver.refresh()["reference_status"], "SOURCE_INTEGRITY_VERIFIED")
        binding = fixture_binding("AUTHORIZED_LOCAL_FEED")
        host = CoreBAttentionHost(SCHEMA, context_supplier=resolver.read,
                                  binding=binding, policy=Limits(enabled=True), clock=clock)
        self.addCleanup(host.close)
        host.set_resources(host.owners.operator, "NORMAL")
        return clock, resolver, host

    def deliver(self, host, clock, sequence, *, lag_ns=0, arrival_as_receipt=False,
                freshness="FRESH", consent=True, sample=None):
        row = fixture_sample(sequence) if sample is None else sample
        original = row["host_monotonic_ns"]
        clock.value = original + lag_ns
        # Explicit controlled test assumption: source and consumer clocks use
        # the same domain. This does NOT establish the real host/boot relation.
        # arrival_as_receipt is a NEGATIVE characterization of a misuse.
        received = clock.value if arrival_as_receipt else original
        return host.ingest(row, received_ns=received, freshness=freshness, consent=consent)

    def series(self, host, clock, **kwargs):
        result = None
        for n in range(3):
            result = self.deliver(host, clock, n, **kwargs)
        return result

    def test_current_context_and_one_admission_on_configured_live_branch(self):
        clock, resolver, host = self.make()
        with patch("rgd_cognition.agenda_c0.SessionAgenda.propose",
                   side_effect=AssertionError("second admission")):
            result = self.series(host, clock)
        proposal = result["proposal"]
        self.assertEqual(proposal["admission"]["outcome"], "ADMIT")
        self.assertEqual(proposal["goal"]["context"]["revision"], resolver.read()["context_revision"])
        self.assertEqual(proposal["goal"]["provenance"]["class"], "DERIVED")
        cue = result["attention"]["cue"]
        # Known characterization: configured mode chooses this label, without
        # proving source authentication. No test outcome is real evidence.
        self.assertEqual(cue["origin"], "PHYSICAL")
        self.assertEqual(cue["evidence_level"], "DECLARED_ONLY")
        self.assertEqual(cue["calibration_status"], "UNVERIFIED")
        self.assertFalse(cue["decision_eligible"])
        self.assertFalse(cue["may_actuate"])
        self.assertIsNone(cue["life_id"])
        self.assertEqual(len(host.work.inspect()["goals"]), 1)

    def test_unverified_context_cannot_enable_live_mode(self):
        clock = FixtureClock()
        with self.assertRaises(BridgeError):
            CoreBAttentionHost(SCHEMA, context_supplier=lambda: context_slice("lab-robot"),
                               binding=fixture_binding("AUTHORIZED_LOCAL_FEED"), clock=clock)

    def test_original_receipt_preserves_original_deadline_with_delivery_lag(self):
        clock, _, host = self.make()
        result = self.series(host, clock, lag_ns=250_000_000)
        cue = result["attention"]["cue"]
        life = result["proposal"]["goal"]["lifetime"]
        original_deadline = fixture_sample(0)["host_monotonic_ns"] + AGE_NS
        self.assertEqual(cue["expires_at_monotonic_ns"], original_deadline)
        self.assertLessEqual((life["created_ms"]+life["ttl_ms"])*1_000_000,
                             original_deadline)

    def test_characterize_arrival_restamping_would_renew_deadline(self):
        # This must NEVER be used as the production mapping. Demonstrate why
        # the RI/clock owner must supply the conservative original bound.
        clock, _, host = self.make()
        bad = self.series(host, clock, lag_ns=250_000_000, arrival_as_receipt=True)
        original_deadline = fixture_sample(0)["host_monotonic_ns"] + AGE_NS
        self.assertEqual(bad["attention"]["cue"]["expires_at_monotonic_ns"],
                         original_deadline + 250_000_000)

    def test_old_receipt_even_with_freshness_claim_cannot_admit(self):
        clock, _, host = self.make()
        result = self.series(host, clock, lag_ns=AGE_NS)
        self.assertEqual(result["attention"]["reason_code"], "OBSERVATION_NOT_FRESH")
        self.assertIsNone(result["proposal"])
        self.assertEqual(host.work.inspect()["goals"], {})

    def test_unknown_or_stale_current_delivery_cannot_admit(self):
        for state in ("UNKNOWN", "STALE"):
            with self.subTest(state=state):
                clock, _, host = self.make()
                result = self.series(host, clock, freshness=state)
                self.assertEqual(result["attention"]["reason_code"], "OBSERVATION_NOT_FRESH")
                self.assertIsNone(result["proposal"])
                self.assertEqual(host.work.inspect()["goals"], {})

    def test_decimated_spool_preserves_gaps_and_never_forms_c1_window(self):
        clock, _, host = self.make()
        # 10 Hz source, export at 1 Hz: original sequence increments by ten.
        for sequence in range(0, 60, 10):
            result = self.deliver(host, clock, sequence)
            self.assertIsNone(result["proposal"])
            self.assertEqual(result["attention"]["reason_code"], "WARMING_UP")
        self.assertEqual(host.work.inspect()["goals"], {})

    def test_duplicate_and_foreign_session_do_not_supply_new_evidence(self):
        clock, _, host = self.make()
        self.deliver(host, clock, 0)
        result = self.deliver(host, clock, 0)
        self.assertEqual(result["attention"]["reason_code"], "DUPLICATE")
        foreign = dict(fixture_sample(1), session_id="b"*32)
        result = self.deliver(host, clock, 1, sample=foreign)
        self.assertEqual(result["attention"]["reason_code"], "SOURCE_BINDING_MISMATCH")
        self.assertIsNone(result["proposal"])
        self.assertIsNone(self.deliver(host, clock, 2)["proposal"])
        self.assertEqual(host.work.inspect()["goals"], {})

    def test_characterize_consent_denial_not_a_revocation_of_existing_work(self):
        clock, _, host = self.make()
        goal = self.series(host, clock)["proposal"]["goal"]
        goal_id = goal["goal_id"]
        host.work.move(host.owners.work, goal_id, "RUNNING", key="start")
        old = host.work.ticket(host.owners.work, goal_id)
        result = self.deliver(host, clock, 3, consent=False)
        self.assertEqual(result["attention"]["reason_code"], "CONSENT_DENIED")
        self.assertIsNone(result["proposal"])
        # Existing input rejection does not cancel a running job. The trusted
        # host MUST act on external revocation via the Work owner.
        self.assertEqual(host.work.inspect()["goals"][goal_id]["state"], "RUNNING")
        closed = host.close()
        for key in ("reserved_slots", "reserved_steps", "reserved_wall_ms"):
            self.assertEqual(closed["usage"][key], 0)
        with self.assertRaises(BridgeError):
            host.work.finish(host.owners.work, old, code="ABSTAIN",
                             evidence_refs=[], key="late")

    def test_characterize_external_lease_not_part_of_current_work_lifetime(self):
        clock, _, host = self.make()
        proposal = self.series(host, clock)["proposal"]
        goal = proposal["goal"]
        # A hypothetical external lease expires before the goal deadline.
        # Neither existing C1 nor Work has a lease argument. Prove the gap,
        # not a new policy: the future host must fence or bound admission.
        external_lease_deadline = clock.value + 100_000_000
        life = goal["lifetime"]
        self.assertGreater((life["created_ms"]+life["ttl_ms"])*1_000_000,
                           external_lease_deadline)
        clock.value = external_lease_deadline
        self.assertEqual(host.work.inspect()["goals"][goal["goal_id"]]["state"], "ADMITTED")
        closed = host.close()
        self.assertEqual(closed["usage"]["reserved_slots"], 0)

    def test_current_context_revocation_refuses_late_outcome(self):
        clock, resolver, host = self.make()
        proposal = self.series(host, clock)["proposal"]
        goal = proposal["goal"]
        host.work.move(host.owners.work, goal["goal_id"], "RUNNING", key="start")
        ticket = host.work.ticket(host.owners.work, goal["goal_id"])
        resolver.invalidate()
        with self.assertRaises(BridgeError):
            host.work.finish(host.owners.work, ticket, code="ABSTAIN",
                             evidence_refs=[], key="late")
        self.assertEqual(host.close()["usage"]["reserved_slots"], 0)

if __name__ == "__main__":
    unittest.main()
