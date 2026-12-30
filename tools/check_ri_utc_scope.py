"""Only the explicit UTC path, regression tests and their review controls may change."""
import subprocess

BASE = "3e745b3c66698d55f0de0914ad6dfe314e90e4b3"
TREE = "7b877a700881db95bef11bc645e8f416242b4356"
SOURCE = {
    "attention_c1.py": "16e25988daeb96aea1b3037c23a5d7bee752c63f",
    "attention_session_lab.py": "1526d8d11e2a57ee43c981ccc4e334f13a17269b",
    "core_b_adapter.py": "f2e91e45d3f2f3a72ffa1bf7a7dea3fe1d51b32c",
    "core_b_c1.py": "83429e965f1177916c1ebea51fa5fbcb77ee274c",
    "ri_utc.py": "b71f67b2550adcbcc576a50ac2f0fab3bbf59557",
}
MODIFIED = {
    "src/rgd_cognition/attention_c1.py", "src/rgd_cognition/attention_session_lab.py",
    "src/rgd_cognition/core_b_adapter.py", "src/rgd_cognition/core_b_c1.py",
    ".github/workflows/m21b3a-session-fencing.yml", "tools/check_release_scope.py",
    "tools/release-scope.json",
}
ADDED = {
    "src/rgd_cognition/ri_utc.py", "tests_m2_fence/test_ri_utc.py",
    "tools/check_ri_utc_scope.py", "docs/COG-M21B3A1-RI-UTC.md",
}


def git(*args):
    return subprocess.check_output(["git", *args], text=True).strip()


def check():
    subprocess.run(["git", "fetch", "--no-tags", "--depth=1", "origin", BASE], check=True)
    if git("rev-parse", BASE + "^{tree}") != TREE:
        raise SystemExit("UTC_BASE_TREE_MISMATCH")
    fields = git("diff", "--no-renames", "--name-status", "-z", BASE, "HEAD").split("\0")[:-1]
    expected = {("A", path) for path in ADDED} | {("M", path) for path in MODIFIED}
    if len(fields) != 2 * len(expected) or set(zip(fields[::2], fields[1::2])) != expected:
        raise SystemExit("UTC_SCOPE_MISMATCH")
    for path in ADDED | MODIFIED:
        if not git("ls-tree", "HEAD", "--", path).startswith("100644 blob "):
            raise SystemExit("UTC_NONREGULAR_FILE")
    for name, blob in SOURCE.items():
        if git("rev-parse", "HEAD:src/rgd_cognition/" + name) != blob:
            raise SystemExit("UTC_SOURCE_DRIFT:" + name)
    subprocess.run(["git", "diff", "--check", BASE, "HEAD"], check=True)
    print("RI_UTC_SCOPE_PASS: frozen fixture parent, exact source blobs and no schema changes.")
