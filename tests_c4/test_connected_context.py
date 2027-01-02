"""Actual RI producer and reader in a disposable owner-side environment."""
from pathlib import Path
import hashlib
import json
import os
import tempfile
import unittest
from unittest.mock import patch

from reality_ingress.evidence import EvidenceStore
from reality_ingress.consumer_ref import verified_ref_from_store
from reality_ingress.evidence_access import LocalEvidenceReader
from reality_ingress.generic import canonical_json
from reality_ingress.timebase import receive_stamp

from rgd_cognition.connected_context import ConnectedContext, RIMetadataView
from rgd_cognition.conversation import Conversation
from rgd_cognition.contracts import local_digest
from rgd_cognition.local_session import LocalSession
from rgd_cognition.ri_observation_ref import (
    RIReferenceContract, RIHostPolicy, RILocalOwners, RIReferenceConsumer,
)

ROOT = Path(os.environ["RI_C4_CHECKOUT"])
EXPORT = Path(os.environ["C2_EXPORT_ROOT"])
ROOTS = json.loads((EXPORT/"roots.json").read_text())


class ContextTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.store = EvidenceStore(Path(self.temp.name)/"store")
        env = self.store.record(
            data=b"synthetic-camera-frame-contents", source_id="source.synthetic.camera",
            modality="rgb", reference_frame_id="frame.camera.synthetic", sequence=7,
            timestamp=receive_stamp(), media_type="image/jpeg",
            representation={"kind_str":"reencoded_jpeg_synthetic"})
        self.ref = verified_ref_from_store(self.store, env["observation_id_str"])
        self.obs = self.ref["observation_id"]
        self.owner, self.now = object(), 1_000_000_000
        self.reader = LocalEvidenceReader(self.store.root, owner=self.owner, clock_ns=lambda:self.now)
        self.addCleanup(self.reader.close, self.owner)
        self.reader.register_evidence(self.owner, canonical_json(self.ref),
            purposes=frozenset({"cognition","diagnostics"}), retention_seconds=60,
            metadata_consent=True, payload_consent=False)
        self.owners = RILocalOwners()
        policy = RIHostPolicy(local_alias="lab-robot", allowed_source_id="source.synthetic.camera",
            allowed_modality="rgb", allowed_frame_id="frame.camera.synthetic",
            clock_domain_id=self.ref["time"]["clock_domain_id"], metadata_access=True,
            consent=True, payload_access=False, same_boot_clock_trusted=False)
        schema = (ROOT/"contracts/consumer-observation-ref.v0.1-candidate.schema.json").read_bytes()
        reader_source = (ROOT/"src/reality_ingress/evidence_access.py").read_bytes()
        self.assertEqual(hashlib.sha1(b"blob "+str(len(reader_source)).encode()+b"\0"+reader_source).hexdigest(),
                         "42cf218b38b49083e2201e10fa2f33bba94ed6df")
        self.consumer = RIReferenceConsumer(RIReferenceContract(schema), policy=policy, owners=self.owners)
        self.addCleanup(self.consumer.close)

    def runtime(self):
        return LocalSession(profile_root=EXPORT/"unselected", expected_root=ROOTS["unselected"],
                            synthetic=True, disclose_preferences=True)

    def view(self, channel):
        return RIMetadataView(reader=self.reader.read, grant=channel, observation_id=self.obs,
                              consumer=self.consumer, reader_channel=self.owners.reader)

    def grant(self, purpose="cognition", ttl=30):
        return self.reader.grant(self.owner,self.obs,purpose=purpose,ttl_seconds=ttl,
                                 payload=False,max_reads=4)

    def verify(self, reply, report):
        for data, key in ((reply,"reply_sha256"),(report,"report_sha256")):
            raw = dict(data)
            self.assertEqual(raw.pop(key),local_digest(raw))
            for flag in ("provider_attempted","profile_selection_attested","physical_identity_verified",
                         "answer_admitted","automatic_readback","work_admitted","may_actuate","grants_authority"):
                self.assertIs(data[flag],False)
        self.assertEqual(reply["evidence_sha256"],report["report_sha256"])
        self.assertNotIn(self.obs,json.dumps(report))
        self.assertNotIn(self.ref["payload_sha256_hex"],json.dumps(report))

    def test_owner_metadata_and_inert_duplicate_then_revocation(self):
        grant = self.grant()
        with self.runtime() as runtime:
            chat = Conversation(runtime,connected=ConnectedContext(runtime,ri=self.view(grant)))
            with patch.object(self.reader,"_read_at",wraps=self.reader._read_at) as io:
                _, status = chat.turn("Quali moduli sono collegati?")
                self.assertEqual(status["sections"]["reality_ingress"]["state"],"OWNER_LOCAL_READER_CONFIGURED")
                self.assertEqual(io.call_count,0)
                chat.turn("Chi sei?")
                reply, report = chat.turn("Hai un riferimento di osservazione?")
                self.verify(reply,report)
                self.assertEqual(report["sections"]["reality_ingress"]["state"],"REFERENCE_ONLY")
                self.assertEqual(io.call_count,1)
                self.assertEqual(io.call_args.args[0],self.store.observations)
                self.assertIs(report["current_observation"],False)
                why,_ = chat.turn("Come lo sai?")
                self.assertEqual(why["resolution"],"CLARIFICATION")
                self.assertEqual(io.call_count,1)
                _, duplicate = chat.turn("Hai un riferimento di osservazione?")
                self.assertEqual(duplicate["sections"]["reality_ingress"]["state"],"DUPLICATE_INERT")
                self.assertEqual(io.call_count,2)
            self.reader.revoke(self.owner,grant)
            with patch.object(self.reader,"_read_at",side_effect=AssertionError("revoked IO")):
                _, denied = chat.turn("Hai un riferimento di osservazione?")
                self.assertEqual(denied["sections"]["reality_ingress"],{"state":"NOT_AUTHORIZED"})
            chat.close()

    def test_wrong_purpose_and_expiry_no_read(self):
        with self.runtime() as runtime:
            for channel in (self.grant("diagnostics"),self.grant(ttl=1)):
                chat = Conversation(runtime,connected=ConnectedContext(runtime,ri=self.view(channel)))
                self.now += 1_000_000_000
                with patch.object(self.reader,"_read_at",side_effect=AssertionError("denied IO")):
                    _, report = chat.turn("Hai un riferimento di osservazione?")
                self.assertEqual(report["sections"]["reality_ingress"],{"state":"NOT_AUTHORIZED"})
                chat.close()

    def test_default_and_unconnected_domains_no_provider(self):
        with self.runtime() as runtime:
            def forbidden(*args):
                raise AssertionError("owner question must not reach provider")
            chat = Conversation(runtime,route=forbidden,binding={},source_check=forbidden)
            for question in ("Quali moduli sono collegati?","Hai un riferimento di osservazione?",
                             "Quali moduli sono installati?","Hai un tempo qualificato?",
                             "Conosci la tua postura attuale?","Hai memoria delle tue esperienze?",
                             "Cosa hai imparato dalle esperienze?","Il tuo profilo è attivo?"):
                reply, report = chat.turn(question)
                self.verify(reply,report)
                self.assertEqual(reply["route"],"CONNECTED")
                self.assertFalse(report["current_observation"])
            chat.close()


if __name__=="__main__":
    unittest.main()
