"""M3.1B.2: native-build and disposable synthetic benchmark companion.

Reuse exact M3.1B.1 prompt, model lock, runner and validator. No Work
dispatch, real observations, provider integration, installation or authority.
Local build receipt is consistency evidence, not signed build provenance.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import platform
import re
import socket
import subprocess

import run as baseline

CORE = "afe1a831b950a4e6560f0285a0103fc4eaa343b7"
CORE_B = "55a034ceb1cdaab8bed6848fcdde85c9436bc9e0"
BASELINE = "df8e9d980bad437edf89c79e2c6c689ef82f1ec9"
PROFILES = ("N150_HOST", "UBUNTU22_CI_COMPAT")
CACHE_FLAGS = {
    "CMAKE_BUILD_TYPE": "Release", "BUILD_SHARED_LIBS": "OFF",
    "GGML_NATIVE": "ON", "GGML_CPU": "ON", "GGML_BACKEND_DL": "OFF",
    "GGML_CUDA": "OFF", "GGML_VULKAN": "OFF", "GGML_BLAS": "OFF",
    "GGML_OPENMP": "ON", "GGML_CCACHE": "OFF",
    "LLAMA_CURL": "OFF", "LLAMA_HTTPLIB": "ON", "LLAMA_OPENSSL": "OFF",
    "LLAMA_BUILD_SERVER": "ON", "LLAMA_BUILD_TOOLS": "ON",
    "LLAMA_BUILD_COMMON": "ON", "LLAMA_BUILD_TESTS": "OFF",
    "LLAMA_BUILD_EXAMPLES": "OFF",
}
CGROUP_LIMITS = {"cpu.max": "200000 100000", "memory.high": str(3*1024**3),
                 "memory.max": str(4*1024**3), "memory.swap.max": "0", "pids.max": "32"}
SERVER_CAP = 256*1024**2
check = baseline.check


def git(path, *args):
    env = dict(os.environ, GIT_OPTIONAL_LOCKS="0", GIT_TERMINAL_PROMPT="0")
    return subprocess.check_output(["git", "-C", str(path), *args],
                                   env=env, text=True, timeout=30).strip()


def cache_flags(path):
    result = {}
    for line in path.read_text().splitlines():
        if line.startswith(("#", "//")) or "=" not in line or ":" not in line:
            continue
        keytype, value = line.split("=", 1)
        key = keytype.split(":", 1)[0]
        if key in CACHE_FLAGS:
            check(key not in result, "DUPLICATE_CMAKE_FLAG")
            result[key] = value
    check(result == CACHE_FLAGS, "NATIVE_BUILD_FLAG_MISMATCH")
    return result


def cpu_model():
    for line in Path("/proc/cpuinfo").read_text().splitlines():
        if line.startswith("model name"):
            return line.split(":", 1)[1].strip()
    raise RuntimeError("CPU_MODEL_UNKNOWN")


def host_facts(profile):
    osr = platform.freedesktop_os_release()
    cpu = cpu_model()
    check(platform.system() == "Linux" and platform.machine() == "x86_64"
          and osr.get("ID") == "ubuntu" and osr.get("VERSION_ID") == "22.04",
          "UBUNTU22_X86_64_REQUIRED")
    check(profile in PROFILES, "UNKNOWN_PROFILE")
    if profile == "N150_HOST":
        check(re.search(r"\bN150\b", cpu) is not None, "N150_REQUIRED")
    check(os.cpu_count() is not None and os.cpu_count() >= 2, "CPU_COUNT_LOW")
    return {"os": osr["PRETTY_NAME"], "kernel": platform.release(),
            "architecture": platform.machine(), "cpu_model": cpu,
            "logical_cpus": os.cpu_count(), "python": platform.python_version(),
            "glibc": list(platform.libc_ver())}


def memory_available_kib():
    return next(int(x.split()[1]) for x in Path("/proc/meminfo").read_text().splitlines()
                if x.startswith("MemAvailable:"))


def cgroup_path():
    for line in Path("/proc/self/cgroup").read_text().splitlines():
        if line.startswith("0::/"):
            return Path("/sys/fs/cgroup") / line[4:]
    raise RuntimeError("CGROUP_V2_REQUIRED")


def metrics(group):
    result = {"host_available_kib": memory_available_kib(),
              "host_loadavg": list(os.getloadavg())}
    for key in ("memory.current", "memory.peak", "memory.swap.current",
                "memory.events", "cpu.stat", "pids.current"):
        p = group / key
        if p.is_file():
            result[key] = p.read_text().strip()
    return result


def service_preflight():
    baseline.no_egress_namespace()
    status = dict(line.split(":", 1) for line in
                  Path("/proc/self/status").read_text().splitlines() if ":" in line)
    check(int(status["CapEff"].strip(), 16) == 0 and
          status["NoNewPrivs"].strip() == "1", "SERVICE_PRIVILEGE_MISMATCH")
    probes = [(socket.AF_UNIX, socket.SOCK_STREAM, 0)]
    if hasattr(socket, "AF_CAN"):
        probes.append((socket.AF_CAN, socket.SOCK_RAW, socket.CAN_RAW))
    denied = []
    for family, kind, proto in probes:
        try:
            s = socket.socket(family, kind, proto)
        except OSError as exc:
            denied.append({"family": str(family), "errno": exc.errno})
            continue
        s.close()
        raise RuntimeError("FORBIDDEN_SOCKET_FAMILY_AVAILABLE")
    check(not Path("/dev/dri").exists() and not Path("/dev/bus/usb").exists(),
          "UNEXPECTED_DEVICE_VIEW")
    group = cgroup_path()
    actual = {name: (group/name).read_text().strip() for name in CGROUP_LIMITS}
    check(actual == CGROUP_LIMITS, "SERVICE_CGROUP_LIMIT_MISMATCH")
    return group, actual, denied


def stage_path(raw):
    p = Path(raw)
    root = p.resolve(strict=True)
    check(p == root and root.parent == Path("/var/tmp") and
          re.fullmatch(r"rgd-cog-native\.[A-Za-z0-9]+", root.name) is not None
          and root.stat().st_uid == os.geteuid() and os.geteuid() != 0,
          "PRIVATE_STAGE_REQUIRED")
    check(root.stat().st_mode & 0o077 == 0, "STAGE_PERMISSIONS")
    return root


def sources(root):
    lock = json.loads((root/"cog/tools/provider_lab/model-lock.json").read_text())
    pinned = {"core": CORE, "core-b": CORE_B, "llama": lock["runtime"]["commit"]}
    actual = {"cog": git(root/"cog", "rev-parse", "HEAD")}
    for name, commit in pinned.items():
        actual[name] = git(root/name, "rev-parse", "HEAD")
        check(actual[name] == commit, "SOURCE_PIN_MISMATCH")
    for name in ("cog", *pinned):
        check(not git(root/name, "status", "--porcelain", "--untracked-files=all"),
              "SOURCE_WORKTREE_DIRTY")
    for path in ("tools/provider_lab/run.py", "tools/provider_lab/fixture_eval.py",
                 "tools/provider_lab/model-lock.json", "src/rgd_cognition/inference_fixture.py"):
        check(git(root/"cog", "rev-parse", BASELINE+":"+path) ==
              git(root/"cog", "rev-parse", "HEAD:"+path), "BASELINE_SEMANTICS_CHANGED")
    return lock, actual


def snapshot(root, profile):
    facts = host_facts(profile)
    lock, commits = sources(root)
    server = root/"build/bin/llama-server"
    check(server.is_file() and not server.is_symlink() and
          root in server.resolve().parents, "NATIVE_SERVER_MISSING")
    cache = root/"build/CMakeCache.txt"
    flags = cache_flags(cache)
    env = {"LANG": "C.UTF-8", "LC_ALL": "C.UTF-8",
           "HOME": str(root), "PATH": "/usr/bin:/bin"}
    version = subprocess.run([str(server), "--version"], env=env,
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=10,
        check=True).stdout.decode(errors="replace")[:1024]
    short = git(root/"llama", "rev-parse", "--short", "HEAD")
    check(short in version, "NATIVE_RUNTIME_VERSION_MISMATCH")
    models = {}
    for model in lock["models"]:
        path = root/"models"/model["file"]
        actual = baseline.file_digest(path, 2*1024**3)
        check(actual == model["sha256"], "MODEL_HASH_MISMATCH")
        models[model["id"]] = {"sha256": actual, "bytes": path.stat().st_size}
    return {"profile": profile, "source_commits": commits, "host": facts,
            "native_version": version, "native_binary_sha256": baseline.file_digest(server,SERVER_CAP),
            "cmake_cache_sha256": baseline.file_digest(cache,2*1024**2),
            "cmake_flags": flags, "models": models, "fixture_only": True,
            "publisher_verified": False, "deployment_authorized": False}


def save_report(path, report):
    temp = path.with_suffix(".tmp")
    with temp.open("x", encoding="utf-8") as h:
        json.dump(report, h, sort_keys=True, indent=2, allow_nan=False)
        h.write("\n")
        h.flush()
        os.fsync(h.fileno())
    temp.replace(path)


def compare(root, profile):
    group, limits, denied = service_preflight()
    check(memory_available_kib() >= 5*1024**2, "HOST_MEMORY_HEADROOM_LOW")
    before = metrics(group)
    receipt = json.loads((root/"build-receipt.json").read_text())
    actual = snapshot(root, profile)
    check(receipt == actual, "NATIVE_BUILD_RECEIPT_MISMATCH")
    lock = json.loads((root/"cog/tools/provider_lab/model-lock.json").read_text())
    fixtures = {case: baseline.make_fixture(root/"core", root/"core-b", case)
                for case in baseline.CASES}
    out = root/"results/native-report.json"
    check(not out.exists(), "REPORT_ALREADY_EXISTS")
    report = {"build": receipt, "baseline_commit": BASELINE,
              "profile": profile, "limits": limits, "socket_probes": denied, "before": before,
              "threads": baseline.THREADS, "context": baseline.CONTEXT,
              "generation_cap": baseline.TOKENS,
              "fixture_only": True, "work_dispatched": False, "may_disclose": False,
              "may_actuate": False, "deployment_authorized": False,
              "execution_pass": False, "models": []}
    save_report(out, report)
    server = root/"build/bin/llama-server"
    env = {"LANG": "C.UTF-8", "LC_ALL": "C.UTF-8",
           "HOME": str(root), "PATH": "/usr/bin:/bin"}
    try:
        for model in lock["models"]:
            report["models"].append(baseline.run_model(server, root/"models"/model["file"],
                                                       model, fixtures, env))
            save_report(out, report)
        report["execution_pass"] = len(report["models"]) == 2 and all(
            m["provider_reaped"] and len(m["runs"]) == 4 for m in report["models"])
        check(report["execution_pass"], "INCOMPLETE_NATIVE_COMPARISON")
    except Exception as exc:
        # Never start the next model on a failed process. Partial rows remain
        # in service.log. No synthetic success or automatic retry.
        report["failure_type"] = type(exc).__name__
        report["execution_pass"] = False
        raise
    finally:
        report["after"] = metrics(group)
        save_report(out, report)
    print("M31B2_NATIVE_EXECUTION_PASS; semantic and deadline gates separate", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("record", "compare"))
    parser.add_argument("--stage", required=True, type=Path)
    parser.add_argument("--profile", required=True, choices=PROFILES)
    parser.add_argument("--confirm-fixture-only", action="store_true")
    args = parser.parse_args()
    check(args.confirm_fixture_only, "FIXTURE_OPT_IN_REQUIRED")
    root = stage_path(args.stage)
    if args.command == "record":
        receipt = snapshot(root, args.profile)
        with (root/"build-receipt.json").open("x", encoding="utf-8") as h:
            json.dump(receipt, h, indent=2, sort_keys=True)
            h.write("\n")
        print("M31B2_NATIVE_BUILD_RECEIPT_READY", flush=True)
    else:
        compare(root, args.profile)


if __name__ == "__main__":
    main()
