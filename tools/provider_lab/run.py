"""Real llama.cpp model comparison, disposable isolated development lab ONLY.

No downloads in this runner, credentials, robot service, hardware, provider
selection by model, or Work dispatch. Inputs are exact fixed synthetic cases.
A slow/invalid model is recorded, not silently corrected or promoted.
"""
from __future__ import annotations

import argparse
import hashlib
from http.client import HTTPConnection, HTTPException
import json
import math
import os
from pathlib import Path
import platform
import resource
import signal
import socket
import stat
import subprocess
import sys
import time

from fixture_eval import CASES, GRAMMAR, assess, make_fixture, prompt_for

LOCK = Path(__file__).with_name("model-lock.json")
PORT = 18081
MAX_RESPONSE = 65536
CONTEXT = 2048
TOKENS = 128
THREADS = 2


def check(ok, reason):
    if not ok:
        raise RuntimeError(reason)


def file_digest(path, cap):
    p = Path(path)
    m = p.lstat()
    check(stat.S_ISREG(m.st_mode) and 0 < m.st_size <= cap, "INVALID_ARTIFACT")
    with p.open("rb") as h:
        digest = hashlib.file_digest(h, "sha256") if hasattr(hashlib, "file_digest") else None
        if digest is None:
            digest = hashlib.sha256()
            for chunk in iter(lambda: h.read(1024 * 1024), b""):
                digest.update(chunk)
    check(p.stat().st_size == m.st_size, "ARTIFACT_CHANGED")
    return digest.hexdigest()


def no_egress_namespace():
    # The disposable CI workflow creates a fresh network namespace, brings
    # up only lo, then drops root. This check is evidence of that topology,
    # not a general sandbox for hostile native code or filesystem access.
    check(os.geteuid() != 0, "ROOT_EXECUTION_FORBIDDEN")
    check({n for _, n in socket.if_nameindex()} == {"lo"}, "NOT_LOOPBACK_ONLY")
    check(len(Path("/proc/net/route").read_text().splitlines()) <= 1, "ROUTE_PRESENT")


def http(path, payload=None, timeout=45):
    check(path in ("/health", "/tokenize", "/completion"), "UNKNOWN_LAB_ENDPOINT")
    conn = HTTPConnection("127.0.0.1", PORT, timeout=timeout)
    def alarm(*_):
        raise TimeoutError("LOCAL_REQUEST_DEADLINE")
    previous = signal.signal(signal.SIGALRM, alarm)
    signal.setitimer(signal.ITIMER_REAL, timeout)
    try:
        if payload is None:
            conn.request("GET", path)
        else:
            body = json.dumps(payload, allow_nan=False, separators=(",", ":")).encode()
            check(len(body) <= 32768, "HTTP_REQUEST_LIMIT")
            conn.request("POST", path, body=body, headers={"Content-Type": "application/json"})
        response = conn.getresponse()
        raw = response.read(MAX_RESPONSE + 1)
        check(len(raw) <= MAX_RESPONSE, "HTTP_RESPONSE_LIMIT")
        if response.status != 200:
            if path == "/health" and response.status == 503:
                return None
            raise RuntimeError("PROVIDER_HTTP_" + str(response.status))
        return json.loads(raw)
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, previous)
        conn.close()


def child_limits():
    resource.setrlimit(resource.RLIMIT_AS, (5 * 1024**3, 5 * 1024**3))
    resource.setrlimit(resource.RLIMIT_CPU, (180, 185))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    os.nice(10)


def proc_stats(pid):
    data = {}
    for line in Path(f"/proc/{pid}/status").read_text().splitlines():
        if line.startswith(("VmRSS:", "VmHWM:", "Threads:")):
            key, rest = line.split(":", 1)
            data[key] = int(rest.split()[0])
    fields = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()
    data["cpu_seconds"] = (int(fields[11]) + int(fields[12])) / os.sysconf("SC_CLK_TCK")
    check(all(k in data for k in ("VmRSS", "VmHWM", "Threads")), "RESOURCE_STATS_MISSING")
    return data


