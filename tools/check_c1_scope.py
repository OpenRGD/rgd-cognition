"""Check convergence against exact source blobs, never against a generated manifest."""
import subprocess

RUNTIME = "2ecefcfae8f4c0b9e477d602ae434e1a9a90e94e"
RI = "af6240d110650c55418c3b1c31d1574799397baa"
KNOWLEDGE = "6474e97213ff26da7106b4c878ba8556d8eb3103"
COMMON = "3e745b3c66698d55f0de0914ad6dfe314e90e4b3"
ROOT = "39af2501bb94ce50921b0ed2ea1359fd82d3bcaa"
FIRST = "91fd6ba7254f51bc2313026122758c6f9ca5aec2"
CONFLICTS = {".github/workflows/m21b3a-session-fencing.yml",
             "tools/check_release_scope.py", "tools/release-scope.json"}
WORKFLOW_CHANGES = {".github/workflows/" + n + ".yml" for n in (
    "m21a-stored-grounding", "m21b-live-boundary", "m21b3a-session-fencing", "m31a-inference-architecture", "m31b-provider-lab", "m31b2-native-benchmark", "m31b2r-evidence-recovery", "ri-a5-compatibility"
)}
EDITED = {"README.md", "pyproject.toml", "src/rgd_cognition/__main__.py",
          "scripts/cog_interactive_playground.py"} | WORKFLOW_CHANGES
# Pin the shared RC02A dispatcher and the whitespace-only documentation edits.
RECONCILED = {
    "docs/COG-AI-01B3C2A7-ROUTING-CONSOLIDATION.md": "e83ce0adcc2a117d7796773f1ebeb2924120483e",
    "docs/COG-AI-01C-INTERACTIVE-GROUNDED-COGNITION.md": "d23f12f218751f925387a0f7263eaba3297f146f",
    "tools/check_rc02a_scope.py": "f6e893ca8941296a8c6491b013f0f896b4bb2611",
}
ADDED = {"src/rgd_cognition/local_session.py", "docs/COG-AI-01C1-RUNTIME-KNOWLEDGE.md",
         "tools/check_c1_scope.py", "tools/check_c1_historical.py", "tools/cog_c1_lock.py",
         ".github/workflows/cog-ai-01c1.yml", "tests_c1/test_installed_session.py"}

def tree(ref):
    out = {}
    raw = subprocess.check_output(["git", "ls-tree", "-r", "-z", ref])
    for entry in raw.split(b"\0"):
        if not entry:
            continue
        meta, name = entry.split(b"\t", 1)
        mode, kind, sha = meta.decode().split()
        if kind != "blob":
            raise SystemExit("UNEXPECTED_TREE_KIND")
        out[name.decode()] = (mode, sha)
    return out

def overlay(out, source, base, conflicts):
    if set(base) - set(source):
        raise SystemExit("UNEXPECTED_PARENT_DELETION")
    observed = set()
    for path, entry in source.items():
        if entry == base.get(path):
            continue
        if out.get(path) != base.get(path) and out.get(path) != entry:
            observed.add(path)
            continue
        out[path] = entry
    if observed != conflicts:
        raise SystemExit("PARENT_CONFLICT_SET_MISMATCH: " + repr(observed))

def main():
    for pin in (RUNTIME, RI, KNOWLEDGE, COMMON, ROOT, FIRST):
        subprocess.run(["git","fetch","--no-tags","--depth=1","origin",pin], check=True)
    raw = subprocess.check_output(["git", "cat-file", "-p", FIRST], text=True)
    parents = [line.split()[1] for line in raw.split("\n\n", 1)[0].splitlines() if line.startswith("parent ")]
    if parents != [RUNTIME, RI, KNOWLEDGE]:
        raise SystemExit("CONVERGENCE_PARENT_MISMATCH")
    expected = tree(RUNTIME)
    overlay(expected, tree(RI), tree(COMMON), CONFLICTS)
    overlay(expected, tree(KNOWLEDGE), tree(ROOT), set())
    actual = tree("HEAD")
    historical = {p for p in expected if p.startswith(".github/workflows/cog-ai-") and p.endswith(".yml")}
    if any(actual.get(p) != ("100644", oid) for p, oid in RECONCILED.items()):
        raise SystemExit("C1_RECONCILIATION_BLOB_MISMATCH")
    allowed = EDITED | historical | set(RECONCILED)
    changed = {p for p in expected if expected[p] != actual.get(p)}
    if set(expected) - set(actual) or set(actual) - set(expected) != ADDED or changed != allowed:
        raise SystemExit("CONVERGENCE_SCOPE_MISMATCH " + repr(sorted(changed ^ allowed)))
    if any(actual[p][0] != "100644" for p in ADDED | allowed):
        raise SystemExit("CONVERGENCE_MODE_MISMATCH")
    print("C1_SOURCE_SCOPE_PASS", len(actual), "files;", len(changed), "reviewed changes")
    subprocess.run(["git","diff","--check",RUNTIME,"HEAD"],check=True)

if __name__ == "__main__":
    main()
