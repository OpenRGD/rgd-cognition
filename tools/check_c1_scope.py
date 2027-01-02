"""C.3 successor: enforce frozen C.2 (including C.1) then exact C.3 delta."""
import subprocess
import sys
import tempfile
from pathlib import Path

BASE = "921bf4c489433d9cee18f2e4558c8bf38f97e3f5"
TREE = "e522062528dd183594ea7e380484343424955276"
MODIFIED = {
    "README.md",
    "src/rgd_cognition/__main__.py",
    "scripts/cog_interactive_playground.py",
    "tools/check_c1_scope.py",
    ".github/workflows/cog-ai-01c1.yml",
}
ADDED = {
    "src/rgd_cognition/conversation.py",
    "tests_c3/test_conversation.py",
    "docs/COG-AI-01C3-CONVERSATION.md",
}


def main():
    subprocess.run(["git", "fetch", "--no-tags", "--depth=1", "origin", BASE], check=True)
    if subprocess.check_output(["git", "rev-parse", BASE + "^{tree}"], text=True).strip() != TREE:
        raise SystemExit("C3_BASE_TREE_MISMATCH")
    fields = subprocess.check_output(["git", "diff", "--no-renames", "--name-status", "-z", BASE, "HEAD"]).decode().split("\0")[:-1]
    expected = {("M", p) for p in MODIFIED} | {("A", p) for p in ADDED}
    if len(fields) != 2 * len(expected) or set(zip(fields[::2], fields[1::2])) != expected:
        raise SystemExit("C3_SCOPE_MISMATCH")
    modes = {}
    for entry in subprocess.check_output(["git", "ls-tree", "-r", "-z", "HEAD"]).decode().split("\0"):
        if entry:
            header, path = entry.split("\t", 1)
            modes[path] = header.split(" ", 1)[0]
    if any(modes.get(path) != "100644" for _, path in expected):
        raise SystemExit("C3_MODE_MISMATCH")
    subprocess.run(["git", "diff", "--check", BASE, "HEAD"], check=True)
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "c2"
        subprocess.run(["git", "worktree", "add", "--detach", str(path), BASE], check=True)
        try:
            subprocess.run([sys.executable, "-B", "tools/check_c1_scope.py"], cwd=path, check=True)
        finally:
            subprocess.run(["git", "worktree", "remove", "--force", str(path)], check=True)
    print("C3_SCOPE_PASS: frozen C.2 and exact foreground conversation delta")


if __name__ == "__main__":
    main()
