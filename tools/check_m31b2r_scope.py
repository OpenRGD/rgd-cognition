"""Exact M3.1B.2R diagnostic delta; preserve original comparison."""
import subprocess
BASE = "15aad68016c31a98a253271d9ecd1014d240d100"
TREE = "980e3868f8d562a02467816222ea1677c29406f1"
ADDED = {"tools/provider_lab/recovery_evidence.py", "tools/provider_lab/diagnostic_native.py", "tools/provider_lab/run_recovery.sh", "tests_m3_native_recovery/test_recovery.py", "docs/COG-M3-1B2R-PROCESS-BUDGET-AND-EVIDENCE.md", ".github/workflows/m31b2r-evidence-recovery.yml", "tools/check_m31b2r_scope.py"}
MODIFIED = {"tools/check_m31b2_scope.py", ".github/workflows/m31b2-native-benchmark.yml", "tools/release-scope.json", "tools/check_release_scope.py"}
subprocess.run(["git","fetch","--no-tags","--depth=1","origin",BASE],check=True)
if subprocess.check_output(["git","rev-parse",BASE+"^{tree}"],text=True).strip()!=TREE:
    raise SystemExit("M31B2R_BASE_TREE_MISMATCH")
fields=subprocess.check_output(["git","diff","--no-renames","--name-status","-z",BASE,"HEAD"]).decode().split("\0")[:-1]
expected={("A",p) for p in ADDED}|{("M",p) for p in MODIFIED}
if len(fields)!=2*len(expected) or set(zip(fields[::2],fields[1::2]))!=expected:
    raise SystemExit("M31B2R_SCOPE_MISMATCH")
subprocess.run(["git","diff","--check",BASE,"HEAD"],check=True)
print("M31B2R_SCOPE_PASS: recovery/diagnostics only; previous runner, prompt, models, package unchanged.")
