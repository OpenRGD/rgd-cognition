"""Exact M3.1B disposable lab delta over frozen M3.1A."""
import argparse
import subprocess
BASE = "fc29bee5375ee88ae4221db152d3d7aaeee5ace1"
TREE = "33fd4c5cd4921b4676943de615be1d5decc5cecf"
ADDED = {"tools/provider_lab/model-lock.json", "tools/provider_lab/fixture_eval.py", "tools/provider_lab/run.py", "tests_m3_provider/test_provider_lab.py", "docs/COG-M3-1B-LOCAL-PROVIDER-LAB.md", ".github/workflows/m31b-provider-lab.yml", "tools/check_m31b_scope.py"}
MODIFIED = {"tools/check_m31a_scope.py", ".github/workflows/m31a-inference-architecture.yml", "tools/check_release_scope.py", "tools/release-scope.json"}
def check(end="HEAD"):
    subprocess.run(["git","fetch","--no-tags","--depth=1","origin",BASE],check=True)
    if end != "HEAD":
        subprocess.run(["git", "fetch", "--no-tags", "--depth=1", "origin", end], check=True)
    if subprocess.check_output(["git","rev-parse",BASE+"^{tree}"],text=True).strip()!=TREE:
        raise SystemExit("M31B_BASE_TREE_MISMATCH")
    fields=subprocess.check_output(["git","diff","--no-renames","--name-status","-z",BASE,end]).decode().split("\0")[:-1]
    expected={("A",p) for p in ADDED}|{("M",p) for p in MODIFIED}
    if len(fields)!=2*len(expected) or set(zip(fields[::2],fields[1::2]))!=expected:
        raise SystemExit("M31B_SCOPE_MISMATCH")
    subprocess.run(["git","diff","--check",BASE,end],check=True)
    print("M31B_SCOPE_PASS: tools/tests/docs only; no package/runtime/schema changes.")

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--end", default="HEAD")
    check(parser.parse_args().end)
