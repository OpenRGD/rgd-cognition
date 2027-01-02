"""Installed COG, actual Core reader, separate actual Manager owner/client."""
from dataclasses import replace
import hashlib
import json
import os
from pathlib import Path
import select
import signal
import subprocess
import sys
import tempfile
import unittest

from rgd_cognition.connected_context import ConnectedContext
from rgd_cognition.conversation import Conversation
from rgd_cognition.contracts import local_digest
from rgd_cognition.local_session import LocalSession
from rgd_cognition.owner_context import ActiveProfileReview, ModuleStatusReview

CORE = Path(os.environ["C42_CORE_CHECKOUT"])
ACTIVE = CORE/"contracts/identity/active-profile/v0.1.0"
for path, expected in ((ACTIVE/"active_profile.py","434a54756421519e7f1a8169e809b83a57dc0922"),
                       (CORE/"contracts/source-assessment/v0.1.0/assessment.py","5643a773b350b8c7c7bc27ee3208ae370032e163")):
    raw = path.read_bytes()
    if hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest() != expected:
        raise ValueError("C42_CORE_BLOB_MISMATCH")
sys.path.insert(0,str(ACTIVE))
sys.path.insert(0,str(CORE/"contracts/identity/v0.1.0"))
from active_profile import ActiveReader, Selection
from validate import validate

EXPORT = Path(os.environ["C2_EXPORT_ROOT"])
ROOTS = json.loads((EXPORT/"roots.json").read_text())
MANAGER = os.environ["C42_MANAGER_PY"]
FIXTURE = os.environ["C42_MANAGER_FIXTURE"]
ENV = {**os.environ,"PYTHONPATH":os.environ["C42_MANAGER_PATH"],"PYTHONDONTWRITEBYTECODE":"1"}
ENV.pop("OPENAI_API_KEY",None)


