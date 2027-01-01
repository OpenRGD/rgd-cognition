"""Installed C.2 acceptance against real Core and real Profile export fixtures."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest

from openrgd.core import canonical
from rgd_cognition.contracts import local_digest
from rgd_cognition.local_session import LocalSession
from cog_interactive_playground import local_or_knowledge

EXPORT = Path(os.environ["C2_EXPORT_ROOT"])
ROOTS = json.loads((EXPORT / "roots.json").read_text())
REFERENCE = Path(os.environ["C2_CORE_CHECKOUT"])
REFERENCE_ROOT = "sha256:c049dc3fb91c19e668ef0d35b9b40d9052caf1a458b1a108d58b1896189dd5f9"


class ProfileAwareness(unittest.TestCase):
    def session(self, name, **kwargs):
        return LocalSession(profile_root=EXPORT / name, expected_root=ROOTS[name], synthetic=True, **kwargs)

    def verify_local(self, report):
        raw = dict(report)
        actual = raw.pop("report_sha256")
        self.assertEqual(local_digest(raw), actual)
        for key in ("profile_selection_attested", "physical_identity_verified", "provider_attempted",
                    "answer_admitted", "work_admitted", "may_actuate", "grants_authority"):
            self.assertIs(report[key], False)
        self.assertEqual(report["identity_status"], "UNBOUND")

    def test_reference_and_real_unselected_export(self):
        for path, root in ((REFERENCE, REFERENCE_ROOT), (EXPORT / "unselected", ROOTS["unselected"])):
            with LocalSession(profile_root=path, expected_root=root, synthetic=True,
                              disclose_persona=True, disclose_aspirations=True, disclose_preferences=True) as host:
                report = host.self_knowledge()
                self.verify_local(report)
                self.assertEqual(report["source_root"], root)
                self.assertEqual(report["sections"]["kernel"]["fields"]["selected_module_count"], 30)
                for key in ("persona", "aspirations"):
                    self.assertEqual(report["sections"][key]["state"], "UNSELECTED")
                    self.assertNotIn("fields", report["sections"][key])
                self.assertNotIn("BHL-A", json.dumps(report))
                self.assertNotIn("Unselected synthetic persona", json.dumps(report))
                self.assertNotIn("sections", host.host.context)  # closed COG slice unchanged
                if path == EXPORT / "unselected":
                    self.assertEqual(report["sections"]["orchestra"]["fields"]["soft_weights"],
                                     {"task_success_weight_float": 0.75, "divergent_thinking_weight_float": 0.65})

    def test_explicit_selected_disclosure_and_same_cli_route(self):
        with self.session("selected") as host:
            report = host.self_knowledge()
            for key in ("persona", "aspirations"):
                self.assertEqual(report["sections"][key]["state"], "WITHHELD")
                self.assertNotIn("fields", report["sections"][key])
            self.assertEqual(report["sections"]["orchestra"]["fields"]["weights_state"], "WITHHELD")
        with self.session("selected", disclose_persona=True, disclose_aspirations=True, disclose_preferences=True) as host:
            def forbidden(*args, **kwargs):
                raise AssertionError("C2_LOCAL_ROUTE_MUST_NOT_RETRIEVE_OR_SEND")
            session = SimpleNamespace(language="it", turn=forbidden)
            for question, topic in (("Chi sei?", "identity"), ("Cosa sai fare?", "capabilities"),
                                    ("Quali sono le tue preferenze?", "preferences"),
                                    ("Quali sono le tue aspirazioni?", "aspirations")):
                kind, report = local_or_knowledge(host, session, question, forbidden, forbidden)
                self.assertEqual(kind, "PROFILE")
                self.assertEqual(report["topic"], topic)
                self.verify_local(report)
            report = host.self_knowledge()
            sections = report["sections"]
            self.assertEqual(sections["kernel"]["fields"]["selected_module_count"], 32)
            self.assertEqual(sections["persona"]["fields"]["public_name_str"], "C2 Research Fixture")
            self.assertEqual(sections["aspirations"]["fields"]["declared_aspiration_ids"], ["A1_FIXTURE_LEARNING"])
            self.assertEqual(sections["orchestra"]["fields"]["runtime_mode"], "UNKNOWN")
            self.assertNotIn("WITHHOLD_PRIVATE_FIXTURE", json.dumps(report))
            self.assertNotIn("current_progress_pct_float", json.dumps(report))
            self.assertEqual(report["context_revision"], host.host.context["context_revision"])
            for name in ("persona", "aspirations", "body", "alignment", "orchestra", "capabilities"):
                if sections[name]["state"] == "DISCLOSED":
                    self.assertRegex(sections[name]["source_sha256"], r"^sha256:[a-f0-9]{64}$")
            self.verify_local(report)

    def test_source_change_withholds_old_knowledge(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "copy"
            shutil.copytree(EXPORT / "selected", path)
            with LocalSession(profile_root=path, expected_root=ROOTS["selected"], disclose_persona=True, synthetic=True) as host:
                self.assertEqual(host.self_knowledge("name")["sections"]["persona"]["state"], "DISCLOSED")
                with (path / "spec/02_operation/social_identity.jsonc").open("ab") as stream:
                    stream.write(b"\n ")
                with self.assertRaises(ValueError):
                    host.self_knowledge("name")
                self.assertTrue(host.closed)
                self.assertIsNone(host.resolver.read_awareness())

    def test_missing_and_unsupported_are_not_zero(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "copy"
            shutil.copytree(EXPORT / "unselected", path)
            for name in ("02_operation/social_identity.jsonc", "04_volition/aspirations.jsonc"):
                (path / "spec" / name).unlink()
            (path / "spec/01_foundation/description.jsonc").write_text('{"legacy_geometry": {}}')
            root = canonical.update_manifest_integrity(path / "spec").computed
            with LocalSession(profile_root=path, expected_root=root, synthetic=True, disclose_persona=True,
                              disclose_aspirations=True) as host:
                report = host.self_knowledge()
                self.assertEqual(report["sections"]["persona"]["state"], "ABSENT")
                self.assertEqual(report["sections"]["aspirations"]["state"], "ABSENT")
                self.assertEqual(report["sections"]["body"]["state"], "UNSUPPORTED")
                self.assertNotIn("fields", report["sections"]["body"])

    def test_installed_cli_and_unbound_compatibility(self):
        with LocalSession(synthetic=True) as host:
            self.assertIsNone(host.profile_question("Chi sei?"))
            self.assertEqual(host.baseline("Chi sei?")["proposal"]["response_code"], "IDENTITY_UNBOUND")
            self.assertIsNone(host.profile_question("Quante articolazioni hai?"))
            self.assertEqual(host.profile_question("Come ti chiami?")["sections"], {})
        cmd = [sys.executable, "-I", "-m", "rgd_cognition", "self-knowledge",
               "--context-profile-root", str(EXPORT / "selected"),
               "--context-source-root", ROOTS["selected"], "--disclose-persona", "--topic", "identity", "--json"]
        report = json.loads(subprocess.check_output(cmd, text=True, timeout=60))
        self.assertEqual(report["sections"]["persona"]["fields"]["public_name_str"], "C2 Research Fixture")
        self.verify_local(report)


if __name__ == "__main__":
    unittest.main()
