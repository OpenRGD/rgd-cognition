"""Actual C1/Work fixture paths plus adversarial inference reply conformance.

No model is executed. All provider replies are explicitly test fixtures.
"""
from copy import deepcopy
from dataclasses import replace
import hashlib
import os
from pathlib import Path
import unittest
from unittest.mock import patch

from rgd_cognition.attention_c1_demo import FixtureClock, fixture_sample
from rgd_cognition.attention_session_lab import AttentionSessionLab, FixtureLease, SessionFenceError
from rgd_cognition.contracts import encode, decode
from rgd_cognition.core_b_adapter import CoreBSchema
from rgd_cognition.inference_fixture import (
    FixtureInferencePolicy, InferenceError, prepare_fixture, validate_fixture_reply,
    bind_fixture_outcome, PROFILE, LIMITATIONS, MAX_BYTES,
)
from rgd_cognition.rgd_context import RGDContextResolver

CORE = Path(os.environ["RGD_CORE_CHECKOUT"])
SCHEMA = (Path(os.environ["CORE_B_CHECKOUT"]) /
          "contracts/kernel/v0.1.0/schemas/kernel-goal-effect.schema.json").read_bytes()
ROOT = "sha256:c049dc3fb91c19e668ef0d35b9b40d9052caf1a458b1a108d58b1896189dd5f9"


class FixtureAuthority:
    def __init__(self, clock):
        self.clock, self.lease, self.allowed = clock, None, True

    def read(self, scope):
        if not self.allowed:
            return None
        if self.lease is None:
            self.lease = FixtureLease(scope, 1, self.clock()+10_000_000_000)
        return self.lease


