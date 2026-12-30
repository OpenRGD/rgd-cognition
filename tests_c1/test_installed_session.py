import json
import os
from pathlib import Path
import subprocess
import sys
import unittest

import rgd_cognition
from rgd_cognition.local_session import LocalSession


class InstalledSession(unittest.TestCase):
    def test_installed_module_origin_and_schema(self):
        path = Path(rgd_cognition.__file__).resolve()
        self.assertIn(Path(sys.prefix).resolve(), path.parents)
        checkout = Path(os.environ["C1_CHECKOUT"]).resolve()
        self.assertNotIn(checkout, path.parents)
        self.assertEqual(len(list((path.parent/"schemas").glob("*.json"))), 7)
        import cog_interactive_playground, cog_benchmark_runner_r1, cog_model_assisted_intent
        for module in (cog_interactive_playground, cog_benchmark_runner_r1, cog_model_assisted_intent):
            self.assertIn(Path(sys.prefix).resolve(), Path(module.__file__).resolve().parents)

    def test_actual_local_session(self):
        with LocalSession(synthetic=True) as session:
            status = session.status()
            self.assertEqual(status["identity_status"],"UNBOUND")
            self.assertFalse(status["profile_selection_attested"])
            self.assertFalse(status["may_actuate"])
            self.assertEqual(session.baseline("chi sei?")["proposal"]["response_code"],"IDENTITY_UNBOUND")
            self.assertEqual(session.baseline("cosa ricordi?")["proposal"]["response_code"],"MEMORY_UNAVAILABLE")
            self.assertIsNone(session.baseline("Quante articolazioni hai?"))
        self.assertTrue(session.closed)
        with self.assertRaises(ValueError):
            session.status()

    def test_cli_and_invalid_context(self):
        with self.assertRaises(ValueError):
            LocalSession(profile_root="/unverified")
        cmd=[sys.executable,"-m","rgd_cognition"]
        report=json.loads(subprocess.check_output(cmd+["status"],text=True,timeout=30))
        self.assertEqual(report["reference_status"],"NONE")
        self.assertFalse(report["provider_enabled_by_status"])
        replay=json.loads(subprocess.check_output(cmd+["demo","--events","4"],text=True,timeout=30))
        self.assertEqual(replay["health"]["counters"]["processed"],4)
        subprocess.run(cmd+["knowledge","--help"],check=True,capture_output=True,timeout=30)


if __name__=="__main__":
    unittest.main()
