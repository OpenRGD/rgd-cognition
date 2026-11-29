"""Actual RI-COMPAT-02, existing Console matcher and COG binder.

Public synthetic fixtures only. RI owns the completed spool validation;
the private producer is separately exercised by its owner, not this suite.
No live source, grant issuer, device, transport or actual physical data.
"""
from copy import deepcopy
from dataclasses import replace
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest

RI = Path(os.environ["RI_CHECKOUT"])
CONSOLE = Path(os.environ["CONSOLE_CHECKOUT"])
CORE_B = Path(os.environ["CORE_B_CHECKOUT"])
sys.path.insert(0, str(CONSOLE / "scripts/tests"))
sys.path.insert(0, str(RI))
from test_ri_periph_compat import fixtures, correlate
from scripts.pilot_review import review_record

from reality_ingress.bounded_intake import (
    SourceScope, preview_spool, apply_spool, GENERALIZED, GENERALIZED_A5, IntakeError,
)
from reality_ingress.evidence import EvidenceStore
from reality_ingress.evidence_access import LocalEvidenceReader
from reality_ingress.generic import canonical_json
from reality_ingress.consumer_ref import verified_ref_from_store
from reality_ingress.integrity_inspection import verify_selected
from reality_ingress.temporal_review import HostClock, TemporalReview
from rgd_cognition.attention_c1 import SourceBinding, _digest as c1_digest
from rgd_cognition.context import context_slice
from rgd_cognition.core_b_adapter import Limits
from rgd_cognition.core_b_c1 import CoreBAttentionHost
from rgd_cognition.ri_imu_binding import ConsoleImuSchema, IMUBindingOwners
from rgd_cognition.ri_observation_ref import (
    RIReferenceContract, RIReferenceConsumer, RIHostPolicy, RILocalOwners,
)
from rgd_cognition.ri_source_binding import (
    SourceOwnedIMUBinder, SourceBindingPolicy, SourceBindingError,
    RI_ACCESS_REVIEW_COMMIT, RI_IMU_COMPAT_02_REVIEW_COMMIT, IMU_A5_PRODUCER,
)

PAKY = "paky-01/imu_publish.py:IMU-RI-01-candidate"

