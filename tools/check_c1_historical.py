"""Run old exact scope checks against their original source, not the new tree."""
import subprocess
import sys
import tempfile
from pathlib import Path

PINS = {
    "release": ("2ecefcfae8f4c0b9e477d602ae434e1a9a90e94e", "tools/check_release_scope.py"),
    "recovery": ("2ecefcfae8f4c0b9e477d602ae434e1a9a90e94e", "tools/check_m31b2r_scope.py"),
    "ri": ("af6240d110650c55418c3b1c31d1574799397baa", "tools/check_release_scope.py"),
}

def main():
    if len(sys.argv) != 2 or sys.argv[1] not in PINS:
        raise SystemExit("HISTORICAL_CHECK_REQUIRED")
    pin, script = PINS[sys.argv[1]]
    subprocess.run(["git", "fetch", "--no-tags", "--depth=1", "origin", pin], check=True)
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "frozen"
        subprocess.run(["git", "worktree", "add", "--detach", str(path), pin], check=True)
        try:
            actual = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=path, text=True).strip()
            if actual != pin:
                raise SystemExit("HISTORICAL_PIN_MISMATCH")
            subprocess.run([sys.executable, "-B", script], cwd=path, check=True)
        finally:
            subprocess.run(["git", "worktree", "remove", "--force", str(path)], check=True)
    print("HISTORICAL_SCOPE_PASS", pin, script)

if __name__ == "__main__":
    main()