class InferenceArchitectureTests(unittest.TestCase):
    def setUp(self):
        self.schema = CoreBSchema(SCHEMA)
        self.make()

    def make(self, rate=0.0):
        self.clock = FixtureClock()
        self.resolver = RGDContextResolver(CORE, local_alias="lab-robot",
            expected_source_root=ROOT, clock=self.clock)
        self.assertEqual(self.resolver.refresh()["reference_status"], "SOURCE_INTEGRITY_VERIFIED")
        self.authority = FixtureAuthority(self.clock)
        self.lab = AttentionSessionLab(SCHEMA, resolver=self.resolver, clock_ns=self.clock,
                                       read_current=self.authority.read, enabled=True)
        self.addCleanup(self.lab.close)
        self.lab.open()
        self.lab.set_resources("NORMAL")
        self.samples = []
        # Actual C1 produces the goal; no second agenda or manual goal.
        with patch("rgd_cognition.agenda_c0.SessionAgenda.propose",
                   side_effect=AssertionError("second admission")):
            for i in range(3):
                row = fixture_sample(i, rate=rate)
                self.samples.append(row)
                self.clock.value = row["host_monotonic_ns"]
                result = self.lab.consume_fixture(row, original_receipt_ns=self.clock())
        self.proposal = result["proposal"]
        self.assertEqual(self.proposal["admission"]["outcome"], "ADMIT")
        self.ticket = self.lab.start_work(self.proposal["goal"]["goal_id"])

    def prepare(self, **kw):
        # Exactly one admitted/running fixture job in this harness, so the
        # aggregate reservations here equal that job's remaining allowance.
        # This is not a general public per-job dispatch snapshot API.
        view = self.lab.heartbeat()
        self.assertEqual(len(view["goals"]), 1)
        args = dict(proposal=self.proposal, ticket=self.ticket, binding=self.lab.scope.binding,
                    samples=self.samples, policy=FixtureInferencePolicy(enabled=True),
                    now_ns=self.clock(), remaining_wall_ms=view["usage"]["reserved_wall_ms"],
                    remaining_steps=view["usage"]["reserved_steps"],
                    authorization_end_ns=self.authority.lease.expires_ns)
        args.update(kw)
        return prepare_fixture(self.schema, **args)

    def reply(self, prepared, **kw):
        req = decode(prepared.request_bytes)
        result = {"profile":PROFILE, "request_id":req["request_id"],
                  "request_sha256":hashlib.sha256(prepared.request_bytes).hexdigest(),
                  "ticket_digest":req["ticket_digest"], "code":"ANALYSIS_COMPLETE",
                  "findings":[{"code":"CALIBRATION_UNRESOLVED",
                               "evidence_refs":[req["evidence"][0]["evidence_ref"]]}],
                  "missing_evidence":["CALIBRATION","FRAME_TRANSFORM","QUALIFIED_TIME"]}
        result.update(kw)
        return result

    def validate(self, p, reply=None):
        return validate_fixture_reply(p, encode(self.reply(p) if reply is None else reply),
                                      now_ns=self.clock())

    def finish(self, p, raw):
        a = validate_fixture_reply(p, raw, now_ns=self.clock())
        return self.lab.finish_fixture(self.ticket, code=a["code"],
                                       evidence_refs=a["evidence_refs"])

    def test_existing_attention_work_actual_completion_and_ephemeral_companion(self):
        p = self.prepare()
        raw = encode(self.reply(p))
        result = self.finish(p, raw)
        c = bind_fixture_outcome(self.schema, p, raw, result, now_ns=self.clock())
        self.assertEqual(result["transition"]["to_state"],"COMPLETED")
        self.assertIsNone(result["outcome"]["interpretation"])
        self.assertEqual(c["work_trace_ref"],result["cognitive_trace"]["trace_id"])
        self.assertEqual(c["work_outcome_digest"],result["cognitive_trace"]["outcome_digest"])
        self.assertEqual(c["verification"],"UNVERIFIED")
        self.assertIs(c["reply_committed_by_work"],False)
        for key in ("may_disclose","may_actuate","grants_authority"):
            self.assertIs(c[key],False)
        self.assertEqual(self.lab.heartbeat()["usage"]["reserved_slots"],0)

    def test_minimal_numeric_projection_and_exact_refs(self):
        p = self.prepare()
        r = decode(p.request_bytes)
        self.assertEqual(r["limitations"],list(LIMITATIONS))
        self.assertEqual([x["evidence_ref"] for x in r["evidence"]],
                         self.proposal["goal"]["provenance"]["evidence_refs"])
        for x,s in zip(r["evidence"],self.samples):
            self.assertEqual(set(x),{"evidence_ref","acceleration_m_s2","angular_velocity_rad_s"})
            self.assertEqual(x["angular_velocity_rad_s"],s["angular_velocity_rad_s"])
            self.assertEqual(x["acceleration_m_s2"],s["acceleration_m_s2"])
        for secret in ("fixture-console-robot","fixture-publisher","lab-robot",
                       "console_received_at","host_receive_utc","host_monotonic_ns",
                       "session_id","context_revision","orientation_euler_deg"):
            self.assertNotIn(secret,p.request_bytes.decode())
        self.assertLessEqual(len(p.request_bytes),MAX_BYTES)
        before = p.request_bytes
        self.samples[0]["angular_velocity_rad_s"][0]=9.0
        self.assertEqual(p.request_bytes,before)

    def test_disabled_default_and_invalid_limits(self):
        with self.assertRaisesRegex(InferenceError,"INFERENCE_DISABLED"):
            self.prepare(policy=FixtureInferencePolicy())
        for kw in (dict(wall_ms=1001),dict(max_output_tokens=True),
                   dict(max_input_tokens=2049),dict(max_output_tokens=257)):
            with self.assertRaises(InferenceError):
                FixtureInferencePolicy(**kw)

    def test_exact_goal_and_admission_binding(self):
        for which in ("goal","admission","detail"):
            p=deepcopy(self.proposal)
            if which=="goal":
                p["goal"]["provenance"]["evidence_refs"].reverse()
            elif which=="admission":
                p["admission"]["goal_revision"]="sha256:"+"0"*64
            else:
                p["detail"]["deadline_monotonic_ns"]+=1000000
            with self.subTest(which=which),self.assertRaises(InferenceError):
                self.prepare(proposal=p)

    def test_wrong_ticket_scope_rejected(self):
        t=deepcopy(self.ticket)
        t["context"]["runtime_instance_id"]="foreign:runtime"
        with self.assertRaisesRegex(InferenceError,"TICKET_BINDING_MISMATCH"):
            self.prepare(ticket=t)
        with self.assertRaises(InferenceError):
            self.prepare(ticket=dict(self.ticket,task_generation=True))

    def test_no_physical_profile_or_changed_source_scope(self):
        with self.assertRaisesRegex(InferenceError,"FIXTURE_ONLY"):
            self.prepare(binding=replace(self.lab.scope.binding,mode="AUTHORIZED_LOCAL_FEED"))
        wrong=deepcopy(self.samples)
        wrong[0]["source_id"]="foreign-source"
        with self.assertRaisesRegex(InferenceError,"SOURCE_SCOPE_MISMATCH"):
            self.prepare(samples=wrong)

    def test_exact_full_original_record_matched_before_projection(self):
        for field,value in (("temperature_c",21.0),("console_received_at","2026-10-31T00:00:01Z")):
            rows=deepcopy(self.samples); rows[0][field]=value
            with self.subTest(field=field),self.assertRaisesRegex(InferenceError,"EVIDENCE_CONTENT_MISMATCH"):
                self.prepare(samples=rows)
        for rows in (self.samples[:-1],list(reversed(self.samples)),[self.samples[0]]*3):
            with self.assertRaises(InferenceError):
                self.prepare(samples=rows)

    def test_minimum_original_work_provider_cap_and_half_open_deadline(self):
        p=self.prepare(remaining_wall_ms=75)
        self.assertEqual(p.expires_ns,self.clock()+75_000_000)
        self.assertEqual(decode(p.request_bytes)["limits"]["wall_ms"],75)
        raw=encode(self.reply(p))
        validate_fixture_reply(p,raw,now_ns=p.expires_ns-1)
        with self.assertRaisesRegex(InferenceError,"INFERENCE_DEADLINE_EXPIRED"):
            validate_fixture_reply(p,raw,now_ns=p.expires_ns)
        with self.assertRaisesRegex(InferenceError,"INFERENCE_DEADLINE_EXPIRED"):
            validate_fixture_reply(p,raw,now_ns=p.prepared_ns-1)
        q=self.prepare(now_ns=3_999_000_000)
        self.assertEqual(q.expires_ns,4_000_000_000)
        self.assertEqual(decode(q.request_bytes)["limits"]["wall_ms"],1)

    def test_short_authorization_and_invalid_remaining_budget_refused(self):
        with self.assertRaisesRegex(InferenceError,"ORIGINAL_LIFETIME_UNAVAILABLE"):
            self.prepare(authorization_end_ns=3_999_999_999)
        for kw in (dict(remaining_wall_ms=0),dict(remaining_wall_ms=1001),
                   dict(remaining_steps=0),dict(remaining_steps=True)):
            with self.assertRaisesRegex(InferenceError,"WORK_BUDGET_UNAVAILABLE"):
                self.prepare(**kw)

    def test_fractional_budget_not_rounded_up(self):
        p=self.prepare(now_ns=self.clock()+500_000,remaining_wall_ms=2)
        self.assertEqual(decode(p.request_bytes)["limits"]["wall_ms"],1)
        self.assertEqual(p.expires_ns,self.clock()+1_500_000)
        with self.assertRaisesRegex(InferenceError,"NO_INFERENCE_TIME_BUDGET"):
            self.prepare(now_ns=self.clock()+500_000,remaining_wall_ms=1)

    def test_untrusted_raw_frames_rejected(self):
        p=self.prepare()
        raw=encode(self.reply(p))
        for bad in (b'{',b'{"code":NaN}',b'{"code":1,"code":2}',raw+b'\n',
                    b'x'*(MAX_BYTES+1),raw+b'{}'):
            with self.subTest(size=len(bad)),self.assertRaises(InferenceError):
                validate_fixture_reply(p,bad,now_ns=self.clock())

    def test_response_cannot_cross_request_or_ticket(self):
        p=self.prepare(); q=self.prepare()
        self.assertNotEqual(decode(p.request_bytes)["request_id"],decode(q.request_bytes)["request_id"])
        with self.assertRaisesRegex(InferenceError,"INFERENCE_REPLY_BINDING"):
            self.validate(q,self.reply(p))
        for key in ("request_sha256","ticket_digest","request_id"):
            r=self.reply(p);r[key]="wrong"
            with self.assertRaisesRegex(InferenceError,"INFERENCE_REPLY_BINDING"):
                self.validate(p,r)

    def test_no_model_selected_tools_authority_or_free_text(self):
        p=self.prepare()
        for extra in (dict(tool="start_motor"),dict(grants_authority=True),
                      dict(next_goal="new"),dict(text="claim"),dict(deadline_ns=999)):
            r=self.reply(p,**extra)
            with self.assertRaisesRegex(InferenceError,"INFERENCE_REPLY_SHAPE"):
                self.validate(p,r)
        r=self.reply(p);r["findings"][0]["code"]="BODY_POSE_VERIFIED"
        with self.assertRaisesRegex(InferenceError,"INFERENCE_FINDING_UNSUPPORTED"):
            self.validate(p,r)

    def test_unknown_or_duplicate_evidence_refused(self):
        p=self.prepare()
        ref=decode(p.request_bytes)["evidence"][0]["evidence_ref"]
        for refs in ([],["sha256:"+"0"*64],[ref,ref]):
            r=self.reply(p,findings=[{"code":"CALIBRATION_UNRESOLVED","evidence_refs":refs}])
            with self.assertRaisesRegex(InferenceError,"INFERENCE_EVIDENCE_UNKNOWN"):
                self.validate(p,r)

    def test_rotation_hint_requires_actual_existing_cue_and_complete_window(self):
        p=self.prepare()
        refs=self.proposal["goal"]["provenance"]["evidence_refs"]
        r=self.reply(p,findings=[{"code":"POSSIBLE_SENSOR_AXIS_ROTATION","evidence_refs":refs}])
        with self.assertRaisesRegex(InferenceError,"INFERENCE_FINDING_NOT_SUPPORTED_BY_CUE"):
            self.validate(p,r)
        self.make(rate=0.6)
        q=self.prepare(); refs=self.proposal["goal"]["provenance"]["evidence_refs"]
        self.assertEqual(decode(q.request_bytes)["cue_reason"],"SUSTAINED_RATE_UNVERIFIED_FRAME")
        r=self.reply(q,findings=[{"code":"POSSIBLE_SENSOR_AXIS_ROTATION","evidence_refs":refs}])
        self.assertEqual(self.validate(q,r)["evidence_refs"],refs)
        r["findings"][0]["evidence_refs"]=refs[:1]
        with self.assertRaisesRegex(InferenceError,"INFERENCE_FINDING_NOT_SUPPORTED_BY_CUE"):
            self.validate(q,r)

    def test_abstention_and_insufficient_evidence_reuse_work_codes(self):
        for code in ("ABSTAIN","INSUFFICIENT_EVIDENCE"):
            self.make()
            p=self.prepare()
            raw=encode(self.reply(p,code=code,findings=[],missing_evidence=["QUALIFIED_TIME"]))
            outcome=self.finish(p,raw)
            c=bind_fixture_outcome(self.schema,p,raw,outcome,now_ns=self.clock())
            self.assertEqual(c["assessment"]["code"],code)
            self.assertEqual(outcome["outcome"]["evidence_refs"],[])
            goal_id=self.proposal["goal"]["goal_id"]
            state=self.lab.heartbeat()
            if code=="ABSTAIN":
                self.assertEqual(outcome["transition"]["to_state"],"COMPLETED")
                self.assertEqual(state["usage"]["reserved_slots"],0)
            else:
                # The existing Work ABI pauses rather than completes this
                # goal. Remaining reservation is intentional; no auto-resume
                # or repeated call. Original deadline still expires it.
                self.assertEqual(outcome["transition"]["to_state"],"PAUSED")
                self.assertEqual(state["goals"][goal_id],"PAUSED")
                self.assertEqual(state["usage"]["reserved_slots"],1)
                self.clock.value=4_000_000_000
                expired=self.lab.heartbeat()
                self.assertEqual(expired["goals"][goal_id],"CANCELLED")
                self.assertEqual(expired["usage"]["reserved_slots"],0)

    def test_inconsistent_outcome_codes_or_missing_evidence(self):
        p=self.prepare()
        for changes in (dict(code="ANALYSIS_COMPLETE",findings=[]),
                        dict(code="ABSTAIN"),dict(code="INSUFFICIENT_EVIDENCE",findings=[],missing_evidence=[]),
                        dict(missing_evidence=["SENSOR_PRIVATE_PATH"]),dict(missing_evidence=["CALIBRATION"]*2)):
            with self.assertRaises(InferenceError):
                self.validate(p,self.reply(p,**changes))

    def test_outcome_tamper_and_other_valid_work_bundle_refused(self):
        p=self.prepare();raw=encode(self.reply(p));result=self.finish(p,raw)
        bad=deepcopy(result);bad["outcome"]["verification"]="VERIFIED"
        with self.assertRaises(InferenceError):
            bind_fixture_outcome(self.schema,p,raw,bad,now_ns=self.clock())
        self.make();q=self.prepare();other=self.finish(q,encode(self.reply(q)))
        with self.assertRaisesRegex(InferenceError,"INFERENCE_OUTCOME_BINDING"):
            bind_fixture_outcome(self.schema,p,raw,other,now_ns=self.clock())

    def test_characterize_work_outcome_does_not_commit_exact_provider_reply(self):
        # A change in the candidate's missing-evidence list does not change
        # Work code/refs. This is a known limit, not a second result release.
        p=self.prepare();raw=encode(self.reply(p));result=self.finish(p,raw)
        changed=encode(self.reply(p,missing_evidence=["CROSS_SENSOR_CORRELATION"]))
        a=bind_fixture_outcome(self.schema,p,raw,result,now_ns=self.clock())
        b=bind_fixture_outcome(self.schema,p,changed,result,now_ns=self.clock())
        self.assertNotEqual(a["reply_sha256"],b["reply_sha256"])
        self.assertEqual(a["work_outcome_digest"],b["work_outcome_digest"])
        for c in (a,b):
            self.assertIs(c["reply_committed_by_work"],False)
            self.assertIs(c["may_disclose"],False)

    def test_valid_reply_does_not_override_revoked_current_work(self):
        p=self.prepare();raw=encode(self.reply(p))
        a=validate_fixture_reply(p,raw,now_ns=self.clock())
        self.authority.allowed=False
        with self.assertRaisesRegex(SessionFenceError,"AUTHORITY_DENIED"):
            self.lab.finish_fixture(self.ticket,code=a["code"],evidence_refs=a["evidence_refs"])
        self.assertEqual(self.lab.close()["usage"]["reserved_slots"],0)

    def test_no_second_work_finish_from_same_reply_and_no_post_deadline_binding(self):
        p=self.prepare();raw=encode(self.reply(p));result=self.finish(p,raw)
        with self.assertRaisesRegex(SessionFenceError,"TICKET_NOT_CURRENT"):
            self.finish(p,raw)
        with self.assertRaisesRegex(InferenceError,"INFERENCE_DEADLINE_EXPIRED"):
            bind_fixture_outcome(self.schema,p,raw,result,now_ns=p.expires_ns)

if __name__=="__main__":
    unittest.main()
