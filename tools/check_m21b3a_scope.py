"""Exact M2.1B.3A fixture-only successor over RI04."""
import argparse
import subprocess
BASE = "99132874426718c6a42ca392573bc8e74d558a7b"
TREE = "c28bcf8831f880f3ce3ffbbcd13e7f12ef6de3b4"
ADDED = {"src/rgd_cognition/attention_session_lab.py", "tests_m2_fence/test_attention_session.py", "docs/COG-M2-1B3A-SESSION-FENCING.md", ".github/workflows/m21b3a-session-fencing.yml", "tools/check_m21b3a_scope.py"}
MODIFIED = {"tools/check_ri04_scope.py", ".github/workflows/ri-a5-compatibility.yml", "tools/check_release_scope.py", "tools/release-scope.json"}
def check(end="HEAD"):
    subprocess.run(["git", "fetch", "--no-tags", "--depth=1", "origin", BASE], check=True)
    if end != "HEAD":
        subprocess.run(["git", "fetch", "--no-tags", "--depth=1", "origin", end], check=True)
    if subprocess.check_output(["git","rev-parse",BASE+"^{tree}"], text=True).strip() != TREE:
        raise SystemExit("M21B3A_BASE_TREE_MISMATCH")
    fields = subprocess.check_output(["git","diff","--no-renames","--name-status","-z",BASE,end]).decode().split("\0")[:-1]
    expected = {("A",p) for p in ADDED} | {("M",p) for p in MODIFIED}
    if len(fields)!=2*len(expected) or set(zip(fields[::2],fields[1::2]))!=expected:
        raise SystemExit("M21B3A_SCOPE_MISMATCH")
    subprocess.run(["git","diff","--check",BASE,end],check=True)
    print("M21B3A_SCOPE_PASS: one isolated fixture lab, no prior production source/schema changes.")

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--end", default="HEAD")
    check(parser.parse_args().end)