def stop_process(p):
    for sig, timeout in ((signal.SIGTERM, 3), (signal.SIGKILL, 3)):
        try:
            os.killpg(p.pid, sig)
        except ProcessLookupError:
            pass
        try:
            p.wait(timeout=timeout)
            return
        except subprocess.TimeoutExpired:
            continue
    raise RuntimeError("PROVIDER_REAP_FAILED")


def run_model(server, model, lock, fixtures, env):
    start = time.monotonic_ns()
    # No server logs, prompts or raw output in the robot runtime. Only
    # controlled synthetic output included in this separate lab report.
    p = subprocess.Popen([str(server), "-m", str(model), "--host", "127.0.0.1",
        "--port", str(PORT), "-ngl", "0", "-c", str(CONTEXT),
        "-t", str(THREADS), "-tb", str(THREADS), "-np", "1",
        "--threads-http", "2", "--no-warmup", "--cache-ram", "0",
        "--no-slots", "--no-webui", "--no-context-shift"],
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        env=env, cwd=str(model.parent), close_fds=True, start_new_session=True,
        preexec_fn=child_limits)
    result = {"model": lock, "runs": [], "provider_reaped": False}
    try:
        end = time.monotonic() + 60
        while time.monotonic() < end:
            check(p.poll() is None, "PROVIDER_EXIT_BEFORE_READY")
            try:
                health = http("/health", timeout=1)
                if health == {"status": "ok"}:
                    break
            except (OSError, TimeoutError, HTTPException):
                pass
            time.sleep(.1)
        else:
            raise RuntimeError("PROVIDER_START_TIMEOUT")
        result["process_start_to_ready_ms"] = (time.monotonic_ns()-start)/1e6
        result["ready_resources"] = proc_stats(p.pid)
        # One process, first request after loading, then three more. Disable
        # prompt cache per call. This is a tiny sample, not a p95/SLA study.
        for rep in range(2):
            for case in CASES:
                prepared = fixtures[case]
                prompt = prompt_for(prepared)
                tokenized = http("/tokenize", {"content": prompt,
                    "add_special": True, "parse_special": True})
                ids = tokenized["tokens"]
                check(type(ids) is list and 0 < len(ids) <= CONTEXT-TOKENS and
                      all(type(x) is int and x >= 0 for x in ids), "INPUT_TOKEN_LIMIT")
                before = time.monotonic_ns()
                response = http("/completion", {"prompt": ids, "n_predict": TOKENS,
                    "temperature": 0.0, "seed": 42, "cache_prompt": False,
                    "stream": False, "grammar": GRAMMAR, "return_tokens": True,
                    "stop": ["<|im_end|>"]})
                elapsed = time.monotonic_ns() - before
                timing = response["timings"]
                count = timing["predicted_n"]
                check(type(count) is int and 0 < count <= TOKENS, "GENERATION_TOKEN_LIMIT")
                check(type(response["tokens_evaluated"]) is int and
                      0 < response["tokens_evaluated"] <= CONTEXT-TOKENS, "INPUT_EVAL_LIMIT")
                for k in ("prompt_ms","predicted_ms","predicted_per_second"):
                    check(type(timing[k]) in (int,float) and math.isfinite(timing[k])
                          and timing[k]>=0, "INVALID_PROVIDER_TIMINGS")
                content = response["content"]
                check(type(content) is str and len(content.encode()) <= 4096, "MODEL_CONTENT_LIMIT")
                item = {"case": case, "repetition": rep, "first_after_load": not result["runs"],
                    "prompt_sha256": hashlib.sha256(prompt.encode()).hexdigest(),
                    "prompt_tokens": len(ids), "tokens_evaluated": response["tokens_evaluated"],
                    "generated_tokens": count, "wall_ms": elapsed/1e6,
                    "prompt_ms": timing["prompt_ms"], "decode_ms": timing["predicted_ms"],
                    "decode_tokens_per_second": timing["predicted_per_second"],
                    "stop_type": response.get("stop_type"), "truncated": response.get("truncated"),
                    "resources": proc_stats(p.pid), "model_output": content,
                    "model_output_sha256": hashlib.sha256(content.encode()).hexdigest()}
                try:
                    item["assessment"] = assess(prepared, content, elapsed_ns=elapsed)
                except (ValueError, KeyError, TypeError):
                    item["assessment"] = {"contract_valid": False, "may_disclose": False,
                                          "within_fixture_wall_cap": elapsed <
                                              prepared.expires_ns-prepared.prepared_ns}
                item["case_pass"] = (item["assessment"]["contract_valid"] and
                    item["assessment"].get("expected_finding_present") is True and
                    item["assessment"].get("uncertainty_explicit") is True and
                    item["truncated"] is False and item["stop_type"] in ("eos","word"))
                result["runs"].append(item)
                print(json.dumps({"model": lock["id"], "run": item}, allow_nan=False), flush=True)
        result["final_resources"] = proc_stats(p.pid)
        result["case_pass_count"] = sum(x["case_pass"] for x in result["runs"])
        result["contract_valid_count"] = sum(x["assessment"]["contract_valid"] for x in result["runs"])
        result["within_wall_cap_count"] = sum(x["assessment"]["within_fixture_wall_cap"] for x in result["runs"])
        result["candidate_eligible_in_this_small_lab"] = all(
            x["case_pass"] and x["assessment"]["within_fixture_wall_cap"] for x in result["runs"])
    finally:
        stop_process(p)
        result["provider_reaped"] = True
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--disposable-ci", action="store_true")
    for arg in ("artifacts","core","core-b","report"):
        parser.add_argument("--"+arg, required=True, type=Path)
    args = parser.parse_args()
    check(args.disposable_ci and os.environ.get("GITHUB_ACTIONS")=="true",
          "DISPOSABLE_CI_OPT_IN_REQUIRED")
    no_egress_namespace()
    lock = json.loads(LOCK.read_text())
    root = args.artifacts.resolve(strict=True)
    archive = root / lock["runtime"]["asset"]
    check(file_digest(archive, 32*1024**2)==lock["runtime"]["sha256"], "RUNTIME_ARCHIVE_HASH")
    # CI extracts the exact verified tar into a fresh private staging dir.
    # Do not permit a supplied arbitrary executable or model path.
    servers = list((root/"runtime").rglob("llama-server"))
    check(len(servers)==1 and servers[0].is_file() and not servers[0].is_symlink(),
          "SERVER_INVENTORY")
    server = servers[0].resolve(strict=True)
    check(root in server.parents, "SERVER_OUTSIDE_STAGE")
    env = {"LANG":"C.UTF-8","LC_ALL":"C.UTF-8","HOME":str(root),
           "PATH":"/usr/bin:/bin","LD_LIBRARY_PATH":str(server.parent)}
    version = subprocess.run([str(server),"--version"], env=env,
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=10, check=True).stdout.decode(errors="replace")
    check("7600" in version and "be47fb92" in version, "RUNTIME_VERSION_MISMATCH")
    fixtures = {case: make_fixture(args.core,args.core_b,case) for case in CASES}
    report = {"profile":lock["profile"],"runtime":lock["runtime"],
        "binary_sha256":file_digest(server,128*1024**2),"version":version[:1024],
        "environment":{"system":platform.system(),"machine":platform.machine(),
                       "cpu_count":os.cpu_count(),"threads":THREADS,"context":CONTEXT,
                       "network":"LOOPBACK_ONLY_NAMESPACE"},
        "fixture_only":True,"work_dispatched":False,"may_disclose":False,
        "may_actuate":False,"deployment_authorized":False,"models":[]}
    for model in lock["models"]:
        path = root / model["file"]
        check(file_digest(path,2*1024**3)==model["sha256"], "MODEL_HASH_MISMATCH")
        report["models"].append(run_model(server,path,model,fixtures,env))
    report["execution_pass"] = (len(report["models"])==2 and all(
        x["provider_reaped"] and len(x["runs"])==4 for x in report["models"]))
    check(report["execution_pass"],"INCOMPLETE_MODEL_COMPARISON")
    with args.report.open("x", encoding="utf-8") as h:
        json.dump(report,h,indent=2,sort_keys=True,allow_nan=False)
        h.write("\n")
    print("M31B_REAL_MODEL_EXECUTION_PASS; quality/deadline eligibility reported separately")

if __name__=="__main__":
    main()