class A5CompatibilityTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.now = 1_000_000_000
        self.index = 0
        self.console, self.row = self.fixture()
        self.stored = self.produce(self.console, self.row)
        ref, s = self.stored["ref"], self.console
        self.binding = SourceBinding("synthetic-cog", s["robot_id"], s["source_id"],
            s["sensor_id"], s["sensor_frame_id"], s["session_id"])
        self.ro, self.co = RILocalOwners(), IMUBindingOwners()
        self.consumer = RIReferenceConsumer(
            RIReferenceContract((RI / "contracts/consumer-observation-ref.v0.1-candidate.schema.json").read_bytes()),
            policy=RIHostPolicy(local_alias=self.binding.local_alias,
                allowed_source_id=s["source_id"], allowed_modality="imu",
                allowed_frame_id=s["sensor_frame_id"], clock_domain_id=ref["time"]["clock_domain_id"],
                boot_id=ref["time"]["boot_id"], same_boot_clock_trusted=False,
                metadata_access=True, payload_access=True, consent=True),
            owners=self.ro, clock_ns=lambda: self.now)
        self.addCleanup(self.consumer.close)
        self.console_schema = ConsoleImuSchema(
            (CONSOLE / "contracts/console/v1/imu-observation.v0.1.schema.json").read_bytes())
        self.binder = self.new_binder()

    def fixture(self, producer=GENERALIZED_A5, sequence=7, mono=123456789):
        # Explicitly authored synthetic fixture, not relabeling real owner bytes.
        sample, row = fixtures()
        row["producer_str"] = producer
        row["temporal_binding"]["receive_timestamp_method"] = "userspace_after_existing_WIT_serial_read"
        original = row["payload"]["console_ingest_sample"]
        sample["sequence"] = original["sequence"] = row["source"]["sample_sequence_uint"] = sequence
        sample["host_monotonic_ns"] = original["host_monotonic_ns"] = row["temporal_binding"]["received_monotonic_ns"] = mono
        if producer in (GENERALIZED, GENERALIZED_A5):
            row["payload"].update(assembly_policy="strict-no-reuse", synchronized=False,
                component_receipt_ages_ns={"acceleration": 10, "angular_velocity": 5, "vendor_euler": 0},
                host_receipt_span_ns=10)
        return sample, row

    def spool(self, sample, row):
        self.index += 1
        folder = self.root / str(self.index)
        folder.mkdir()
        spool = folder / "spool"
        spool.mkdir(mode=0o700)
        scope = SourceScope(row["producer_str"], sample["robot_id"], sample["sensor_id"],
            sample["source_id"], sample["sensor_frame_id"], sample["session_id"],
            row["temporal_binding"]["clock_domain_ref"]["boot_id_str"])
        raw = canonical_json(row) + b"\n"
        path = spool / scope.filename
        path.write_bytes(raw)
        path.chmod(0o600)
        report = {"state": "COMPLETED", "filename": scope.filename,
                  "written": 1, "enqueued": 1, "error_code": None,
                  "history_committed": False, "actuation_enabled": False}
        # Synthetic completed report only. Owner's actual writer test is
        # separate; this exercises RI's existing validation without copying it.
        if row["producer_str"] == GENERALIZED_A5:
            report.update(written_bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest())
        return spool, scope, report, EvidenceStore(folder / "store")

    def produce(self, sample, row):
        spool, scope, report, store = self.spool(sample, row)
        preview = preview_spool(spool, scope, report)
        self.assertEqual(preview.status, "PREVIEW", preview)
        applied = apply_spool(store, spool, scope, report, expected_spool_sha256=preview.spool_sha256)
        self.assertEqual((applied.status, applied.created), ("IMPORTED", 1))
        obs, = (p.stem for p in store.observations.glob("obs_*.json"))
        ref = verified_ref_from_store(store, obs)
        owner = object()
        reader = LocalEvidenceReader(store.root, owner=owner, clock_ns=lambda: self.now)
        self.addCleanup(reader.close, owner)
        reader.register_evidence(owner, canonical_json(ref),
            purposes=frozenset({"diagnostics", "cognition"}), retention_seconds=60,
            metadata_consent=True, payload_consent=True)
        return dict(spool=spool, scope=scope, report=report, store=store, preview=preview,
                    obs=obs, ref=ref, owner=owner, reader=reader, row=row, sample=sample)

    def new_binder(self, **kw):
        args = dict(enabled=True, ri_access_review_commit=RI_IMU_COMPAT_02_REVIEW_COMMIT)
        args.update(kw)
        binder = SourceOwnedIMUBinder(self.console_schema, self.consumer,
            policy=SourceBindingPolicy(self.binding, **args), owners=self.co, correlator=correlate)
        self.addCleanup(binder.close)
        return binder

    def grant(self, item=None, purpose="cognition", **kw):
        s = item or self.stored
        args = dict(ttl_seconds=30, payload=True, max_reads=5)
        args.update(kw)
        return s["reader"].grant(s["owner"], s["obs"], purpose=purpose, **args)

    def read(self, item=None, channel=None, purpose="cognition", include_payload=True):
        s = item or self.stored
        if channel is None:
            channel = self.grant(s, purpose=purpose, payload=include_payload)
        return s["reader"].read(channel, s["obs"], purpose=purpose, include_payload=include_payload)

    def bind(self, item=None, *, view=None, binder=None, sample=None, reference=None, payload=None):
        s = item or self.stored
        v = view if view is not None else self.read(s)
        # Positive path requires an actual, current A04 checked view. Negative
        # tests deliberately pass the real blocked state or malformed input.
        return (binder or self.binder).bind(self.co.publisher, self.ro.reader,
            reference=reference if reference is not None else json.loads(v.reference_json or b"{}"),
            sample=sample if sample is not None else s["sample"],
            stored_payload=payload if payload is not None else v.payload_bytes,
            availability=v.availability)

    def test_owner_pins_and_exact_a5_label(self):
        self.assertEqual(RI_IMU_COMPAT_02_REVIEW_COMMIT, "bb8a48037bd309d739b66ca36132bb2e6b288b38")
        self.assertEqual(IMU_A5_PRODUCER, GENERALIZED_A5)
        for path, expected in (
            (RI / "src/reality_ingress/bounded_intake.py", "250819ed97d51e2cb1c343d38b43d10c2a2abd55"),
            (RI / "src/reality_ingress/evidence_access.py", "42cf218b38b49083e2201e10fa2f33bba94ed6df"),
            (RI / "contracts/consumer-observation-ref.v0.1-candidate.schema.json", "3d92e074e71593bf6db0a735394c628ea131668d"),
            (CONSOLE / "scripts/ri_periph_compat.py", "34710eba7cecf0235cd2651edd286f5ac79a41fe"),
        ):
            raw = path.read_bytes()
            self.assertEqual(hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest(), expected)

    def test_explicit_successor_profile_and_original_default(self):
        v = self.read()
        legacy = SourceBindingPolicy(self.binding, enabled=True)
        self.assertEqual(legacy.ri_access_review_commit, RI_ACCESS_REVIEW_COMMIT)
        with self.assertRaisesRegex(SourceBindingError, "SOURCE_PROFILE_UNSUPPORTED"):
            self.bind(view=v, binder=self.new_binder(ri_access_review_commit=RI_ACCESS_REVIEW_COMMIT))
        self.assertEqual(self.consumer.inspect()["seen_count"], 0)
        for pin in ("main", "latest", "a5", "0"*40, None, True):
            with self.assertRaisesRegex(SourceBindingError, "UNREVIEWED_RI_ACCESS_PROFILE"):
                SourceBindingPolicy(self.binding, enabled=True, ri_access_review_commit=pin)
        self.assertEqual(self.bind()["status"], "ASSOCIATED_SOURCE_CONTENT")

    def test_actual_a03_a04_a05_a06_to_existing_console_and_c1_digest(self):
        s = self.stored
        proof = verify_selected(s["store"].root, s["obs"])
        self.assertEqual((proof.status, proof.checkpoint_status), ("CHECKED", "NEW_BASELINE_ONLY"))
        reviewer = TemporalReview(owner=s["owner"], clock=HostClock("fixture", "other-domain", "other-boot"),
                                  clock_ns=lambda: self.now)
        diag = self.grant(purpose="diagnostics")
        gate = review_record(s["reader"], reviewer, s["owner"], diag, s["obs"],
                             expected_checkpoint_sha256=proof.checkpoint.sha256)
        self.assertEqual((gate.status, gate.receipt_age_state), ("REVIEWED", "UNKNOWN"))
        self.assertFalse(gate.live_delivery)
        self.assertFalse(gate.physical_authorized)
        self.assertEqual(self.read(channel=diag).availability, "NOT_AUTHORIZED")
        v = self.read()
        self.assertEqual((v.status, v.availability), ("PAYLOAD_RESOLVED", "AVAILABLE"))
        self.assertEqual(v.payload_bytes, canonical_json(self.row))
        self.assertEqual(json.loads(v.payload_bytes)["producer_str"], IMU_A5_PRODUCER)
        self.assertEqual(json.loads(v.reference_json), s["ref"])
        before = canonical_json(self.console)
        result = self.bind(view=v)
        a = result["association"]
        self.assertEqual(a["observation_id"], s["obs"])
        self.assertEqual(a["payload_sha256_hex"], s["ref"]["payload_sha256_hex"])
        self.assertEqual(a["c1_evidence_ref"], c1_digest({"scope": vars(self.binding),
                                                       "payload_digest": c1_digest(self.console)}))
        self.assertEqual(canonical_json(self.console), before)
        self.assertEqual(a["freshness"], "UNKNOWN")
        self.assertEqual(a["time_alignment"], "NOT_ESTABLISHED")
        self.assertEqual(a["source_authentication"], "NOT_VERIFIED")
        self.assertEqual(a["calibration_status"], "UNVERIFIED")
        self.assertEqual(a["origin"], "SYNTHETIC")
        self.assertIsNone(a["life_id"])
        self.assertIsNone(a["chronon_id"])
        for key in ("can_generate_goal", "may_actuate", "grants_authority", "history_committed"):
            self.assertIs(a[key], False)
        self.assertNotIn("payload", a)
        self.assertFalse(self.binder.inspect()["work_connected"])

        # Exercise existing Work negative path with UNKNOWN, not a new delivery API.
        schema = (CORE_B / "contracts/kernel/v0.1.0/schemas/kernel-goal-effect.schema.json").read_bytes()
        host = CoreBAttentionHost(schema, context_supplier=lambda: context_slice(self.binding.local_alias),
                                   binding=self.binding, policy=Limits(enabled=True), clock=lambda: self.now)
        self.addCleanup(host.close)
        host.set_resources(host.owners.operator, "NORMAL")
        outcome = host.ingest(self.console, received_ns=self.now, freshness=a["freshness"], consent=True)
        self.assertEqual(outcome["attention"]["reason_code"], "OBSERVATION_NOT_FRESH")
        self.assertIsNone(outcome["proposal"])
        self.assertEqual(host.work.inspect()["goals"], {})
        self.assertEqual(host.work.inspect()["usage"]["reserved_slots"], 0)

    def test_wrong_or_missing_completion_digest_cannot_reach_store(self):
        spool, scope, report, store = self.spool(self.console, self.row)
        p = preview_spool(spool, scope, report)
        self.assertEqual(p.status, "PREVIEW")
        for bad in ({k:v for k,v in report.items() if k!="sha256"},
                    dict(report, sha256="0"*64),
                    {k:v for k,v in report.items() if k!="written_bytes"}):
            self.assertEqual(preview_spool(spool, scope, bad).status, "REJECTED")
            self.assertEqual(apply_spool(store, spool, scope, bad,
                expected_spool_sha256=p.spool_sha256).status, "REJECTED")
        self.assertEqual(list(store.observations.iterdir()), [])
        self.assertEqual(list(store.payloads.rglob("*.bin")), [])
        self.assertEqual(self.binder.inspect()["associations"], 0)

    def test_legacy_paky_and_a4_still_accepted(self):
        for n, producer in enumerate((PAKY, GENERALIZED)):
            sample, row = self.fixture(producer, sequence=20+n, mono=200000000+n)
            s = self.produce(sample, row)
            self.assertEqual(self.bind(s)["status"], "ASSOCIATED_SOURCE_CONTENT")

    def test_no_wildcard_or_implicit_future_profile(self):
        for label in (GENERALIZED_A5.replace("a5","a6"), GENERALIZED_A5+"-unknown", "rgd-imu/0.1.0a5"):
            with self.assertRaises(IntakeError):
                replace(self.stored["scope"], producer=label)
            # Deliberately fabricated negative handoff; no authorization inferred.
            row = dict(self.row, producer_str=label)
            payload = canonical_json(row)
            reference = dict(self.stored["ref"], payload_size_bytes=len(payload),
                             payload_sha256_hex=hashlib.sha256(payload).hexdigest())
            with self.assertRaisesRegex(SourceBindingError, "SOURCE_PROFILE_UNSUPPORTED"):
                self.bind(reference=reference, payload=payload)
        self.assertEqual(self.consumer.inspect()["seen_count"], 0)

    def test_signed63_intersection_exact_without_ri_u64_restriction(self):
        for value in ((1<<53)+1, (1<<63)-1):
            sample, row = self.fixture(sequence=value, mono=value)
            s = self.produce(sample, row)
            v = self.read(s)
            self.assertEqual(json.loads(v.payload_bytes)["source"]["sample_sequence_uint"], value)
            self.assertEqual(self.bind(s, view=v)["status"], "ASSOCIATED_SOURCE_CONTENT")
        for value in (1<<63, (1<<64)-1):
            sample, row = self.fixture(sequence=value, mono=value)
            s = self.produce(sample, row)
            v = self.read(s)
            self.assertEqual(json.loads(v.payload_bytes)["source"]["sample_sequence_uint"], value)
            with self.assertRaisesRegex(SourceBindingError, "SOURCE_INPUT_INVALID"):
                self.bind(s, view=v)
        self.assertEqual(self.binder.inspect()["associations"], 2)

    def test_metadata_to_checked_view_collision_preserved(self):
        v = self.read(include_payload=False)
        self.assertEqual((v.status, v.availability), ("REFERENCE_ONLY", "UNKNOWN"))
        self.consumer.accept(self.ro.reader, json.loads(v.reference_json), evidence_state="UNKNOWN")
        with self.assertRaisesRegex(SourceBindingError, "RI_REFERENCE_ACCESS_OR_CONFLICT"):
            self.bind()
        self.assertEqual(self.consumer.inspect()["seen_count"], 1)
        self.assertEqual(self.binder.inspect()["associations"], 0)

    def test_reimport_and_fresh_authorized_replay_inert(self):
        s = self.stored
        self.assertEqual(self.bind()["status"], "ASSOCIATED_SOURCE_CONTENT")
        again = apply_spool(s["store"], s["spool"], s["scope"], s["report"],
                            expected_spool_sha256=s["preview"].spool_sha256)
        self.assertEqual((again.created, again.already_present), (0,1))
        self.assertEqual(self.bind(), {"status": "DUPLICATE", "association": None})
        self.assertEqual(self.consumer.inspect()["seen_count"], 1)

    def test_revocation_and_expiry_require_new_current_authorized_view(self):
        s = self.stored
        ch = self.grant()
        self.assertEqual(self.bind(view=self.read(channel=ch))["status"], "ASSOCIATED_SOURCE_CONTENT")
        s["reader"].revoke(s["owner"], ch)
        expired = self.grant(ttl_seconds=1)
        self.now += 1_000_000_000
        for channel in (ch, expired):
            v = self.read(channel=channel)
            self.assertEqual(v.availability, "NOT_AUTHORIZED")
            self.assertIsNone(v.payload_bytes)
            with self.assertRaisesRegex(SourceBindingError, "SOURCE_EVIDENCE_UNAVAILABLE"):
                self.bind(view=v)
        self.assertEqual(self.binder.inspect()["associations"], 1)

    def test_archive_clock_setting_cannot_promote_to_fresh(self):
        self.consumer.policy = replace(self.consumer.policy, same_boot_clock_trusted=True)
        with self.assertRaisesRegex(SourceBindingError, "ARCHIVE_CLOCK_POLICY_REQUIRED"):
            self.bind()
        self.assertEqual(self.consumer.inspect()["seen_count"], 0)

    def test_exact_console_match_preserved(self):
        wrong = deepcopy(self.console)
        wrong["angular_velocity_rad_s"][0] += 0.1
        with self.assertRaisesRegex(SourceBindingError, "SOURCE_CONTENT_NOT_MATCHED"):
            self.bind(sample=wrong)
        self.assertEqual(self.binder.inspect()["associations"], 0)

    def test_changed_source_profile_same_session_sequence_conflicts(self):
        self.assertEqual(self.bind()["status"], "ASSOCIATED_SOURCE_CONTENT")
        sample, row = self.fixture(GENERALIZED)
        s = self.produce(sample, row)
        with self.assertRaisesRegex(SourceBindingError, "SOURCE_ASSOCIATION_CONFLICT"):
            self.bind(s)
        self.assertEqual(self.binder.inspect()["associations"], 1)

    def test_binder_still_default_disabled_and_access_not_granted(self):
        self.assertFalse(SourceBindingPolicy(self.binding).enabled)
        with self.assertRaisesRegex(SourceBindingError, "SOURCE_BINDER_DISABLED"):
            self.bind(binder=self.new_binder(enabled=False))
        self.consumer.policy = replace(self.consumer.policy, payload_access=False)
        with self.assertRaisesRegex(SourceBindingError, "SOURCE_ACCESS_NOT_GRANTED"):
            self.bind()
        self.assertEqual(self.consumer.inspect()["seen_count"], 0)

if __name__ == "__main__":
    unittest.main()
