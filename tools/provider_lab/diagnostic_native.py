"""Versioned diagnostic companion to frozen M3.1B.2; synthetic only.

Use existing fixture, HTTP, limits and validators. Historical runner has no
per-call hook; this narrow observed sequence preserves its request/response
semantics and leaves the original source untouched.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import resource
import signal
import subprocess
import time

import run as baseline
import native_host as native
from recovery_evidence import (ORIGINAL_HEAD, ORIGINAL_REPORT_SHA, PLAN, MODEL, CASES,
    PROMPTS, MAX_JOURNAL, Journal, read_bounded, recover_original, read_journal,
    summarize, write_new, sha, require, validate_row)

CPU_LIMIT = (180, 185)
HTTP_LIMIT = 45
START_LIMIT = 60


def launch(server, model, env):
    # Same command, process limits and isolation as the frozen baseline.
    return subprocess.Popen([str(server), "-m", str(model), "--host", "127.0.0.1",
        "--port", str(baseline.PORT), "-ngl", "0", "-c", str(baseline.CONTEXT),
        "-t", str(baseline.THREADS), "-tb", str(baseline.THREADS), "-np", "1",
        "--threads-http", "2", "--no-warmup", "--cache-ram", "0",
        "--no-slots", "--no-webui", "--no-context-shift"],
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        env=env, cwd=str(model.parent), close_fds=True, start_new_session=True,
        preexec_fn=baseline.child_limits)


def sample(p):
    try:
        result = baseline.proc_stats(p.pid)
        for name, limit in zip(("soft", "hard"), CPU_LIMIT):
            result["remaining_" + name + "_cpu_seconds"] = max(0.0, limit-result["cpu_seconds"])
        return result
    except (OSError, RuntimeError, ValueError, IndexError):
        return None


def child_usage():
    r = resource.getrusage(resource.RUSAGE_CHILDREN)
    return r.ru_utime + r.ru_stime


def exit_class(returncode):
    if returncode is None:
        return "NO_EXIT_OBSERVED"
    if returncode == -signal.SIGXCPU:
        return "OBSERVED_SIGXCPU"
    if returncode == -signal.SIGKILL:
        return "OBSERVED_SIGKILL_CAUSE_UNKNOWN"
    return "OBSERVED_SIGNAL" if returncode < 0 else "OBSERVED_EXIT_CODE"


def cleanup(p, usage_before):
    """Capture exit before our signals; a final SIGKILL alone proves no cause."""
    pre = p.poll()
    stats = sample(p) if pre is None else None
    attempts, cleanup_error = [], None
    if pre is None:
        for sig in (signal.SIGTERM, signal.SIGKILL):
            if p.poll() is not None:
                break
            try:
                os.killpg(p.pid, sig)
                attempts.append({"signal": int(sig), "sent": True})
            except ProcessLookupError:
                attempts.append({"signal": int(sig), "sent": False})
            except OSError:
                attempts.append({"signal": int(sig), "sent": False})
                cleanup_error = "SIGNAL_REQUEST_FAILED"
            try:
                p.wait(timeout=3)
                break
            except subprocess.TimeoutExpired:
                continue
            except OSError:
                cleanup_error = "WAIT_FAILED"
                continue
    final = p.poll()
    if final is None:
        cleanup_error = cleanup_error or "PROVIDER_REAP_FAILED"
    return {"pre_cleanup_returncode": pre, "pre_cleanup_exit_class": exit_class(pre),
            "pre_cleanup_resources": stats, "cleanup_signals": attempts,
            "final_returncode": final, "provider_reaped": final is not None,
            "final_exit_class": ("EXIT_AFTER_CLEANUP_REQUEST" if any(x["sent"] for x in attempts)
                                 else exit_class(final)), "cleanup_error": cleanup_error,
            "reaped_child_cpu_seconds": child_usage()-usage_before if final is not None else None}


def invoke_case(prepared, case, session, p, journal, phase):
    # These are the frozen baseline's prompt/token limits, HTTP payload,
    # response checks and evaluator. Only observation/checkpointing is new.
    prompt = baseline.prompt_for(prepared)
    require(hashlib.sha256(prompt.encode()).hexdigest() == PROMPTS[case], "PROMPT_CHANGED")
    phase[:] = ["TOKENIZE", time.monotonic_ns()]
    require(p.poll() is None, "PROVIDER_EXIT_BEFORE_REQUEST")
    journal.emit("REQUEST_START", {"session": session, "case": case,
                                   "resources": sample(p)})
    tokenized = baseline.http("/tokenize", {"content": prompt,
        "add_special": True, "parse_special": True}, timeout=HTTP_LIMIT)
    ids = tokenized["tokens"]
    require(type(ids) is list and 0 < len(ids) <= baseline.CONTEXT-baseline.TOKENS and
            all(type(x) is int and x >= 0 for x in ids), "INPUT_TOKEN_LIMIT")
    phase[:] = ["COMPLETION", time.monotonic_ns()]
    require(p.poll() is None, "PROVIDER_EXIT_BEFORE_COMPLETION")
    journal.emit("COMPLETION_START", {"session": session, "case": case,
                "resources": sample(p), "prompt_tokens": len(ids)})
    before = time.monotonic_ns()
    phase[1] = before
    response = baseline.http("/completion", {"prompt": ids, "n_predict": baseline.TOKENS,
        "temperature": 0.0, "seed": 42, "cache_prompt": False,
        "stream": False, "grammar": baseline.GRAMMAR, "return_tokens": True,
        "stop": ["<|im_end|>"]}, timeout=HTTP_LIMIT)
    elapsed = time.monotonic_ns() - before
    phase[:] = ["REPLY_VALIDATION", time.monotonic_ns()]
    timing = response["timings"]
    count = timing["predicted_n"]
    require(type(count) is int and 0 < count <= baseline.TOKENS, "GENERATION_TOKEN_LIMIT")
    require(type(response["tokens_evaluated"]) is int and
            0 < response["tokens_evaluated"] <= baseline.CONTEXT-baseline.TOKENS,
            "INPUT_EVAL_LIMIT")
    for k in ("prompt_ms", "predicted_ms", "predicted_per_second"):
        require(type(timing[k]) in (int,float) and math.isfinite(timing[k])
                and timing[k]>=0, "INVALID_PROVIDER_TIMINGS")
    content = response["content"]
    require(type(content) is str and len(content.encode()) <= 4096, "MODEL_CONTENT_LIMIT")
    row = {"case": case, "repetition": session, "first_after_load": case == CASES[0],
           "prompt_sha256": hashlib.sha256(prompt.encode()).hexdigest(),
           "prompt_tokens": len(ids), "tokens_evaluated": response["tokens_evaluated"],
           "generated_tokens": count, "wall_ms": elapsed/1e6,
           "prompt_ms": timing["prompt_ms"], "decode_ms": timing["predicted_ms"],
           "decode_tokens_per_second": timing["predicted_per_second"],
           "stop_type": response.get("stop_type"), "truncated": response.get("truncated"),
           "resources": sample(p), "model_output": content,
           "model_output_sha256": hashlib.sha256(content.encode()).hexdigest()}
    try:
        row["assessment"] = baseline.assess(prepared, content, elapsed_ns=elapsed)
    except (ValueError, KeyError, TypeError):
        row["assessment"] = {"contract_valid": False, "may_disclose": False,
                             "within_fixture_wall_cap": elapsed <
                                 prepared.expires_ns-prepared.prepared_ns}
    row["case_pass"] = (row["assessment"]["contract_valid"] and
        row["assessment"].get("expected_finding_present") is True and
        row["assessment"].get("uncertainty_explicit") is True and
        row["truncated"] is False and row["stop_type"] in ("eos", "word"))
    validate_row(row, case, session)
    phase[:] = ["CHECKPOINT", time.monotonic_ns()]
    journal.emit("REQUEST_COMPLETE", {"session": session, "case": case, "model": MODEL, "row": row})
    print(json.dumps({"session": session, "model": MODEL, "run": row}, allow_nan=False), flush=True)
    return row


def run_session(server, model, fixtures, env, journal, session):
    require(session in (0, 1), "SESSION_NOT_IN_PLAN")
    p, completed, failure = None, 0, None
    phase, case = ["START", time.monotonic_ns()], None
    usage_before = child_usage()
    journal.emit("SESSION_START", {"session": session, "model": MODEL,
                                   "cpu_limit_seconds": list(CPU_LIMIT), "http_limit_seconds": HTTP_LIMIT})
    start = time.monotonic_ns()
    try:
        p = launch(server, model, env)
        actual = resource.prlimit(p.pid, resource.RLIMIT_CPU)
        require(actual == CPU_LIMIT, "PROCESS_CPU_LIMIT_CHANGED")
        journal.emit("PROVIDER_STARTED", {"session": session, "pid": p.pid,
                                        "cpu_limit_seconds": list(actual)})
        end = time.monotonic() + START_LIMIT
        while time.monotonic() < end:
            require(p.poll() is None, "PROVIDER_EXIT_BEFORE_READY")
            try:
                if baseline.http("/health", timeout=1) == {"status": "ok"}:
                    break
            except (OSError, TimeoutError, baseline.HTTPException):
                pass
            time.sleep(.1)
        else:
            raise TimeoutError("PROVIDER_START_TIMEOUT")
        journal.emit("READY", {"session": session, "start_to_ready_ms":
            (time.monotonic_ns()-start)/1e6, "resources": sample(p)})
        for case in CASES:
            invoke_case(fixtures[case], case, session, p, journal, phase)
            completed += 1
    except Exception as exc:
        # Distinguish the observed HTTP exception from observed process death.
        # A SIGKILL (even pre-cleanup) is not uniquely attributable to CPU.
        rc = p.poll() if p is not None else None
        failure = {"session": session, "case": case, "phase": phase[0],
                   "failure_type": type(exc).__name__,
                   "phase_elapsed_ms": (time.monotonic_ns()-phase[1])/1e6,
                   "http_deadline": isinstance(exc, TimeoutError) and
                                    str(exc) == "LOCAL_REQUEST_DEADLINE",
                   "returncode_at_failure": rc, "exit_class_at_failure": exit_class(rc),
                   "resources_at_failure": sample(p) if p is not None and rc is None else None}
        journal.emit("FAILURE", failure)
    finally:
        # Runs even when persisting a failure itself raises. No further model
        # on failed cleanup. If the service is killed, absence of END is HOLD.
        if p is None:
            ended = {"pre_cleanup_returncode": None, "pre_cleanup_exit_class": "NOT_STARTED",
                     "pre_cleanup_resources": None, "cleanup_signals": [],
                     "final_returncode": None, "provider_reaped": False,
                     "reaped_child_cpu_seconds": None, "cleanup_error": None,
                     "final_exit_class": "NOT_STARTED"}
        else:
            ended = cleanup(p, usage_before)
        success = (failure is None and completed == len(CASES) and
                   ended["provider_reaped"] and ended["pre_cleanup_returncode"] is None and
                   ended["cleanup_error"] is None and
                   any(x["sent"] for x in ended["cleanup_signals"]))
        journal.emit("SESSION_END", dict(ended, session=session, completed=completed,
                                         session_complete=success))
    return success


def verify_stage(root, out, profile):
    root = native.stage_path(root)
    require(out == out.resolve(strict=True) and out.parent == root and
            out.name.startswith("results-m31b2r.") and out.stat().st_uid == os.geteuid()
            and out.stat().st_mode & 0o077 == 0, "PRIVATE_NEW_RESULTS_REQUIRED")
    code = Path(__file__).resolve().parents[2]
    require(code == root/"diagnostic-code", "SEPARATE_CHECKOUT_REQUIRED")
    require(native.git(root/"cog", "rev-parse", "HEAD") == ORIGINAL_HEAD and
            not native.git(code, "status", "--porcelain", "--untracked-files=all"),
            "ORIGINAL_OR_DIAGNOSTIC_SOURCE_MISMATCH")
    for path in ("tools/provider_lab/run.py", "tools/provider_lab/native_host.py",
                 "tools/provider_lab/fixture_eval.py", "tools/provider_lab/model-lock.json"):
        require(native.git(code, "rev-parse", "HEAD:"+path) ==
                native.git(root/"cog", "rev-parse", "HEAD:"+path), "BASELINE_BLOB_CHANGED")
    group, limits, denied = native.service_preflight()
    require(native.memory_available_kib() >= 5*1024**2, "HOST_MEMORY_HEADROOM_LOW")
    receipt = json.loads((root/"build-receipt.json").read_text())
    require(receipt == native.snapshot(root, profile), "NATIVE_BUILD_RECEIPT_MISMATCH")
    return code, group, limits, denied, receipt


def compare(root, out, profile):
    code, group, limits, denied, receipt = verify_stage(root, out, profile)
    if profile == "N150_HOST":
        recovered = recover_original(read_bounded(root/"results/native-report.json", 65536),
                                     read_bounded(root/"results/service.log", MAX_JOURNAL))
        write_new(out/"historical-recovery.json", recovered)
        print("M31B2R_HISTORICAL_ROWS_RECOVERED: 4 persisted + 3 log only; original remains FAIL", flush=True)
    lock = json.loads((root/"cog/tools/provider_lab/model-lock.json").read_text())
    model = next(m for m in lock["models"] if m["id"] == MODEL)
    fixtures = {case: baseline.make_fixture(root/"core", root/"core-b", case) for case in CASES}
    env = {"LANG": "C.UTF-8", "LC_ALL": "C.UTF-8", "HOME": str(root), "PATH": "/usr/bin:/bin"}
    path = out/"events.jsonl"
    journal = Journal(path)
    passed = False
    try:
        journal.emit("TRIAL_START", {"plan": PLAN, "profile": profile,
            "diagnostic_commit": native.git(code, "rev-parse", "HEAD"),
            "original_commit": ORIGINAL_HEAD, "build": receipt, "model": model,
            "limits": limits, "socket_probes": denied, "before": native.metrics(group),
            "fixture_only": True, "work_dispatched": False})
        passed = True
        for session in range(2):
            # Two independently planned sessions, not retrying failed work.
            if not run_session(root/"build/bin/llama-server", root/"models"/model["file"],
                               fixtures, env, journal, session):
                passed = False
                break
        journal.emit("TRIAL_END", {"execution_pass": passed, "after": native.metrics(group)})
    finally:
        journal.close()
    events, torn = read_journal(path)
    summary = summarize(events, torn)
    write_new(out/"diagnostic-report.json", summary)
    require(passed and summary["execution_pass"], "DIAGNOSTIC_EXECUTION_INCOMPLETE")
    print("M31B2R_SHORT_SESSION_EXECUTION_PASS; original trial unchanged; provider gates separate", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("compare")
    run.add_argument("--stage", required=True, type=Path)
    run.add_argument("--out", required=True, type=Path)
    run.add_argument("--profile", required=True, choices=native.PROFILES)
    run.add_argument("--confirm-fixture-only", action="store_true")
    review = sub.add_parser("inspect")
    review.add_argument("--journal", required=True, type=Path)
    args = parser.parse_args()
    if args.command == "inspect":
        events, torn = read_journal(args.journal)
        print(json.dumps(summarize(events, torn), indent=2, sort_keys=True, allow_nan=False))
        return
    require(args.confirm_fixture_only, "FIXTURE_OPT_IN_REQUIRED")
    compare(args.stage, args.out, args.profile)


if __name__ == "__main__":
    main()
