"""Actual C1/Core-B with a synthetic authority and original receipt clock."""
from dataclasses import replace
import os
from pathlib import Path
from threading import Thread
import unittest
from unittest.mock import patch

from rgd_cognition.attention_c1_demo import FixtureClock, fixture_sample
from rgd_cognition.attention_session_lab import (
    AttentionSessionLab, FixtureLease, SessionFenceError,
)
from rgd_cognition.core_b_adapter import BridgeError
from rgd_cognition.rgd_context import RGDContextResolver

CORE = Path(os.environ["RGD_CORE_CHECKOUT"])
SCHEMA = (Path(os.environ["CORE_B_CHECKOUT"]) /
          "contracts/kernel/v0.1.0/schemas/kernel-goal-effect.schema.json").read_bytes()
ROOT = "sha256:c049dc3fb91c19e668ef0d35b9b40d9052caf1a458b1a108d58b1896189dd5f9"

class AuthorityFixture:
    def __init__(self, clock, lifetime_ms=10000):
        self.clock = clock
        self.lifetime_ms = lifetime_ms
        self.current = None
        self.allowed = True
        self.calls = 0
        self.hook = None

    def read(self, scope):
        self.calls += 1
        if self.hook is not None:
            self.hook()
        if not self.allowed:
            return None
        if self.current is None:
            self.current = FixtureLease(scope, 1, self.clock()+self.lifetime_ms*1000000)
        return self.current

