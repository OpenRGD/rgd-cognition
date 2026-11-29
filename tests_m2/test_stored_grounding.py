"""Cross-owner rehearsal only: synthetic fixture, private temporary store, no live feed."""
from copy import deepcopy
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
    SourceScope, preview_spool, apply_spool, IntakeError, GENERALIZED,
)
from reality_ingress.evidence import EvidenceStore
from reality_ingress.evidence_access import LocalEvidenceReader
from reality_ingress.consumer_ref import verified_ref_from_store
from reality_ingress.generic import canonical_json
from reality_ingress.integrity_inspection import verify_selected
from reality_ingress.temporal_review import HostClock, PublisherClockClaim, TemporalReview
from rgd_cognition.attention_c1 import SourceBinding
from rgd_cognition.context import context_slice
from rgd_cognition.core_b_adapter import Limits
from rgd_cognition.core_b_c1 import CoreBAttentionHost
from rgd_cognition.ri_imu_binding import ConsoleImuSchema, IMUBindingOwners
from rgd_cognition.ri_observation_ref import (
    RIReferenceContract, RIReferenceConsumer, RIHostPolicy, RILocalOwners,
    RIRefError,
)
from rgd_cognition.ri_source_binding import (
    SourceOwnedIMUBinder, SourceBindingPolicy, SourceBindingError,
)

class StoredGroundingTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.now = 1_000_000_000
        self.console, self.row = fixtures()
        # Existing public Console fixture, source shape as used in RI03.
        # This is NOT execution of a real publisher or sensor.
        self.row["producer_str"] = "paky-01/imu_publish.py:IMU-RI-01-candidate"
        self.row["temporal_binding"]["receive_timestamp_method"] = "userspace_after_existing_WIT_serial_read"
        s = self.console
        boot = self.row["temporal_binding"]["clock_domain_ref"]["boot_id_str"]
        self.scope = SourceScope(self.row["producer_str"], s["robot_id"], s["sensor_id"],
            s["source_id"], s["sensor_frame_id"], s["session_id"], boot)
        self.spool = self.root / "spool"
        self.spool.mkdir(mode=0o700)
        raw = canonical_json(self.row) + b"\n"
        path = self.spool / self.scope.filename
        path.write_bytes(raw)
        path.chmod(0o600)
        self.completed = {"state": "COMPLETED", "filename": self.scope.filename,
            "written": 1, "enqueued": 1, "written_bytes": len(raw),
            "history_committed": False, "actuation_enabled": False}
        self.preview = preview_spool(self.spool, self.scope, self.completed)
        self.assertEqual(self.preview.status, "PREVIEW")
        self.store = EvidenceStore(self.root / "store")
        result = apply_spool(self.store, self.spool, self.scope, self.completed,
                            expected_spool_sha256=self.preview.spool_sha256)
        self.assertEqual((result.status, result.created), ("IMPORTED", 1))
        self.obs, = (p.stem for p in self.store.observations.glob("obs_*.json"))
        self.ref = verified_ref_from_store(self.store, self.obs)
        proof = verify_selected(self.store.root, self.obs)
        self.assertEqual((proof.status, proof.checkpoint_status),
                         ("CHECKED", "NEW_BASELINE_ONLY"))
        # Separate owner-held expected checkpoint in this quiescent fixture.
        self.checkpoint = proof.checkpoint.sha256
        self.owner = object()
        self.reader = LocalEvidenceReader(self.store.root, owner=self.owner,
                                          clock_ns=lambda: self.now)
        self.addCleanup(self.reader.close, self.owner)
        self.reader.register_evidence(self.owner, canonical_json(self.ref),
            purposes=frozenset({"diagnostics", "cognition"}), retention_seconds=60,
            metadata_consent=True, payload_consent=True)
        self.clock = HostClock("synthetic-host", self.ref["time"]["clock_domain_id"], boot)
        self.temporal = TemporalReview(owner=self.owner, clock=self.clock,
                                       clock_ns=lambda: self.now)
        self.binding = SourceBinding("synthetic-cog", s["robot_id"], s["source_id"],
            s["sensor_id"], s["sensor_frame_id"], s["session_id"])
        self.ro = RILocalOwners()
        self.co = IMUBindingOwners()
        self.consumer = RIReferenceConsumer(
            RIReferenceContract((RI / "contracts/consumer-observation-ref.v0.1-candidate.schema.json").read_bytes()),
            policy=RIHostPolicy(local_alias=self.binding.local_alias,
                allowed_source_id=s["source_id"], allowed_modality="imu",
                allowed_frame_id=s["sensor_frame_id"],
                clock_domain_id=self.ref["time"]["clock_domain_id"], boot_id=boot,
                same_boot_clock_trusted=False, metadata_access=True,
                payload_access=True, consent=True),
            owners=self.ro, clock_ns=lambda: self.now)
        self.addCleanup(self.consumer.close)
        self.binder = SourceOwnedIMUBinder(
            ConsoleImuSchema((CONSOLE / "contracts/console/v1/imu-observation.v0.1.schema.json").read_bytes()),
            self.consumer, policy=SourceBindingPolicy(self.binding, enabled=True),
            owners=self.co, correlator=correlate)
        self.addCleanup(self.binder.close)

    def grant(self, purpose="diagnostics", **kw):
        opts = dict(payload=True, ttl_seconds=30, max_reads=4)
        opts.update(kw)
        return self.reader.grant(self.owner, self.obs, purpose=purpose, **opts)

    def review(self, channel, **kw):
        opts = dict(expected_checkpoint_sha256=self.checkpoint)
        opts.update(kw)
        return review_record(self.reader, self.temporal, self.owner, channel, self.obs, **opts)

    def read_cog(self, channel):
        return self.reader.read(channel, self.obs, purpose="cognition", include_payload=True)

    def bind_checked_fixture(self, view):
        # Test-only orchestration, not an access service. Never map blocked
        # views to AVAILABLE; the owner must authorize each current read.
        self.assertEqual((view.status, view.availability), ("PAYLOAD_RESOLVED", "AVAILABLE"))
        self.assertEqual(view.payload_bytes, canonical_json(self.row))
        self.assertEqual(json.loads(view.reference_json), self.ref)
        return self.binder.bind(self.co.publisher, self.ro.reader,
            reference=json.loads(view.reference_json), sample=self.console,
            stored_payload=view.payload_bytes, availability=view.availability)

    def assert_no_work(self, freshness):
        # Negative conformance only, not a delivery path. Even an accidental
        # direct call with the preserved UNKNOWN freshness must not admit.
        schema = (CORE_B / "contracts/kernel/v0.1.0/schemas/kernel-goal-effect.schema.json").read_bytes()
        host = CoreBAttentionHost(schema, context_supplier=lambda: context_slice(self.binding.local_alias),
                                  binding=self.binding, policy=Limits(enabled=True),
                                  clock=lambda: self.now)
        self.addCleanup(host.close)
        host.set_resources(host.owners.operator, "NORMAL")
        result = host.ingest(self.console, received_ns=self.now, freshness=freshness, consent=True)
        self.assertEqual(result["attention"]["reason_code"], "OBSERVATION_NOT_FRESH")
        self.assertIsNone(result["proposal"])
        view = host.work.inspect()
        self.assertEqual(view["goals"], {})
        self.assertEqual(view["usage"]["idempotency_entries"], 0)
        self.assertEqual(view["usage"]["reserved_slots"], 0)

    def test_owner_review_then_separate_cognition_read_and_existing_association(self):
        gate = self.review(self.grant())
        self.assertEqual((gate.status, gate.receipt_age_state), ("REVIEWED", "UNKNOWN"))
        self.assertFalse(gate.live_delivery)
        self.assertFalse(gate.physical_authorized)
        self.assertEqual(self.reader.stats(self.owner)["payload_releases"], 2)
        view = self.read_cog(self.grant("cognition"))
        association = self.bind_checked_fixture(view)["association"]
        self.assertEqual(association["observation_id"], self.obs)
        self.assertEqual(association["freshness"], "UNKNOWN")
        self.assertEqual(association["origin"], "SYNTHETIC")
        self.assertFalse(association["can_generate_goal"])
        self.assertFalse(association["grants_authority"])
        self.assertFalse(association["may_actuate"])
        self.assertIsNone(association["life_id"])
        self.assertIsNone(association["chronon_id"])
        self.assertEqual(self.reader.stats(self.owner)["payload_releases"], 3)
        self.assert_no_work(association["freshness"])

    def test_diagnostic_channel_is_not_cognition_permission(self):
        ch = self.grant()
        self.assertEqual(self.review(ch).status, "REVIEWED")
        denied = self.read_cog(ch)
        self.assertEqual(denied.availability, "NOT_AUTHORIZED")
        self.assertIsNone(denied.payload_bytes)
        self.assertEqual(self.binder.inspect()["associations"], 0)

    def test_integrity_failure_does_not_enter_association_or_temporal_state(self):
        gate = self.review(self.grant(), expected_checkpoint_sha256="0"*64)
        self.assertEqual(gate.stage, "A05")
        self.assertEqual(gate.status, "BLOCKED")
        self.assertEqual(self.temporal.stats(self.owner)["records"], 0)
        self.assertEqual(self.consumer.inspect()["seen_count"], 0)
        self.assertEqual(self.binder.inspect()["associations"], 0)

    def test_expired_or_revoked_cognition_grant_after_owner_review(self):
        self.assertEqual(self.review(self.grant()).status, "REVIEWED")
        revoked = self.grant("cognition")
        self.reader.revoke(self.owner, revoked)
        expired = self.grant("cognition", ttl_seconds=1)
        self.now += 1_000_000_000
        for ch in (revoked, expired):
            denied = self.read_cog(ch)
            self.assertEqual(denied.availability, "NOT_AUTHORIZED")
            self.assertIsNone(denied.payload_bytes)
        self.assertEqual(self.binder.inspect()["associations"], 0)

    def test_reimport_and_replay_do_not_create_second_association(self):
        diag, cog = self.grant(max_reads=6), self.grant("cognition")
        self.assertEqual(self.review(diag).status, "REVIEWED")
        first = self.bind_checked_fixture(self.read_cog(cog))
        self.assertEqual(first["status"], "ASSOCIATED_SOURCE_CONTENT")
        result = apply_spool(self.store, self.spool, self.scope, self.completed,
                            expected_spool_sha256=self.preview.spool_sha256)
        self.assertEqual((result.created, result.already_present), (0, 1))
        self.now += 100_000_000
        self.assertEqual(self.review(diag, presentation="REIMPORT").status, "DUPLICATE")
        self.assertEqual(self.bind_checked_fixture(self.read_cog(cog)),
                         {"status": "DUPLICATE", "association": None})
        self.assertEqual(self.consumer.inspect()["seen_count"], 1)

    def test_recent_receipt_is_not_live_and_cannot_create_work(self):
        view = self.read_cog(self.grant("cognition"))
        claim = PublisherClockClaim(self.clock, self.scope.source_id, "imu",
                                     self.scope.frame_id, self.scope.session_id)
        result = self.temporal.assess(self.owner, view, presentation="REPLAY", publisher_clock=claim)
        self.assertEqual(result.status, "ASSESSED")
        report = json.loads(result.assessment_json)
        self.assertEqual(report["receipt_age_state"], "RECENT_RECEIPT")
        self.assertFalse(report["live_delivery"])
        self.assertEqual(report["source_measurement_freshness"], "UNKNOWN")
        # Never supply the A06 report as a reference or InputEvent.
        association = self.bind_checked_fixture(view)["association"]
        self.assertEqual(association["freshness"], "UNKNOWN")
        self.assert_no_work(association["freshness"])

    def test_metadata_checked_transition_remains_conflict(self):
        ch = self.grant("cognition", payload=False)
        meta = self.reader.read(ch, self.obs, purpose="cognition")
        self.assertEqual((meta.status, meta.availability), ("REFERENCE_ONLY", "UNKNOWN"))
        self.consumer.accept(self.ro.reader, json.loads(meta.reference_json),
                             evidence_state=meta.availability)
        self.assertEqual(self.review(self.grant()).status, "REVIEWED")
        with self.assertRaisesRegex(SourceBindingError, "RI_REFERENCE_ACCESS_OR_CONFLICT"):
            self.bind_checked_fixture(self.read_cog(self.grant("cognition")))
        self.assertEqual(self.consumer.inspect()["seen_count"], 1)
        self.assertEqual(self.binder.inspect()["associations"], 0)

    def test_live_presentation_is_not_supported_by_owner_review(self):
        result = self.review(self.grant(), presentation="LIVE")
        self.assertEqual((result.status, result.stage), ("BLOCKED", "CONFIGURATION"))
        self.assertEqual(self.temporal.stats(self.owner)["records"], 0)

    def test_current_generalized_exporter_label_still_requires_owner_adoption(self):
        # rgd-imu main reviewed at 50f2337c6514c3dff925bf67c3c51f4ebc7addfc.
        # No relabel or private checkout: verify actual RI source-scope rejection.
        label = GENERALIZED.replace("0.1.0a4", "0.1.0a5")
        with self.assertRaisesRegex(IntakeError, "UNSUPPORTED_PRODUCER_PROFILE"):
            SourceScope(label, self.scope.robot_id, self.scope.sensor_id,
                self.scope.source_id, self.scope.frame_id, self.scope.session_id, self.scope.boot_id)

if __name__ == "__main__":
    unittest.main()
