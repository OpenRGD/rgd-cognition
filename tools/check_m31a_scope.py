"""Exact M3.1A fixture-only successor over the frozen #21 candidate."""
import argparse
import subprocess

BASE = "3e745b3c66698d55f0de0914ad6dfe314e90e4b3"
TREE = "7b877a700881db95bef11bc645e8f416242b4356"
ADDED = {"src/rgd_cognition/inference_fixture.py", "tests_m3/test_inference_architecture.py", "docs/COG-M3-1A-INFERENCE-ARCHITECTURE.md", ".github/workflows/m31a-inference-architecture.yml", "tools/check_m31a_scope.py"}
MODIFIED = {"tools/check_m21b3a_scope.py", ".github/workflows/m21b3a-session-fencing.yml", "tools/check_release_scope.py", "tools/release-scope.json"}
def check(end="HEAD"):
    subprocess.run(["git", "fetch", "--no-tags", "--depth=1", "origin", BASE], check=True)
    if end != "HEAD":
        subprocess.run(["git", "fetch", "--no-tags", "--depth=1", "origin", end], check=True)
    if subprocess.check_output(["git","rev-parse",BASE+"^{tree}"],text=True).strip() != TREE:
        raise SystemExit("M31A_BASE_TREE_MISMATCH")
    fields = subprocess.check_output(["git","diff","--no-renames","--name-status","-z",BASE,end]).decode().split("\0")[:-1]
    expected = {("A",p) for p in ADDED} | {("M",p) for p in MODIFIED}
    if len(fields)!=2*len(expected) or set(zip(fields[::2],fields[1::2]))!=expected:
        raise SystemExit("M31A_SCOPE_MISMATCH")
    subprocess.run(["git","diff","--check",BASE,end],check=True)
    print("M31A_SCOPE_PASS: isolated fixture candidate; existing runtime, schema and source pins preserved.")

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--end", default="HEAD")
    check(parser.parse_args().end)
