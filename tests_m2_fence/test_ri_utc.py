"""UTC grammar is selected per trusted host. All inputs are synthetic."""
from copy import deepcopy
import sys
import unittest

from rgd_cognition import attention_c1 as c1
from rgd_cognition.attention_c1_demo import FixtureClock, fixture_binding, fixture_sample
from rgd_cognition.attention_session_lab import AttentionSessionLab, SessionFenceError
from rgd_cognition.rgd_context import RGDContextResolver
from rgd_cognition.ri_utc import UtcProfile
import test_attention_session as baseline

PROFILE = UtcProfile.RI_V1
LEAP = "2024-02-29T23:59:59"
NINE = LEAP + ".123456789+00:00"


def sample(i=0):
    return dict(fixture_sample(i), host_receive_utc=NINE, console_received_at=NINE)


class UtcTests(unittest.TestCase):
    def open_session(self, profile=PROFILE, lifetime=10000):
        clock = FixtureClock()
        resolver = RGDContextResolver(baseline.CORE, local_alias="lab-robot",
                                      expected_source_root=baseline.ROOT, clock=clock)
        self.assertEqual(resolver.refresh()["reference_status"], "SOURCE_INTEGRITY_VERIFIED")
        owner = baseline.AuthorityFixture(clock, lifetime)
        session = AttentionSessionLab(baseline.SCHEMA, resolver=resolver, clock_ns=clock,
                                      read_current=owner.read, enabled=True, utc_profile=profile)
        self.addCleanup(session.close)
        session.open()
        session.set_resources("NORMAL")
        return session, clock, owner

    def cue(self):
        session, clock, owner = self.open_session()
        for i in range(3):
            row = sample(i)
            clock.value = row["host_monotonic_ns"] + 250_000_000
            result = session.consume_fixture(row, original_receipt_ns=row["host_monotonic_ns"])
        return session, clock, owner, result

    def test_record_and_cue_profile(self):
        cue = self.cue()[3]["attention"]["cue"]
        valid = [LEAP + ("." + "123456789"[:n] if n else "") + zone
                 for zone in ("Z", "+00:00") for n in range(10)]
        invalid = [LEAP + ".1234567890Z", LEAP + ".Z", "0000-01-01T00:00:00Z",
                   "2023-02-29T00:00:00Z", "2024-13-01T00:00:00Z", "2024-04-31T00:00:00Z",
                   "2024-01-01T24:00:00Z", "2024-01-01T00:60:00Z", "2024-12-31T23:59:60Z",
                   LEAP, LEAP + "-00:00", LEAP + "+01:00", LEAP.replace("T", " ") + "Z",
                   LEAP + "Z\n", LEAP.lower() + "z", LEAP + ".１２３Z", LEAP + ",123Z",
                   LEAP + "." + "1" * 50 + "Z", None, 0]
        for name, row, field in (("ConsoleImuRecord", sample(), "host_receive_utc"),
                                 ("ConsoleImuRecord", sample(), "console_received_at"),
                                 ("AttentionCue", cue, "source_time")):
            for stamp in valid + invalid:
                with self.subTest(field=field, stamp=stamp):
                    record = dict(row, **{field: stamp})
                    original = deepcopy(record)
                    if stamp in valid:
                        self.assertIs(c1._validate(name, record, utc_profile=PROFILE), record)
                    else:
                        with self.assertRaises(c1.AttentionError):
                            c1._validate(name, record, utc_profile=PROFILE)
                    self.assertEqual(record, original)

    def test_mixed_profiles_remain_isolated(self):
        first, clock, _ = self.open_session()
        old, _, _ = self.open_session(None)
        first.consume_fixture(sample(), original_receipt_ns=clock.value)
        # Both supported historical interpreters accept this offset. RI excludes it.
        other = dict(fixture_sample(), host_receive_utc=LEAP + "+01:00")
        self.assertEqual(old.consume_fixture(other, original_receipt_ns=clock.value)
                         ["attention"]["status"], "OBSERVED")
        with self.assertRaises(c1.AttentionError):
            c1._validate("ConsoleImuRecord", other, utc_profile=PROFILE)
        if sys.version_info[:2] == (3, 10):
            with self.assertRaises(c1.AttentionError):
                c1._validate("ConsoleImuRecord", sample())
        else:
            c1._validate("ConsoleImuRecord", sample())
        self.assertEqual(first.heartbeat()["state"], "ACTIVE")

    def test_wrong_profile_or_mode_is_refused(self):
        for value in (True, "ri-utc-v1", 1, object()):
            with self.assertRaisesRegex(c1.AttentionError, "INVALID_UTC_PROFILE"):
                c1.ImuAttention(fixture_binding(), utc_profile=value)
        with self.assertRaisesRegex(c1.AttentionError, "RI_PROFILE_FIXTURE_ONLY"):
            c1.ImuAttention(fixture_binding("AUTHORIZED_LOCAL_FEED"), utc_profile=PROFILE)
        with self.assertRaisesRegex(SessionFenceError, "INVALID_UTC_PROFILE"):
            self.open_session(profile=True)
        for key, value in (("utc_profile", "ri-utc-v1"), ("decision_eligible", True),
                           ("host_monotonic_ns", 1 << 63), ("heading_calibrated", True)):
            with self.assertRaises(c1.AttentionError):
                c1._validate("ConsoleImuRecord", dict(sample(), **{key: value}), utc_profile=PROFILE)

    def test_ninth_digit_collision_and_duplicate(self):
        session, clock, _ = self.open_session()
        def accept(row):
            return session.consume_fixture(row, original_receipt_ns=clock.value)["attention"]
        self.assertEqual(accept(sample())["status"], "OBSERVED")
        self.assertEqual(accept(sample())["reason_code"], "DUPLICATE")
        changed = dict(sample(), console_received_at=NINE.replace("789", "788"))
        self.assertNotEqual(c1._digest(sample()), c1._digest(changed))
        self.assertEqual(accept(changed)["reason_code"], "SEQUENCE_COLLISION")

    def test_scope_and_receipt_order(self):
        for row, receipt, code in (
                (dict(sample(), robot_id="other"), None, "SOURCE_SCOPE_CHANGED"),
                (sample(), None, "ORIGINAL_RECEIPT_INVALID"),
                (sample(), 999999999, "ORIGINAL_RECEIPT_INVALID"),
                (dict(sample(), host_receive_utc=NINE + " "), None, "CONTEXT_CLOCK_OR_WORK_INVALID")):
            with self.subTest(code=code):
                session, _, _ = self.open_session()
                with self.assertRaisesRegex(SessionFenceError, code):
                    session.consume_fixture(row, original_receipt_ns=receipt)
                self.assertEqual(session.close()["usage"]["reserved_slots"], 0)

    def test_cue_and_work_preserve_exact_label_and_expiry(self):
        session, clock, _, result = self.cue()
        cue, proposal = result["attention"]["cue"], result["proposal"]
        self.assertEqual(proposal["admission"]["outcome"], "ADMIT")
        self.assertEqual(proposal["detail"]["source_cue"], cue)
        self.assertEqual(cue["source_time"], NINE)
        self.assertEqual(cue["expires_at_monotonic_ns"], 4000000000)
        self.assertFalse(cue["decision_eligible"] or cue["may_actuate"])
        life = proposal["goal"]["lifetime"]
        self.assertEqual(life["created_ms"] + life["ttl_ms"], 4000)
        clock.value = 4000000000
        self.assertEqual(session.heartbeat()["goals"][cue["cue_id"]], "CANCELLED")

    def test_work_rechecks_cue_before_idempotent_response(self):
        session, _, _, result = self.cue()
        host, proposal = session._host, result["proposal"]
        for field, stamp in (("source_time", LEAP + "+01:00"), ("origin", "PHYSICAL")):
            detail = deepcopy(proposal["detail"])
            detail["source_cue"][field] = stamp
            with self.assertRaises(c1.AttentionError):
                host.work.submit(host.owners.attention, proposal["goal"],
                                 key=proposal["goal"]["goal_id"], task_detail=detail)

    def test_lease_and_revocation_are_separate(self):
        short, clock, _ = self.open_session(lifetime=2999)
        result = short.consume_fixture(sample(), original_receipt_ns=clock.value)
        self.assertEqual(result["reason"], "LEASE_DOES_NOT_COVER_EVIDENCE")
        session, _, owner, _ = self.cue()
        owner.allowed = False
        with self.assertRaisesRegex(SessionFenceError, "AUTHORITY_DENIED"):
            session.heartbeat()
        self.assertEqual(session.close()["usage"]["reserved_slots"], 0)
