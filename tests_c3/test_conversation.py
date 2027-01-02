"""Proportionate installed acceptance using the existing C.2 export."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from rgd_cognition.contracts import local_digest
from rgd_cognition.conversation import Conversation, TTL_NS
from rgd_cognition.local_session import LocalSession

EXPORT = Path(os.environ["C2_EXPORT_ROOT"])
ROOTS = json.loads((EXPORT/"roots.json").read_text())


class ConversationTests(unittest.TestCase):
    def runtime(self, name="selected"):
        return LocalSession(profile_root=EXPORT/name, expected_root=ROOTS[name],
                            synthetic=True, disclose_persona=True,
                            disclose_preferences=True, disclose_aspirations=True)

    def verify(self, reply):
        raw = dict(reply)
        sha = raw.pop("reply_sha256")
        self.assertEqual(local_digest(raw), sha)
        for key in ("profile_selection_attested","physical_identity_verified","provider_attempted",
                    "answer_admitted","automatic_readback","work_admitted","may_actuate",
                    "grants_authority","persistent_memory"):
            self.assertIs(reply[key], False)

    def test_selected_profile_followups_and_provenance(self):
        with self.runtime() as runtime:
            chat = Conversation(runtime)
            a, profile = chat.turn("Chi sei?")
            self.assertIn("C2 Research Fixture", a["text"])
            b, _ = chat.turn("E il nome?")
            self.assertIn("C2 Research Fixture", b["text"])
            self.assertEqual(b["resolution"], "CONTEXTUAL")
            self.assertEqual(b["prior_reply_sha256"], a["reply_sha256"])
            c, _ = chat.turn("E le preferenze?")
            self.assertIn("0.75", c["text"])
            self.assertIn("0.65", c["text"])
            d, _ = chat.turn("Come lo sai?")
            self.assertEqual(d["prior_reply_sha256"], c["reply_sha256"])
            self.assertEqual(d["source_refs"], c["source_refs"])
            self.assertEqual(d["source_kind"],"PROFILE")
            e, _ = chat.turn("Grazie")
            f, _ = chat.turn("E le aspirazioni?")
            self.assertIn("A1_FIXTURE_LEARNING", f["text"])
            for reply in (a,b,c,d,e,f):
                self.verify(reply)
                self.assertNotIn("WITHHOLD_PRIVATE_FIXTURE", json.dumps(reply))
            chat.close()
            with self.assertRaises(ValueError):
                chat.turn("E il nome?")

    def test_unselected_and_reset_expiry_isolation(self):
        with self.runtime("unselected") as runtime:
            now = [0]
            chat = Conversation(runtime, clock=lambda:now[0])
            chat.turn("Chi sei?")
            a, _ = chat.turn("E il nome?")
            self.assertIn("non è selezionato", a["text"])
            self.assertNotIn("Unselected synthetic persona", a["text"])
            chat.turn("Descrivi il tuo corpo")
            unsupported, _ = chat.turn("E quelli fissi?")
            self.assertEqual(unsupported["resolution"],"CLARIFICATION")
            chat.reset()
            b, _ = chat.turn("E il nome?")
            self.assertEqual(b["resolution"],"CLARIFICATION")
            chat.turn("Chi sei?")
            now[0] += TTL_NS
            c, _ = chat.turn("E le preferenze?")
            self.assertEqual(c["resolution"],"CLARIFICATION")
            with self.runtime() as other:
                independent = Conversation(other)
                d, _ = independent.turn("E il nome?")
                self.assertEqual(d["resolution"],"CLARIFICATION")
                self.assertNotEqual(c["session_id"],d["session_id"])
                independent.close()
            chat.close()

    def test_source_change_withholds_and_clears(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)/"copy"
            shutil.copytree(EXPORT/"selected",path)
            with LocalSession(profile_root=path,expected_root=ROOTS["selected"],synthetic=True,
                              disclose_persona=True) as runtime:
                chat = Conversation(runtime)
                chat.turn("Chi sei?")
                with (path/"spec/02_operation/social_identity.jsonc").open("ab") as stream:
                    stream.write(b"\n ")
                with self.assertRaises(ValueError):
                    chat.turn("E il nome?")
                self.assertTrue(runtime.closed)
                self.assertIsNone(chat._focus)
                chat.close()

    def test_installed_cli_and_no_provider_or_profile_leak(self):
        cmd = [sys.executable,"-I","-m","rgd_cognition","converse",
               "--context-profile-root",str(EXPORT/"unselected"),
               "--context-source-root",ROOTS["unselected"],
               "--disclose-persona","--disclose-preferences","--diagnostics"]
        out = subprocess.run(cmd,input="Chi sei?\nE le preferenze?\nCome lo sai?\n/reset\nE il nome?\n/exit\n",
                             capture_output=True,text=True,check=True,timeout=60)
        rows = [json.loads(line) for line in out.stdout.splitlines() if line.startswith('{"conversation":')]
        self.assertEqual(len(rows),4)
        for row in rows:
            self.verify(row["conversation"])
        self.assertEqual(rows[1]["conversation"]["resolution"],"CONTEXTUAL")
        self.assertIn("0.75",rows[1]["conversation"]["text"])
        self.assertEqual(rows[2]["conversation"]["resolution"],"SOURCE_EXPLANATION")
        self.assertEqual(rows[3]["conversation"]["resolution"],"CLARIFICATION")
        self.assertNotIn("Unselected synthetic persona",out.stdout)


if __name__=="__main__":
    unittest.main()
