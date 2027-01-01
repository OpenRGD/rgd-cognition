"""C.2 successor: enforce frozen C.1 scope on C.1, then exact C.2 delta."""
import subprocess
import sys
import tempfile
from pathlib import Path

BASE = "c0a1f4aea9db3a890079e2c3b3014c50870d33ad"
TREE = "f2447527452fb8e441817d56e071e44e9e2cfea0"
MODIFIED = {
    "README.md",
    "src/rgd_cognition/rgd_context.py",
    "src/rgd_cognition/local_session.py",
    "src/rgd_cognition/__main__.py",
    "scripts/cog_interactive_playground.py",
    "tools/check_c1_scope.py",
    ".github/workflows/cog-ai-01c1.yml",
}
ADDED = {
    "src/rgd_cognition/profile_awareness.py",
    "tests_c2/test_profile_awareness.py",
    "tools/c2_profile_export_fixture.py",
    "docs/COG-AI-01C2-PROFILE-AWARENESS.md",
}


def main():
    subprocess.run(["git", "fetch", "--no-tags", "--depth=1", "origin", BASE], check=True)
    if subprocess.check_output(["git", "rev-parse", BASE + "^{tree}"], text=True).strip() != TREE:
        raise SystemExit("C2_BASE_TREE_MISMATCH")
    fields = subprocess.check_output(["git", "diff", "--no-renames", "--name-status", "-z", BASE, "HEAD"]).decode().split("\0")[:-1]
    expected = {("M", p) for p in MODIFIED} | {("A", p) for p in ADDED}
    if len(fields) != 2 * len(expected) or set(zip(fields[::2], fields[1::2])) != expected:
        raise SystemExit("C2_SCOPE_MISMATCH")
    modes = {}
    for entry in subprocess.check_output(["git", "ls-tree", "-r", "-z", "HEAD"]).decode().split("\0"):
        if entry:
            header, path = entry.split("\t", 1)
            modes[path] = header.split(" ", 1)[0]
    if any(modes.get(path) != "100644" for _, path in expected):
        raise SystemExit("C2_MODE_MISMATCH")
    subprocess.run(["git", "diff", "--check", BASE, "HEAD"], check=True)
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "c1"
        subprocess.run(["git", "worktree", "add", "--detach", str(path), BASE], check=True)
        try:
            subprocess.run([sys.executable, "-B", "tools/check_c1_scope.py"], cwd=path, check=True)
        finally:
            subprocess.run(["git", "worktree", "remove", "--force", str(path)], check=True)
    print("C2_SCOPE_PASS: frozen C.1 and exact local profile consumer delta")


if __name__ == "__main__":
    main()
