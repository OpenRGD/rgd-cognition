"""Record actual candidate wheel closure; output is not an admission decision."""
import hashlib
import json
import platform
import re
import sys
from email.parser import BytesParser
from pathlib import Path
from zipfile import ZipFile

def canonical(name):
    return re.sub(r"[-_.]+", "-", name).lower()

def main():
    if len(sys.argv) != 4 or sys.argv[3] not in ("foundation", "knowledge"):
        raise SystemExit("usage: cog_c1_lock.py WHEELHOUSE OUTPUT TARGET")
    root, out = map(Path, sys.argv[1:3])
    target = sys.argv[3]
    rows = {}
    for wheel in sorted(root.glob("*.whl")):
        if not wheel.is_file() or wheel.is_symlink():
            raise SystemExit("NONREGULAR_WHEEL")
        with ZipFile(wheel) as z:
            files = [p for p in z.namelist() if p.endswith(".dist-info/METADATA")]
            if len(files) != 1:
                raise SystemExit("WHEEL_METADATA_INVENTORY")
            meta = BytesParser().parsebytes(z.read(files[0]))
        name, version = canonical(meta["Name"]), meta["Version"]
        if name in rows or not re.fullmatch(r"[a-z0-9][a-z0-9-]*",name) or not re.fullmatch(r"[A-Za-z0-9.!+_-]+",version):
            raise SystemExit("WHEEL_NAME_OR_VERSION")
        sha = hashlib.sha256(wheel.read_bytes()).hexdigest()
        tags = wheel.stem.rsplit("-", 3)[1:]
        if len(tags)!=3:
            raise SystemExit("WHEEL_TAGS")
        rows[name] = dict(name=name, version=version, filename=wheel.name,
                          bytes=wheel.stat().st_size, sha256=sha, python_tag=tags[0],
                          abi_tag=tags[1], platform_tag=tags[2],
                          requires_python=meta.get("Requires-Python"),
                          requires_dist=meta.get_all("Requires-Dist", []))
    if "rgd-cognition" not in rows or rows.get("jsonschema",{}).get("version")!="4.26.0":
        raise SystemExit("ROOT_WHEEL_OR_JSONSCHEMA_PIN")
    if target=="knowledge":
        expected = {"onnxruntime":"1.31.1", "tokenizers":"0.22.1",
                    "numpy":"2.3.5", "json5":"0.12.1", "rgd":"0.1.1"}
        if any(rows.get(name,{}).get("version")!=version for name,version in expected.items()):
            raise SystemExit("KNOWLEDGE_OR_CORE_CLOSURE")
    elif "rgd" in rows or {"onnxruntime","tokenizers","numpy","json5"} & rows.keys():
        raise SystemExit("FOUNDATION_CLOSURE_SCOPE")
    out.mkdir(parents=True,exist_ok=True)
    lines = []
    for name,row in sorted(rows.items()):
        extra = "[knowledge]" if name=="rgd-cognition" and target=="knowledge" else ""
        lines.append(f"{name}{extra}=={row['version']} --hash=sha256:{row['sha256']}")
    (out/"requirements.lock").write_text("\n".join(lines)+"\n")
    (out/"wheel-inventory.json").write_text(json.dumps({
        "target":target, "python":platform.python_version(), "implementation":platform.python_implementation(),
        "platform":platform.platform(), "architecture":platform.machine(),
        "libc":platform.libc_ver(), "admission":"CANDIDATE_ONLY",
        "core_source_commit":"afe1a831b950a4e6560f0285a0103fc4eaa343b7" if target=="knowledge" else None,
        "core_source_root":"sha256:c049dc3fb91c19e668ef0d35b9b40d9052caf1a458b1a108d58b1896189dd5f9" if target=="knowledge" else None,
        "wheels":[rows[k] for k in sorted(rows)]
    },sort_keys=True,indent=2)+"\n")
    print("C1_LOCK_CANDIDATE",target,len(rows))

if __name__ == "__main__":
    main()
