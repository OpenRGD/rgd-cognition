"""C.4 successor: enforce frozen C.3 then exact connected context delta."""
import subprocess
import sys
import tempfile
from pathlib import Path

BASE = "ff4e8790fa8c5fe076366cd5491b87a78fef1bc5"
TREE = "dd564b6d3632fa4c928b36a4193f9400a0ecc956"
MODIFIED = {
    "README.md",
    "src/rgd_cognition/conversation.py",
    "tools/check_c1_scope.py",
    ".github/workflows/cog-ai-01c1.yml",
}
ADDED = {
    "src/rgd_cognition/connected_context.py",
    "tests_c4/test_connected_context.py",
    "docs/COG-AI-01C4-CONNECTED-CONTEXT.md",
}


def main():
    subprocess.run(["git", "fetch", "--no-tags", "--depth=1", "origin", BASE], check=True)
    if subprocess.check_output(["git", "rev-parse", BASE + "^{tree}"], text=True).strip() != TREE:
        raise SystemExit("C4_BASE_TREE_MISMATCH")
    fields = subprocess.check_output(["git", "diff", "--no-renames", "--name-status", "-z", BASE, "HEAD"]).decode().split("\0")[:-1]
    expected = {("M", p) for p in MODIFIED} | {("A", p) for p in ADDED}
    if len(fields) != 2 * len(expected) or set(zip(fields[::2], fields[1::2])) != expected:
        raise SystemExit("C4_SCOPE_MISMATCH")
    modes = {}
    for entry in subprocess.check_output(["git", "ls-tree", "-r", "-z", "HEAD"]).decode().split("\0"):
        if entry:
            header, path = entry.split("\t", 1)
            modes[path] = header.split(" ", 1)[0]
    if any(modes.get(path) != "100644" for _, path in expected):
        raise SystemExit("C4_MODE_MISMATCH")
    subprocess.run(["git", "diff", "--check", BASE, "HEAD"], check=True)
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "c3"
        subprocess.run(["git", "worktree", "add", "--detach", str(path), BASE], check=True)
        try:
            subprocess.run([sys.executable, "-B", "tools/check_c1_scope.py"], cwd=path, check=True)
        finally:
            subprocess.run(["git", "worktree", "remove", "--force", str(path)], check=True)
    print("C4_SCOPE_PASS: frozen C.3 and exact owner-local context delta")


if __name__ == "__main__":
    main()
