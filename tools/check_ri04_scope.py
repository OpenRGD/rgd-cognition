"""Exact RI04 delta over the frozen M2.1B consumer candidate."""
import argparse
import subprocess

BASE = "8c5b6ef11e67518bc126edc92bc1bf7f4bcde046"
TREE = "c5d77748c0c110368a1e20e3f78e33ddd5f936cf"
ADDED = {
    "tests_ri04/test_a5_compatibility.py",
    "docs/COG-RI-04-IMU-A5.md",
    ".github/workflows/ri-a5-compatibility.yml",
    "tools/check_ri04_scope.py"
}
MODIFIED = {
    "src/rgd_cognition/ri_source_binding.py",
    "tools/check_m21b_scope.py",
    ".github/workflows/m21b-live-boundary.yml",
    "tools/check_release_scope.py",
    "tools/release-scope.json"
}
def check(end="HEAD"):
    subprocess.run(["git", "fetch", "--no-tags", "--depth=1", "origin", BASE], check=True)
    if end != "HEAD":
        subprocess.run(["git", "fetch", "--no-tags", "--depth=1", "origin", end], check=True)
    if subprocess.check_output(["git", "rev-parse", BASE+"^{tree}"], text=True).strip() != TREE:
        raise SystemExit("RI04_BASE_TREE_MISMATCH")
    fields = subprocess.check_output(["git", "diff", "--no-renames", "--name-status", "-z", BASE, end]).decode().split("\0")[:-1]
    expected = {("A", p) for p in ADDED} | {("M", p) for p in MODIFIED}
    if len(fields) != 2 * len(expected) or set(zip(fields[::2], fields[1::2])) != expected:
        raise SystemExit("RI04_SCOPE_MISMATCH")
    subprocess.run(["git", "diff", "--check", BASE, end], check=True)
    print("RI04_SCOPE_PASS: existing binder profile only; frozen runtime/schema and historical pins.")

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--end", default="HEAD")
    check(parser.parse_args().end)
