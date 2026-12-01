"""Offline checks for the lab projection; real provider tested separately."""
from copy import deepcopy
import json
import os
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tools/provider_lab"))
from fixture_eval import make_fixture, prompt_for, assess, CASES
from rgd_cognition.contracts import decode, encode
from rgd_cognition.inference_fixture import InferenceError

class ProviderLabTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.p = {c:make_fixture(os.environ["RGD_CORE_CHECKOUT"],
                               os.environ["CORE_B_CHECKOUT"],c) for c in CASES}

    def choice(self, kind="CALIBRATION_UNRESOLVED", indices=None):
        return {"code":"ANALYSIS_COMPLETE","findings":[{"code":kind,
            "indices":[0,1,2] if indices is None else indices}],
            "missing_evidence":["CALIBRATION","FRAME_TRANSFORM"]}

    def test_exact_c1_cases_and_minimal_prompt(self):
        for case,p in self.p.items():
            r=decode(p.request_bytes)
            prompt=prompt_for(p)
            self.assertIn(r["cue_reason"],prompt)
            self.assertNotIn(r["ticket_digest"],prompt)
            self.assertNotIn(r["request_id"],prompt)
            for x in r["evidence"]:
                self.assertNotIn(x["evidence_ref"],prompt)
            self.assertNotIn("host_monotonic_ns",prompt)

    def test_model_choice_maps_to_original_refs_without_authority(self):
        p=self.p["LOW_RATE"]
        a=assess(p,encode(self.choice()).decode(),elapsed_ns=1)
        self.assertTrue(a["contract_valid"])
        self.assertTrue(a["expected_finding_present"])
        self.assertTrue(a["uncertainty_explicit"])
        self.assertTrue(a["work_session_closed"])
        self.assertFalse(a["may_disclose"])

    def test_rotation_requires_correct_cue_and_all_indices(self):
        c=self.choice("POSSIBLE_SENSOR_AXIS_ROTATION")
        with self.assertRaises(InferenceError):
            assess(self.p["LOW_RATE"],encode(c).decode(),elapsed_ns=1)
        self.assertTrue(assess(self.p["SUSTAINED_RATE"],encode(c).decode(),elapsed_ns=1)["expected_finding_present"])
        c["findings"][0]["indices"]=[0]
        with self.assertRaises(InferenceError):
            assess(self.p["SUSTAINED_RATE"],encode(c).decode(),elapsed_ns=1)

    def test_no_repair_or_invalid_indices(self):
        for indices in ([True],[3],[0,0],[-1],[]):
            with self.assertRaises(InferenceError):
                assess(self.p["LOW_RATE"],encode(self.choice(indices=indices)).decode(),elapsed_ns=1)
        c=self.choice(); c["tool"]="execute"
        with self.assertRaises(InferenceError):
            assess(self.p["LOW_RATE"],encode(c).decode(),elapsed_ns=1)

    def test_contract_success_not_budget_or_accuracy_success(self):
        p=self.p["LOW_RATE"]
        a=assess(p,encode(self.choice()).decode(),elapsed_ns=p.expires_ns-p.prepared_ns)
        self.assertTrue(a["contract_valid"])
        self.assertFalse(a["within_fixture_wall_cap"])
        c={"code":"ABSTAIN","findings":[],"missing_evidence":[]}
        a=assess(p,encode(c).decode(),elapsed_ns=1)
        self.assertTrue(a["contract_valid"])
        self.assertFalse(a["expected_finding_present"])

    def test_locked_two_distinct_official_model_artifacts(self):
        lock=json.loads((Path(__file__).resolve().parents[1]/"tools/provider_lab/model-lock.json").read_text())
        self.assertEqual(len(lock["models"]),2)
        self.assertEqual(len({m["sha256"] for m in lock["models"]}),2)
        for m in lock["models"]:
            self.assertRegex(m["sha256"],r"^[0-9a-f]{64}$")
            self.assertRegex(m["revision"],r"^[0-9a-f]{40}$")
            self.assertEqual(m["license"],"Apache-2.0")
            self.assertEqual(m["quantization"],"Q4_K_M")

if __name__=="__main__":
    unittest.main()
