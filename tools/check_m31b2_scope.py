"""Exact M3.1B.2 native lab delta; preserve prior comparison."""
import argparse
import subprocess
BASE = "df8e9d980bad437edf89c79e2c6c689ef82f1ec9"
TREE = "2336811f982a58cbec607a11702992302df40a16"
ADDED = {"tools/provider_lab/native_host.py", "tools/provider_lab/stage_native.sh", "tools/provider_lab/run_native.sh", "tests_m3_native/test_native_host.py", "docs/COG-M3-1B2-N150-NATIVE-BENCHMARK.md", ".github/workflows/m31b2-native-benchmark.yml", "tools/check_m31b2_scope.py"}
MODIFIED = {"tools/check_m31b_scope.py", ".github/workflows/m31b-provider-lab.yml", "tools/release-scope.json", "tools/check_release_scope.py"}
def check(end="HEAD"):
    subprocess.run(["git","fetch","--no-tags","--depth=1","origin",BASE],check=True)
    if end != "HEAD":
        subprocess.run(["git", "fetch", "--no-tags", "--depth=1", "origin", end], check=True)
    if subprocess.check_output(["git","rev-parse",BASE+"^{tree}"],text=True).strip()!=TREE:
        raise SystemExit("M31B2_BASE_TREE_MISMATCH")
    fields=subprocess.check_output(["git","diff","--no-renames","--name-status","-z",BASE,end]).decode().split("\0")[:-1]
    expected={("A",p) for p in ADDED}|{("M",p) for p in MODIFIED}
    if len(fields)!=2*len(expected) or set(zip(fields[::2],fields[1::2]))!=expected:
        raise SystemExit("M31B2_SCOPE_MISMATCH")
    subprocess.run(["git","diff","--check",BASE,end],check=True)
    print("M31B2_SCOPE_PASS: native lab only; exact baseline prompt/runner/weights/runtime preserved.")

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--end", default="HEAD")
    check(parser.parse_args().end)