class OwnerContextTests(unittest.TestCase):
    def runtime(self, name="unselected", **kwargs):
        return LocalSession(profile_root=EXPORT/name, expected_root=ROOTS[name], synthetic=True, **kwargs)

    def selection(self, name, **flags):
        root = ROOTS[name]
        record = validate(dict(schema_version="openrgd_identity_v0.1-candidate",
                   record_type="RuntimeInstance",grants_authority=False,scope="SESSION_SCOPED",
                   agent_id="fixture:agent",issuer_ref="fixture:owner",proof_refs=[],
                   transition="INITIALIZE",predecessor_runtime_ref=None,checkpoint_ref=None,
                   life_id=None,life_binding_ref=None,life_activation_epoch=None,
                   source_root=root,boot_id="fixture:boot",session_id="fixture:session",
                   runtime_instance_id="fixture:runtime",record_id="fixture:record",
                   model_revision="model:1",policy_revision="policy:1"))
        row = Selection.from_verified_runtime(record,instance_id="fixture:instance",
                 revision="selection-1",generation=1,source_ref="immutable-fixture",
                 expected_root=root,valid_from_ns=0,expires_ns=100,**flags)
        state = {"rows":(row,),"now":1,"reads":0,"switch":None}
        def read(scope):
            state["reads"] += 1
            if state["switch"] == state["reads"]:
                state["rows"] = (replace(row,generation=2,revision="selection-2"),)
            return state["rows"]
        reader = ActiveReader(row.scope,read,lambda ref:EXPORT/name,lambda:state["now"])
        return reader,row,state

    def verify(self, reply, evidence):
        for data, key in ((reply,"reply_sha256"),(evidence,"report_sha256")):
            raw = dict(data)
            self.assertEqual(raw.pop(key),local_digest(raw))
            for flag in ("provider_attempted","profile_selection_attested","physical_identity_verified",
                         "answer_admitted","automatic_readback","work_admitted","may_actuate","grants_authority"):
                self.assertIs(data[flag],False)
        self.assertEqual(reply["evidence_sha256"],evidence["report_sha256"])

    def test_exact_core_selection_and_identical_byte_reselection(self):
        reader,row,state = self.selection("unselected")
        with self.runtime(disclose_persona=True,disclose_preferences=True) as runtime:
            chat = Conversation(runtime,connected=ConnectedContext(runtime,active_profile=ActiveProfileReview(runtime,reader)))
            reply, report = chat.turn("Il tuo profilo è attivo?")
            self.verify(reply,report)
            core = report["sections"]["core"]
            self.assertEqual((core["state"],core["source_root"],core["selection_generation"]),
                             ("OWNER_LOCAL_SELECTION_MATCHED",ROOTS["unselected"],1))
            self.assertEqual(core["selected_module_count"],30)
            self.assertFalse(core["active_deployment_attested"])
            self.assertNotIn("fixture:instance",json.dumps(report))
            chat.turn("Chi sei?")
            # Identical bytes, a different owner generation: fail before
            # releasing a new reply or inheriting C.3 context.
            state["rows"] = (replace(row,generation=2,revision="selection-2"),)
            with self.assertRaisesRegex(ValueError,"ACTIVE_PROFILE_REVIEW_WITHHELD"):
                chat.turn("E il nome?")
            self.assertTrue(runtime.closed)
            self.assertTrue(chat.closed)
            self.assertIsNone(chat._focus)

    def test_core_release_fence_and_owner_disclosure(self):
        reader,row,state = self.selection("unselected")
        # begin() reads twice; switch in the final owner recheck.
        state["switch"] = 3
        with self.runtime() as runtime:
            chat = Conversation(runtime,connected=ConnectedContext(runtime,active_profile=ActiveProfileReview(runtime,reader)))
            with self.assertRaisesRegex(ValueError,"ACTIVE_PROFILE_REVIEW_WITHHELD"):
                chat.turn("Il tuo profilo è attivo?")
            self.assertTrue(runtime.closed)
            self.assertEqual(state["reads"],3)
        reader,row,state = self.selection("selected")
        with self.runtime("selected",disclose_persona=True) as runtime:
            chat = Conversation(runtime,connected=ConnectedContext(runtime,active_profile=ActiveProfileReview(runtime,reader)))
            with self.assertRaisesRegex(ValueError,"ACTIVE_PROFILE_REVIEW_WITHHELD"):
                chat.turn("Chi sei?")
            self.assertTrue(runtime.closed)
        reader,row,state = self.selection("unselected")
        state["rows"] = ()
        with self.runtime() as runtime:
            chat = Conversation(runtime,connected=ConnectedContext(runtime,active_profile=ActiveProfileReview(runtime,reader)))
            with self.assertRaisesRegex(ValueError,"ACTIVE_PROFILE_REVIEW_WITHHELD"):
                chat.turn("Il tuo profilo è attivo?")
            self.assertTrue(runtime.closed)

    def start_manager(self, root, mode):
        sock = root/"manager.sock"
        proc = subprocess.Popen([MANAGER,"-B",FIXTURE,str(root),str(sock),mode],
                                env=ENV,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
        self.addCleanup(self.stop_manager,proc)
        self.assertTrue(select.select([proc.stdout],[],[],12)[0],"Manager fixture startup timeout")
        line = proc.stdout.readline()
        if not line:
            proc.wait(timeout=5)
            self.fail("Manager fixture failed to start: "+proc.stderr.read()[-2000:])
        return proc,sock,json.loads(line)

    @staticmethod
    def stop_manager(proc):
        if proc.poll() is None:
            proc.send_signal(signal.SIGINT)
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=5)
        proc.stdout.close()
        proc.stderr.close()

    def test_actual_manager_passive_status_and_restart_withdrawal(self):
        # The stock validated client runs in the separate Manager environment.
        # No request methods, destinations or release keys come from chat text.
        with tempfile.TemporaryDirectory(prefix="c42-") as temp, self.runtime() as runtime:
            root = Path(temp)
            prefix = root/"source"
            prefix.mkdir(mode=0o700)
            proc,sock,meta = self.start_manager(prefix,"source_only")
            calls = []
            def read(mid,version):
                calls.append((mid,version))
                result = subprocess.run([MANAGER,"-B","-m","rgd_module_manager.consumer_cli",
                     "--socket",str(sock),"lifecycle",mid,version],env=ENV,
                     capture_output=True,text=True,timeout=10)
                if result.returncode != 0:
                    raise ValueError("OWNER_CLIENT_REJECTED")
                return json.loads(result.stdout)
            owner = ModuleStatusReview(read_status=read,**meta)
            chat = Conversation(runtime,connected=ConnectedContext(runtime,manager=owner))
            _, status = chat.turn("Quali moduli sono collegati?")
            self.assertEqual(status["sections"]["manager"]["state"],"OWNER_LOCAL_READER_CONFIGURED")
            self.assertFalse(calls)
            reply,report = chat.turn("Quali moduli sono installati?")
            self.verify(reply,report)
            info = report["sections"]["manager"]
            self.assertEqual((info["state"],info["installation"],info["integrity"]),
                             ("OWNER_LOCAL_STATUS","source_only","verified_local"))
            self.assertEqual((info["execution"],info["health"],info["availability"],info["authorization"]),
                             ("unknown","unknown","UNKNOWN","NOT_ATTESTED"))
            self.assertEqual(info["installation_receipt"],"NOT_ATTESTED")
            self.assertEqual(len(calls),1)
            self.assertNotIn(meta["service_instance_id"],json.dumps(report))
            self.stop_manager(proc)
            proc2,sock2,meta2 = self.start_manager(prefix,"restart")
            self.assertEqual(sock2,sock)
            self.assertNotEqual(meta2["service_instance_id"],meta["service_instance_id"])
            _,lost = chat.turn("Quali moduli sono disponibili?")
            self.assertEqual(lost["sections"]["manager"],{"state":"OWNER_LOCAL_READER_WITHDRAWN"})
            self.assertEqual(len(calls),2)
            _,again = chat.turn("Quali operazioni sono autorizzate?")
            self.assertEqual(again["sections"]["manager"],{"state":"OWNER_LOCAL_READER_WITHDRAWN"})
            self.assertEqual(len(calls),2) # no automatic retry/rebind
            chat.close()
            self.stop_manager(proc2)


if __name__ == "__main__":
    unittest.main()
