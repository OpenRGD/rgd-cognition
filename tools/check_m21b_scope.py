"""Exact M2.1B consumer-review delta; preserve all production code."""
import argparse
import subprocess

BASE = "95595a1786b451d94c86d9f453aadb238ec33833"
ADDED = {
    "tests_m2_live/test_live_boundary.py",
    "docs/COG-M2-1B-LIVE-HANDOFF.md",
    ".github/workflows/m21b-live-boundary.yml",
    "tools/check_m21b_scope.py",
}
MODIFIED = {
    ".github/workflows/m21a-stored-grounding.yml",
    "tools/check_m21a_scope.py",
    "tools/check_release_scope.py",
    "tools/release-scope.json",
}
def check(end="HEAD"):
    subprocess.run(["git", "fetch", "--no-tags", "--depth=1", "origin", BASE], check=True)
    if end != "HEAD":
        subprocess.run(["git", "fetch", "--no-tags", "--depth=1", "origin", end], check=True)
    fields = subprocess.check_output(["git", "diff", "--no-renames", "--name-status", "-z", BASE, end]).decode().split("\0")[:-1]
    expected = {("A", path) for path in ADDED} | {("M", path) for path in MODIFIED}
    if len(fields) != 2 * len(expected) or set(zip(fields[::2], fields[1::2])) != expected:
        raise SystemExit("M21B_SCOPE_MISMATCH")
    subprocess.run(["git", "diff", "--check", BASE, end], check=True)
    print("M21B_SCOPE_PASS: four review files, four historical CI/scope changes.")

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--end", default="HEAD")
    check(parser.parse_args().end)
