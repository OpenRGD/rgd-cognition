"""C.4.2 successor: enforce frozen C.4.1 then exact owner-state review delta."""
import subprocess
import sys
import tempfile
from pathlib import Path

BASE = "8121021343dd678f0348e59027ddd6829cfa45c5"
TREE = "1dca26e600590ce917f38664eafd2d50788828c7"
MODIFIED = {
    "README.md",
    "src/rgd_cognition/conversation.py",
    "src/rgd_cognition/connected_context.py",
    "tools/check_c1_scope.py",
    ".github/workflows/cog-ai-01c1.yml",
}
ADDED = {
    "src/rgd_cognition/owner_context.py",
    "tests_c42/test_owner_context.py",
    "tools/c42_manager_fixture.py",
    "docs/COG-AI-01C4.2-ACTIVE-PROFILE-MODULE-STATE.md",
}


def main():
    subprocess.run(["git", "fetch", "--no-tags", "--depth=1", "origin", BASE], check=True)
    if subprocess.check_output(["git", "rev-parse", BASE + "^{tree}"], text=True).strip() != TREE:
        raise SystemExit("C42_BASE_TREE_MISMATCH")
    fields = subprocess.check_output(["git", "diff", "--no-renames", "--name-status", "-z", BASE, "HEAD"]).decode().split("\0")[:-1]
    expected = {("M", p) for p in MODIFIED} | {("A", p) for p in ADDED}
    if len(fields) != 2 * len(expected) or set(zip(fields[::2], fields[1::2])) != expected:
        raise SystemExit("C42_SCOPE_MISMATCH")
    modes = {}
    for entry in subprocess.check_output(["git", "ls-tree", "-r", "-z", "HEAD"]).decode().split("\0"):
        if entry:
            header, path = entry.split("\t", 1)
            modes[path] = header.split(" ", 1)[0]
    if any(modes.get(path) != "100644" for _, path in expected):
        raise SystemExit("C42_MODE_MISMATCH")
    subprocess.run(["git", "diff", "--check", BASE, "HEAD"], check=True)
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "c4"
        subprocess.run(["git", "worktree", "add", "--detach", str(path), BASE], check=True)
        try:
            subprocess.run([sys.executable, "-B", "tools/check_c1_scope.py"], cwd=path, check=True)
        finally:
            subprocess.run(["git", "worktree", "remove", "--force", str(path)], check=True)
    print("C42_SCOPE_PASS: frozen C.4.1 and exact owner-state review delta")


if __name__ == "__main__":
    main()
