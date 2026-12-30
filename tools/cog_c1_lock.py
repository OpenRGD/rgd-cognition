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
    if target=="knowledge" and not {"onnxruntime","tokenizers","numpy","json5"} <= rows.keys():
        raise SystemExit("KNOWLEDGE_CLOSURE")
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
        "wheels":[rows[k] for k in sorted(rows)]
    },sort_keys=True,indent=2)+"\n")
    print("C1_LOCK_CANDIDATE",target,len(rows))

if __name__ == "__main__":
    main()
