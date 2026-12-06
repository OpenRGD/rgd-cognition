"""Real process-limit/cleanup tests and bounded recovery fault fixtures."""
from copy import deepcopy
import json
from pathlib import Path
import resource
import signal
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tools/provider_lab"))
import recovery_evidence as e
import diagnostic_native as d


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def row(self, case, rep):
        return {"case":case,"repetition":rep,"prompt_sha256":e.PROMPTS[case],
                "prompt_tokens":323,"tokens_evaluated":323,"generated_tokens":82,
                "model_output":"synthetic fixture","model_output_sha256":e.sha(b"synthetic fixture"),
                "wall_ms":1200.0,"prompt_ms":600.0,"decode_ms":600.0,
                "decode_tokens_per_second":8.0,
                "assessment":{"contract_valid":False,"may_disclose":False,"within_fixture_wall_cap":False},
                "case_pass":False}

    def historical(self):
        rows = [{"model":m,"run":self.row(c,r)} for m in ("qwen25-05b",e.MODEL)
                for r in range(2) for c in e.CASES][:7]
        report = {"profile":"N150_HOST","build":{"source_commits":{"cog":e.ORIGINAL_HEAD}},
                  "execution_pass":False,"failure_type":"TimeoutError","fixture_only":True,
                  "work_dispatched":False,"may_disclose":False,"may_actuate":False,
                  "deployment_authorized":False,"models":[{"model":{"id":"qwen25-05b"},
                  "provider_reaped":True,"runs":[x["run"] for x in rows[:4]]}]}
        raw = e.encode(report)
        def log(seq):
            return b"\n".join(json.dumps(x).encode() for x in seq)+b"\nTimeoutError: LOCAL_REQUEST_DEADLINE\n"
        return raw, rows, log

    def test_historical_recovery_preserves_seven_and_missing_eighth(self):
        raw, rows, log = self.historical()
        recovered=e.recover_original(raw,log(rows),expected_report_sha=e.sha(raw),expected_rows_sha=e.sha(e.encode(rows)))
        self.assertEqual((recovered["persisted_rows"],recovered["recovered_log_rows"]), (4,3))
        self.assertEqual(recovered["missing"]["case"],"SUSTAINED_RATE")
        self.assertFalse(recovered["original_execution_pass"])
        self.assertEqual(recovered["rows"][-1]["evidence_origin"],"LOG_ONLY")

    def test_historical_hash_and_conflicting_rows_fail(self):
        raw, rows, log=self.historical()
        with self.assertRaisesRegex(ValueError,"ORIGINAL_REPORT_HASH_MISMATCH"):
            e.recover_original(raw,log(rows))
        changed=deepcopy(rows)
        changed[0]["run"]["wall_ms"]+=1
        with self.assertRaisesRegex(ValueError,"ORIGINAL_REPORT_LOG_CONFLICT"):
            e.recover_original(raw,log(changed),expected_report_sha=e.sha(raw),expected_rows_sha=e.sha(e.encode(rows)))
        changed=deepcopy(rows)
        changed[-1]["run"]["model_output"]="tampered"
        with self.assertRaisesRegex(ValueError,"OUTPUT_HASH_MISMATCH"):
            e.recover_original(raw,log(changed),expected_report_sha=e.sha(raw),expected_rows_sha=e.sha(e.encode(rows)))

    def test_log_only_row_commitment_refuses_rehashed_changed_observation(self):
        raw, rows, log=self.historical()
        changed=deepcopy(rows)
        changed[-1]["run"]["wall_ms"]+=1
        with self.assertRaisesRegex(ValueError,"ORIGINAL_ROWS_COMMITMENT_MISMATCH"):
            e.recover_original(raw,log(changed),expected_report_sha=e.sha(raw),
                               expected_rows_sha=e.sha(e.encode(rows)))

    def test_missing_duplicate_or_reordered_rows_refused(self):
        raw, rows, log=self.historical()
        for bad in (rows[:-1],rows+[rows[-1]],rows[:5]+[rows[4],rows[6]],
                    list(reversed(rows))):
            with self.subTest(count=len(bad)),self.assertRaises(ValueError):
                e.recover_original(raw,log(bad),expected_report_sha=e.sha(raw),expected_rows_sha=e.sha(e.encode(rows)))

    def test_journal_is_exclusive_and_checkpoints_before_close(self):
        p=self.root/"events.jsonl"
        j=e.Journal(p);self.addCleanup(j.close)
        j.emit("TRIAL_START",{"plan":e.PLAN})
        events,torn=e.read_journal(p)
        self.assertEqual(len(events),1)
        self.assertFalse(torn)
        self.assertFalse(e.summarize(events)["execution_pass"])
        with self.assertRaises(FileExistsError):e.Journal(p)

    def test_torn_tail_and_modified_complete_record(self):
        p=self.root/"events.jsonl"
        j=e.Journal(p);j.emit("TRIAL_START",{"plan":e.PLAN});j.close()
        good=p.read_bytes()
        p.write_bytes(good+b'{"partial":')
        events,torn=e.read_journal(p)
        self.assertTrue(torn)
        self.assertEqual(len(events),1)
        self.assertFalse(e.summarize(events,torn)["execution_pass"])
        p.write_bytes(good.replace(b"TWO_FRESH",b"BAD_FRESH"))
        with self.assertRaisesRegex(ValueError,"JOURNAL_DIGEST_MISMATCH"):
            e.read_journal(p)

    def test_complete_plan_requires_exact_sessions_and_terminal(self):
        p=self.root/"events.jsonl"
        j=e.Journal(p)
        j.emit("TRIAL_START",{"plan":e.PLAN})
        for s in range(2):
            for k in ("SESSION_START","PROVIDER_STARTED","READY"):
                j.emit(k,{"session":s})
            for c in e.CASES:
                j.emit("REQUEST_START",{"session":s,"case":c})
                j.emit("COMPLETION_START",{"session":s,"case":c})
                j.emit("REQUEST_COMPLETE",{"session":s,"case":c,"model":e.MODEL,"row":self.row(c,s)})
            j.emit("SESSION_END",{"session":s,"provider_reaped":True,"session_complete":True})
        j.emit("TRIAL_END",{"execution_pass":True})
        j.close()
        events,torn=e.read_journal(p)
        summary=e.summarize(events,torn)
        self.assertTrue(summary["execution_pass"])
        self.assertFalse(summary["original_trial_execution_pass"])
        self.assertEqual(summary["contract_valid"],0)
        self.assertEqual(summary["completed"],4)
        self.assertFalse(e.summarize(events[:-1])["execution_pass"])
        self.assertFalse(e.summarize(events,True)["execution_pass"])
        changed=deepcopy(events)
        changed[2]["data"]["session"]=1
        self.assertFalse(e.summarize(changed)["execution_pass"])

    def test_cpu_signal_and_kill_not_equivalent(self):
        self.assertEqual(d.exit_class(-signal.SIGXCPU),"OBSERVED_SIGXCPU")
        self.assertEqual(d.exit_class(-signal.SIGKILL),"OBSERVED_SIGKILL_CAUSE_UNKNOWN")
        self.assertEqual(d.exit_class(None),"NO_EXIT_OBSERVED")

    def test_actual_test_only_cpu_soft_limit(self):
        before=d.child_usage()
        def tiny():
            resource.setrlimit(resource.RLIMIT_CPU,(1,2))
            resource.setrlimit(resource.RLIMIT_CORE,(0,0))
        p=subprocess.Popen([sys.executable,"-I","-c","while True: pass"],
                           start_new_session=True,preexec_fn=tiny,
                           stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        try:
            self.assertEqual(p.wait(timeout=12),-signal.SIGXCPU)
            end=d.cleanup(p,before)
            self.assertTrue(end["provider_reaped"])
            self.assertEqual(end["pre_cleanup_exit_class"],"OBSERVED_SIGXCPU")
            self.assertEqual(end["cleanup_signals"],[])
        finally:
            if p.poll() is None:p.kill();p.wait(timeout=3)

    def test_actual_supervisor_term_is_not_cpu_exit(self):
        before=d.child_usage()
        p=subprocess.Popen([sys.executable,"-I","-c","import time; time.sleep(30)"],
                           start_new_session=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        try:
            end=d.cleanup(p,before)
            self.assertIsNone(end["pre_cleanup_returncode"])
            self.assertTrue(end["provider_reaped"])
            self.assertEqual(end["final_returncode"],-signal.SIGTERM)
            self.assertEqual(end["cleanup_signals"][0]["signal"],signal.SIGTERM)
        finally:
            if p.poll() is None:p.kill();p.wait(timeout=3)

    def test_timeout_keeps_first_completion_and_real_child_reaped(self):
        # Real bounded sleeping child, mocked network/inference only. This
        # validates journal/cleanup ordering, not real provider or N150 speed.
        pth=self.root/"events.jsonl"
        journal=e.Journal(pth);self.addCleanup(journal.close)
        journal.emit("TRIAL_START",{"plan":e.PLAN})
        proc=subprocess.Popen([sys.executable,"-I","-c","import time; time.sleep(30)"],
             start_new_session=True,preexec_fn=d.baseline.child_limits,
             stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        def one(prepared,case,session,p,j,phase):
            j.emit("REQUEST_START",{"session":session,"case":case})
            j.emit("COMPLETION_START",{"session":session,"case":case})
            phase[:]=["COMPLETION",d.time.monotonic_ns()]
            if case=="SUSTAINED_RATE":
                raise TimeoutError("LOCAL_REQUEST_DEADLINE")
            row=self.row(case,session)
            j.emit("REQUEST_COMPLETE",{"session":session,"case":case,"model":e.MODEL,"row":row})
            return row
        try:
            with patch.object(d,"launch",return_value=proc), \
                 patch.object(d.baseline,"http",return_value={"status":"ok"}), \
                 patch.object(d,"invoke_case",side_effect=one):
                self.assertFalse(d.run_session(self.root,self.root,
                    {c:None for c in e.CASES},{},journal,0))
            journal.emit("TRIAL_END",{"execution_pass":False})
            events,torn=e.read_journal(pth)
            s=e.summarize(events,torn)
            self.assertEqual(s["completed"],1)
            self.assertFalse(s["execution_pass"])
            self.assertTrue(s["failures"][0]["http_deadline"])
            self.assertIsNone(s["failures"][0]["returncode_at_failure"])
            self.assertTrue(s["session_ends"][0]["provider_reaped"])
        finally:
            if proc.poll() is None:proc.kill();proc.wait(timeout=3)

    def test_actual_prepared_prompt_and_original_request_semantics(self):
        # Actual C1/Work fixture preparation; only transport result simulated.
        import os
        prepared=d.baseline.make_fixture(Path(os.environ["RGD_CORE_CHECKOUT"]),
                                        Path(os.environ["CORE_B_CHECKOUT"]),"LOW_RATE")
        content='{"code":"INSUFFICIENT_EVIDENCE","findings":[],"missing_evidence":["CALIBRATION"]}'
        payload={"timings":{"predicted_n":20,"prompt_ms":5.0,"predicted_ms":7.0,
                            "predicted_per_second":20.0},"tokens_evaluated":323,
                 "content":content,"truncated":False,"stop_type":"eos"}
        ids=list(range(323))
        j=e.Journal(self.root/"parity.jsonl");self.addCleanup(j.close)
        proc=SimpleNamespace(pid=123,poll=lambda:None)
        phase=["START",d.time.monotonic_ns()]
        with patch.object(d.baseline,"http",side_effect=[{"tokens":ids},payload]) as transport, \
             patch.object(d,"sample",return_value={"cpu_seconds":1.0}):
            row=d.invoke_case(prepared,"LOW_RATE",0,proc,j,phase)
        self.assertEqual(transport.call_args_list[0].args[1],{
            "content":d.baseline.prompt_for(prepared),"add_special":True,"parse_special":True})
        self.assertEqual(transport.call_args_list[1].args[1],{
            "prompt":ids,"n_predict":128,"temperature":0.0,"seed":42,"cache_prompt":False,
            "stream":False,"grammar":d.baseline.GRAMMAR,"return_tokens":True,"stop":["<|im_end|>"]})
        self.assertEqual(row["assessment"],d.baseline.assess(prepared,content,
                         elapsed_ns=int(row["wall_ms"]*1e6)))
        events,torn=e.read_journal(j.path)
        self.assertFalse(torn)
        self.assertEqual(events[-1]["data"]["row"],row)

    def test_original_limits_not_extended(self):
        self.assertEqual(d.CPU_LIMIT,(180,185))
        self.assertEqual(d.HTTP_LIMIT,45)
        self.assertEqual(d.START_LIMIT,60)
        self.assertEqual(d.baseline.TOKENS,128)
        self.assertEqual(d.baseline.THREADS,2)

if __name__=="__main__":
    unittest.main()