class FencingTests(unittest.TestCase):
    def make(self, lifetime_ms=10000):
        clock = FixtureClock()
        resolver = RGDContextResolver(CORE, local_alias="lab-robot",
            expected_source_root=ROOT, clock=clock)
        self.assertEqual(resolver.refresh()["reference_status"], "SOURCE_INTEGRITY_VERIFIED")
        authority = AuthorityFixture(clock, lifetime_ms)
        lab = AttentionSessionLab(SCHEMA, resolver=resolver, clock_ns=clock,
                                  read_current=authority.read, enabled=True)
        self.addCleanup(lab.close)
        lab.open()
        lab.set_resources("NORMAL")
        return lab, clock, authority, resolver

    def sample(self, lab, clock, seq, lag_ms=0, row=None):
        sample = fixture_sample(seq) if row is None else row
        clock.value = sample["host_monotonic_ns"]+lag_ms*1000000
        return lab.consume_fixture(sample, original_receipt_ns=sample["host_monotonic_ns"])

    def goal(self, lab, clock, lag_ms=0):
        for i in range(3):
            outcome = self.sample(lab, clock, i, lag_ms)
        p = outcome["proposal"]
        self.assertEqual(p["admission"]["outcome"], "ADMIT")
        return p["goal"]

    def terminal(self, lab, host, reason):
        final = lab.close()
        self.assertEqual((final["state"], final["reason"]), ("CLOSED", reason))
        self.assertTrue(final["fixture_only"])
        self.assertFalse(final["may_actuate"])
        for key in ("reserved_steps", "reserved_wall_ms", "reserved_slots"):
            self.assertEqual(final["usage"][key], 0)
        with self.assertRaises(BridgeError):
            host.work.inspect()
        with self.assertRaisesRegex(SessionFenceError, "SESSION_NOT_NEW"):
            lab.open()
        with self.assertRaisesRegex(SessionFenceError, "SESSION_NOT_ACTIVE"):
            lab.heartbeat()

    def test_disabled_by_default(self):
        with self.assertRaisesRegex(SessionFenceError, "FENCE_LAB_DISABLED"):
            AttentionSessionLab(SCHEMA, resolver=None, clock_ns=None, read_current=None)

    def test_actual_single_admission_completion_original_deadline(self):
        lab, clock, auth, _ = self.make()
        with patch("rgd_cognition.agenda_c0.SessionAgenda.propose",
                   side_effect=AssertionError("second agenda")):
            goal = self.goal(lab, clock, lag_ms=250)
        self.assertEqual(goal["provenance"]["class"], "SYNTHETIC")
        life = goal["lifetime"]
        self.assertEqual((life["created_ms"]+life["ttl_ms"])*1000000, 4_000_000_000)
        self.assertIsNone(goal["context"]["life_binding_ref"])
        ticket = lab.start_work(goal["goal_id"])
        result = lab.finish_fixture(ticket, code="ANALYSIS_COMPLETE",
                                   evidence_refs=goal["provenance"]["evidence_refs"])
        self.assertEqual(result["transition"]["to_state"], "COMPLETED")
        self.assertEqual(result["outcome"]["verification"], "UNVERIFIED")
        self.assertEqual(lab.heartbeat()["usage"]["reserved_slots"], 0)

    def test_unknown_authority_before_first_admission(self):
        lab, clock, auth, _ = self.make()
        host = lab._host
        auth.allowed = False
        with patch.object(host, "ingest", side_effect=AssertionError("denied ingest")):
            with self.assertRaisesRegex(SessionFenceError, "AUTHORITY_DENIED"):
                self.sample(lab, clock, 0)
        self.terminal(lab, host, "AUTHORITY_DENIED")

    def test_short_lease_withholds_without_extending_receipt_or_admitting(self):
        lab, clock, _, _ = self.make(lifetime_ms=2999)
        for i in range(3):
            outcome = self.sample(lab, clock, i)
            self.assertEqual(outcome, {"status":"WITHHELD","reason":"LEASE_DOES_NOT_COVER_EVIDENCE"})
        self.assertEqual(lab.heartbeat()["goals"], {})

    def test_exact_cover_boundary_accepts_and_later_sample_is_withheld(self):
        # All three sample deadlines must fit, not just the oldest cue.
        lab, clock, _, _ = self.make(lifetime_ms=3200)
        self.goal(lab, clock)
        self.assertEqual(self.sample(lab, clock, 3)["reason"], "LEASE_DOES_NOT_COVER_EVIDENCE")

    def test_stale_original_receipt_never_restamped(self):
        lab, clock, _, _ = self.make()
        self.assertEqual(self.sample(lab, clock, 0, lag_ms=3000)["reason"], "EVIDENCE_EXPIRED")
        self.assertEqual(lab.heartbeat()["goals"], {})

    def test_receipt_mismatch_closes(self):
        lab, clock, _, _ = self.make()
        host = lab._host
        clock.advance(250)
        with self.assertRaisesRegex(SessionFenceError, "ORIGINAL_RECEIPT_INVALID"):
            lab.consume_fixture(fixture_sample(0), original_receipt_ns=clock())
        self.terminal(lab, host, "ORIGINAL_RECEIPT_INVALID")

    def test_gap_clears_window_and_replay_is_not_new_input(self):
        lab, clock, _, _ = self.make()
        self.sample(lab, clock, 0)
        self.sample(lab, clock, 1)
        lab.gap()
        duplicate = self.sample(lab, clock, 1)
        self.assertEqual(duplicate["attention"]["reason_code"], "DUPLICATE")
        self.assertIsNone(self.sample(lab, clock, 2)["proposal"])
        self.assertIsNone(self.sample(lab, clock, 4)["proposal"])
        self.assertIsNone(self.sample(lab, clock, 5)["proposal"])
        self.assertIsNotNone(self.sample(lab, clock, 6)["proposal"])

    def test_revoke_running_work_on_heartbeat_and_reject_late_ticket(self):
        lab, clock, auth, _ = self.make()
        goal = self.goal(lab, clock)
        ticket = lab.start_work(goal["goal_id"])
        host = lab._host
        clock.advance(50)
        auth.allowed = False
        with self.assertRaisesRegex(SessionFenceError, "AUTHORITY_DENIED"):
            lab.heartbeat()
        self.terminal(lab, host, "AUTHORITY_DENIED")
        auth.allowed = True
        with self.assertRaisesRegex(SessionFenceError, "SESSION_NOT_ACTIVE"):
            lab.finish_fixture(ticket, code="ABSTAIN", evidence_refs=[])
        with self.assertRaises(BridgeError):
            host.work.finish(host.owners.work, ticket, code="ABSTAIN", evidence_refs=[], key="late")

    def test_lease_expiry_during_silence_closes_exact_boundary(self):
        lab, clock, auth, _ = self.make(lifetime_ms=4000)
        goal = self.goal(lab, clock)
        host = lab._host
        clock.value = auth.current.expires_ns-1
        # A mere lack of samples does not close the session.
        self.assertEqual(lab.heartbeat()["state"], "ACTIVE")
        clock.value = auth.current.expires_ns
        with self.assertRaisesRegex(SessionFenceError, "AUTHORITY_EXPIRED"):
            lab.heartbeat()
        self.terminal(lab, host, "AUTHORITY_EXPIRED")

    def test_evidence_expiry_during_silence_uses_existing_work(self):
        lab, clock, _, _ = self.make()
        goal = self.goal(lab, clock)
        clock.value = 4_000_000_000
        state = lab.heartbeat()
        self.assertEqual(state["goals"][goal["goal_id"]], "CANCELLED")
        self.assertEqual(state["usage"]["reserved_slots"], 0)
        self.assertEqual(state["state"], "ACTIVE")

    def test_revoke_during_actual_admission_withholds_proposal(self):
        lab, clock, auth, _ = self.make()
        host = lab._host
        self.sample(lab, clock, 0)
        self.sample(lab, clock, 1)
        actual = host.work.submit
        def submit(*args, **kwargs):
            result = actual(*args, **kwargs)
            self.assertEqual(result["outcome"], "ADMIT")
            auth.allowed = False
            return result
        with patch.object(host.work, "submit", side_effect=submit):
            with self.assertRaisesRegex(SessionFenceError, "AUTHORITY_DENIED"):
                self.sample(lab, clock, 2)
        self.terminal(lab, host, "AUTHORITY_DENIED")

    def test_revoke_during_actual_finish_withholds_outcome(self):
        lab, clock, auth, _ = self.make()
        goal = self.goal(lab, clock)
        ticket = lab.start_work(goal["goal_id"])
        host = lab._host
        actual = host.work.finish
        def finish(*args, **kwargs):
            result = actual(*args, **kwargs)
            self.assertEqual(result["transition"]["to_state"], "COMPLETED")
            auth.allowed = False
            return result
        with patch.object(host.work, "finish", side_effect=finish):
            with self.assertRaisesRegex(SessionFenceError, "AUTHORITY_DENIED"):
                lab.finish_fixture(ticket, code="ABSTAIN", evidence_refs=[])
        self.terminal(lab, host, "AUTHORITY_DENIED")

    def test_revoke_before_finish_never_calls_work_finish(self):
        lab, clock, auth, _ = self.make()
        goal = self.goal(lab, clock)
        ticket = lab.start_work(goal["goal_id"])
        host = lab._host
        auth.allowed = False
        with patch.object(host.work, "finish", side_effect=AssertionError("denied finish")):
            with self.assertRaisesRegex(SessionFenceError, "AUTHORITY_DENIED"):
                lab.finish_fixture(ticket, code="ABSTAIN", evidence_refs=[])
        self.terminal(lab, host, "AUTHORITY_DENIED")

    def test_result_release_crossing_original_deadline_is_withheld(self):
        lab, clock, auth, _ = self.make()
        goal = self.goal(lab, clock)
        ticket = lab.start_work(goal["goal_id"])
        host = lab._host
        actual = host.work.finish
        def finish(*args, **kwargs):
            result = actual(*args, **kwargs)
            clock.value = 4_000_000_000
            return result
        with patch.object(host.work, "finish", side_effect=finish):
            with self.assertRaisesRegex(SessionFenceError, "EVIDENCE_EXPIRED_BEFORE_RELEASE"):
                lab.finish_fixture(ticket, code="ABSTAIN", evidence_refs=[])
        self.terminal(lab, host, "EVIDENCE_EXPIRED_BEFORE_RELEASE")

    def test_changed_generation_or_lease_never_reopens_old_session(self):
        for changes in ({"generation":2}, {"expires_ns":12_000_000_000}):
            with self.subTest(changes=changes):
                lab, clock, auth, _ = self.make()
                self.goal(lab, clock)
                host = lab._host
                auth.current = replace(auth.current, **changes)
                with self.assertRaisesRegex(SessionFenceError, "AUTHORITY_GENERATION_OR_LEASE_CHANGED"):
                    lab.heartbeat()
                self.terminal(lab, host, "AUTHORITY_GENERATION_OR_LEASE_CHANGED")

    def test_foreign_scope_and_malformed_authority_fail_closed(self):
        for kind in ("scope","generation"):
            lab, clock, auth, _ = self.make()
            host = lab._host
            auth.current = (replace(auth.current, scope=replace(lab.scope))
                            if kind=="scope" else replace(auth.current, generation=True))
            reason = "AUTHORITY_SCOPE_CHANGED" if kind=="scope" else "AUTHORITY_INVALID"
            with self.assertRaisesRegex(SessionFenceError, reason):
                lab.heartbeat()
            self.terminal(lab, host, reason)

    def test_authority_exception_is_redacted_and_closes(self):
        lab, clock, auth, _ = self.make()
        self.goal(lab, clock)
        host = lab._host
        def failed():
            raise OSError("PRIVATE_TOKEN_OR_PATH")
        auth.hook = failed
        with self.assertRaisesRegex(SessionFenceError, "^AUTHORITY_UNAVAILABLE$"):
            lab.heartbeat()
        self.terminal(lab, host, "AUTHORITY_UNAVAILABLE")

    def test_context_invalidation_fences_running_ticket(self):
        lab, clock, _, resolver = self.make()
        goal = self.goal(lab, clock)
        ticket = lab.start_work(goal["goal_id"])
        host = lab._host
        resolver.invalidate()
        with self.assertRaisesRegex(SessionFenceError, "CONTEXT_CLOCK_OR_WORK_INVALID"):
            lab.finish_fixture(ticket, code="ABSTAIN", evidence_refs=[])
        self.terminal(lab, host, "CONTEXT_CLOCK_OR_WORK_INVALID")

    def test_clock_regression_and_exception_release_reservations(self):
        for bad in ("regression", "exception"):
            lab, clock, _, _ = self.make()
            goal = self.goal(lab, clock)
            lab.start_work(goal["goal_id"])
            host = lab._host
            if bad=="regression":
                clock.value -= 1
            else:
                def fail():
                    raise OSError("PRIVATE_CLOCK")
                lab._clock = fail
            with self.assertRaisesRegex(SessionFenceError, "CONTEXT_CLOCK_OR_WORK_INVALID"):
                lab.heartbeat()
            self.terminal(lab, host, "CONTEXT_CLOCK_OR_WORK_INVALID")

    def test_stream_loss_and_foreign_source_are_terminal(self):
        lab, clock, _, _ = self.make()
        self.goal(lab, clock)
        host = lab._host
        self.assertEqual(lab.stream_lost()["reason"], "STREAM_LOST")
        self.terminal(lab, host, "STREAM_LOST")
        lab, clock, _, _ = self.make()
        host = lab._host
        row = dict(fixture_sample(0), session_id="b"*32)
        with self.assertRaisesRegex(SessionFenceError, "SOURCE_SCOPE_CHANGED"):
            self.sample(lab, clock, 0, row=row)
        self.terminal(lab, host, "SOURCE_SCOPE_CHANGED")

    def test_no_completed_result_redisclosure_and_old_ticket_in_new_session(self):
        lab, clock, _, _ = self.make()
        goal = self.goal(lab, clock)
        ticket = lab.start_work(goal["goal_id"])
        lab.finish_fixture(ticket, code="ABSTAIN", evidence_refs=[])
        host = lab._host
        with self.assertRaisesRegex(SessionFenceError, "TICKET_NOT_CURRENT"):
            lab.finish_fixture(ticket, code="ABSTAIN", evidence_refs=[])
        self.terminal(lab, host, "TICKET_NOT_CURRENT")
        new, clock, _, _ = self.make()
        self.assertNotEqual(new.scope.runtime_id, lab.scope.runtime_id)
        self.assertNotEqual(new.scope.attention_session, lab.scope.attention_session)
        self.goal(new, clock)
        with self.assertRaisesRegex(SessionFenceError, "TICKET_NOT_CURRENT"):
            new.finish_fixture(ticket, code="ABSTAIN", evidence_refs=[])

    def test_foreign_thread_and_reentrant_callback_cannot_mutate(self):
        lab, clock, auth, _ = self.make()
        errors = []
        def other():
            try:
                lab.stream_lost()
            except SessionFenceError as exc:
                errors.append(str(exc))
        t = Thread(target=other); t.start(); t.join()
        self.assertEqual(errors, ["WRONG_OWNER_THREAD"])
        self.assertEqual(lab.heartbeat()["state"], "ACTIVE")
        auth.hook = lab.stream_lost
        host = lab._host
        with self.assertRaisesRegex(SessionFenceError, "AUTHORITY_UNAVAILABLE"):
            lab.heartbeat()
        self.terminal(lab, host, "AUTHORITY_UNAVAILABLE")

    def test_ticket_not_released_if_post_check_consumes_work_budget(self):
        lab, clock, _, _ = self.make()
        goal = self.goal(lab, clock)
        host = lab._host
        actual = host.work.ticket
        def ticket(*args, **kwargs):
            result = actual(*args, **kwargs)
            clock.advance(1000)
            return result
        with patch.object(host.work, "ticket", side_effect=ticket):
            with self.assertRaisesRegex(SessionFenceError, "TICKET_NOT_CURRENT_BEFORE_RELEASE"):
                lab.start_work(goal["goal_id"])
        self.terminal(lab, host, "TICKET_NOT_CURRENT_BEFORE_RELEASE")

    def test_heartbeat_reports_post_check_not_stale_precheck_snapshot(self):
        lab, clock, auth, _ = self.make()
        goal = self.goal(lab, clock)
        clock.value = 3_900_000_000
        before = auth.calls
        def crossing():
            if auth.calls == before+2:
                clock.value = 4_000_000_000
        auth.hook = crossing
        report = lab.heartbeat()
        self.assertEqual(report["goals"][goal["goal_id"]], "CANCELLED")
        self.assertEqual(report["usage"]["reserved_slots"], 0)

    def test_cleanup_failure_is_not_reported_as_clean(self):
        lab, clock, auth, _ = self.make()
        self.goal(lab, clock)
        host = lab._host
        auth.allowed = False
        with patch.object(host, "close", side_effect=RuntimeError("private failure")):
            with self.assertRaisesRegex(SessionFenceError, "^WORK_CLOSE_FAILED$"):
                lab.heartbeat()
        report = lab.close()
        self.assertEqual((report["state"], report["reason"]), ("FAULT","WORK_CLOSE_FAILED"))
        self.assertIsNone(report["usage"])
        with self.assertRaisesRegex(SessionFenceError, "SESSION_NOT_NEW"):
            lab.open()
        host.close()  # test-only cleanup of the deliberately injected failure

if __name__ == "__main__":
    unittest.main()
