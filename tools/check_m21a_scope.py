"""Freeze prior source and exact M2.1A review-only delta."""
import argparse
import subprocess

BASE = "d624b326da817ded9a955913eb6175a0e26f5cd4"
ADDED = {
    "tests_m2/test_stored_grounding.py",
    "docs/COG-M2-1A-STORED-GROUNDING.md",
    ".github/workflows/m21a-stored-grounding.yml",
    "tools/check_m21a_scope.py",
}
MODIFIED = {
    ".github/workflows/ri-source-binding.yml",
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
        raise SystemExit("M21A_SCOPE_MISMATCH")
    subprocess.run(["git", "diff", "--check", BASE, end], check=True)
    print("M21A_SCOPE_PASS: no production runtime or schema changes.")

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--end", default="HEAD")
    check(parser.parse_args().end)
