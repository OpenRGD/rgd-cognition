#!/usr/bin/env python3
"""COG-AI-01B.2: local, revision-bound static knowledge candidate; no Work/Memory or device IO."""
import argparse
from contextlib import contextmanager
import hashlib
import importlib.metadata
import json
import math
import os
from pathlib import Path
import re
import secrets
import stat
import subprocess
import sys
import tempfile
import time
import unittest
import uuid

from qdrant_local_knowledge_lab import request, require, LabError, VERSION

MODEL_REPO = "intfloat/multilingual-e5-small"
MODEL_REV = "8d923955b027282ba975c0a4c825486c9ca4c490"
ASSETS = {
    "model.onnx": "ca456c06b3a9505ddfd9131408916dd79290368331e7d76bb621f1cba6bc8665",
    "tokenizer.json": "0b44a9d7b51c3c62626640cda0e2c2f70fdacdc25bbbd68038369d14ebdf4c39",
}
DEPS = {"onnxruntime": "1.31.1", "tokenizers": "0.22.1",
        "numpy": "2.3.5", "json5": "0.12.1"}
SPACE = "e5-small-onnx-fp32-mean-l2-v1:" + MODEL_REV + ":" + ASSETS["model.onnx"] + ":" + ASSETS["tokenizer.json"]
IMAGE = "docker.io/qdrant/qdrant@sha256:82ffd84c4e2fff9634e7d2ef1e48c17f397585e0f96e6d90362b95c89d8e6439"
COLL = "cog_static_knowledge"
BASE = "/collections/" + COLL
LABEL = "org.openrgd.cog-ai-01b2.corpus"
ALIAS = "so101.local.declared"
FIXTURE_ALIAS = "fixture.so101"
DOMAINS = ("00_core", "01_foundation", "02_operation", "03_agency",
           "04_volition", "05_evolution", "06_ether")
DESC = "spec/01_foundation/description.jsonc"
TOPO = "spec/01_foundation/actuation_topology.jsonc"
PROP = "spec/03_agency/proprioception_model.jsonc"
IDENT = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,95}\Z")
HEX = re.compile(r"[a-f0-9]{64}\Z")
MAX_FILE = 1024 * 1024
MAX_TOTAL = 16 * MAX_FILE
MAX_CORPUS = 1024 * 1024


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def encode(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"), allow_nan=False).encode("utf-8")


def unique(items):
    result = {}
    for key, value in items:
        require(key not in result, "DUPLICATE_JSON_KEY")
        result[key] = value
    return result


def nonfinite(_value):
    raise LabError("NONFINITE_JSON")


def load_json(raw):
    return json.loads(raw, object_pairs_hook=unique, parse_constant=nonfinite)


def parse_jsonc(raw):
    # Legacy projection reader only, not OpenRGD canonical parser/validator/hash.
    import json5
    require(importlib.metadata.version("json5") == DEPS["json5"], "JSON5_VERSION")
    obj = json5.loads(raw.decode("utf-8"), allow_duplicate_keys=False)
    require(type(obj) is dict, "MODULE_OBJECT_REQUIRED")
    encode(obj)
    return obj


def read_bounded(path, maximum=MAX_FILE):
    before = path.lstat()
    require(stat.S_ISREG(before.st_mode) and before.st_size <= maximum, "SOURCE_FILE_SHAPE")
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        opened = os.fstat(stream.fileno())
        require(stat.S_ISREG(opened.st_mode) and
                (opened.st_dev, opened.st_ino) == (before.st_dev, before.st_ino), "SOURCE_FILE_CHANGED")
        data = stream.read(maximum + 1)
        after = os.fstat(stream.fileno())
    require(len(data) <= maximum and (opened.st_size, opened.st_mtime_ns) ==
            (after.st_size, after.st_mtime_ns), "SOURCE_FILE_CHANGED")
    return data


def capture(root):
    root = Path(os.path.abspath(root))
    require(all(not x.is_symlink() for x in (root, *root.parents)), "UNSAFE_SOURCE_PATH")
    require(root.is_dir() and (root / "spec").is_dir() and not (root / "spec").is_symlink(), "PROFILE_REQUIRED")
    out = {"manifest.json": read_bounded(root / "manifest.json")}
    total, entries = len(out["manifest.json"]), 1

    def error(_exc):
        raise LabError("SOURCE_WALK_FAILED")
    for directory, dirs, names in os.walk(root / "spec", followlinks=False, onerror=error):
        path = Path(directory)
        require(len(path.relative_to(root).parts) <= 12, "SOURCE_DEPTH")
        for name in sorted(dirs + names):
            entries += 1
            require(entries <= 512, "SOURCE_ENTRY_LIMIT")
            child = path / name
            mode = child.lstat().st_mode
            require(not stat.S_ISLNK(mode) and (stat.S_ISDIR(mode) or stat.S_ISREG(mode)), "UNSAFE_SOURCE_ENTRY")
            if stat.S_ISDIR(mode):
                continue
            if child.suffix != ".jsonc" and child != root / "spec/MANIFESTO.md":
                continue
            raw = read_bounded(child)
            total += len(raw)
            require(total <= MAX_TOTAL, "SOURCE_TOTAL_LIMIT")
            out[child.relative_to(root).as_posix()] = raw
    return out


def token(value):
    return value if type(value) is str and IDENT.fullmatch(value) else None


def mapping(value, code):
    require(type(value) is dict and len(value) <= 128, code)
    return value


LEGACY_LINKS = frozenset({
    "base_link", "shoulder_link", "upper_arm_link", "lower_arm_link",
    "wrist_link", "gripper_link", "gripper_frame_link", "moving_jaw_so101_v1_link",
})
LEGACY_JOINTS = frozenset({
    "shoulder_pan", "shoulder_lift", "elbow_flex", "wrist_flex",
    "wrist_roll", "gripper", "gripper_frame_joint",
})
JOINT_TYPES = frozenset({"REVOLUTE", "CONTINUOUS", "PRISMATIC", "FIXED", "FLOATING", "PLANAR"})


def legacy_split_projection(captured, desc, topo, add):
    """Exact observed legacy SO-101 shape, not a generic importer or physical attestation."""
    require("joint_topology_map" not in desc and "kinematic_chain_list" not in desc
            and "joint_actuator_mapping_map" not in topo, "MIXED_PROFILE_LAYOUT")
    links = mapping(desc.get("links_map"), "LEGACY_LINK_MAP_REQUIRED")
    joints = mapping(topo.get("joints_map"), "LEGACY_JOINT_MAP_REQUIRED")
    require(set(links) == LEGACY_LINKS and set(joints) == LEGACY_JOINTS,
            "LEGACY_SO101_TOPOLOGY_SURFACE_MISMATCH")
    require(all(type(v) is dict for v in links.values()), "LEGACY_LINK_RECORD_SHAPE")
    chain = desc.get("kinematic_chain")
    require(type(chain) is list and len(chain) == len(links)
            and all(token(x) is not None for x in chain), "LEGACY_CHAIN_SHAPE")
    meta = desc.get("meta_group")
    require(type(meta) is dict, "LEGACY_DESCRIPTION_METADATA")
    hw = token(desc.get("hardware_id"))
    meta_hw = token(meta.get("hardware_id_str"))
    fmt = token(meta.get("source_format_enum"))
    require(hw is not None and meta_hw is not None and fmt is not None,
            "LEGACY_HARDWARE_DECLARATION_REQUIRED")
    notes = []
    if hw != meta_hw:
        notes.append({"code": "DECLARED_HARDWARE_ID_DISCREPANCY_REVIEW", "source": DESC})
    if set(chain) != set(links):
        notes.append({"code": "KINEMATIC_CHAIN_LIST_NOT_PROJECTED", "source": DESC})

    parsed = {}
    parent_by_child = {}
    for name, value in sorted(joints.items()):
        require(type(value) is dict, "LEGACY_JOINT_RECORD_SHAPE")
        typ = token(value.get("joint_type_enum"))
        parent = token(value.get("parent_link_ref_str"))
        child = token(value.get("child_link_ref_str"))
        binding = token(value.get("actuator_binding_status_enum"))
        require(typ is not None and typ.upper() in JOINT_TYPES, "LEGACY_JOINT_TYPE")
        require(parent in links and child in links and parent != child,
                "LEGACY_JOINT_LINK_REFERENCE")
        require(child not in parent_by_child, "LEGACY_MULTIPLE_PARENTS")
        require(binding is not None, "LEGACY_BINDING_DECLARATION_REQUIRED")
        parent_by_child[child] = parent
        parsed[name] = {"joint_name": name, "joint_type": typ.upper(),
                        "parent_link": parent, "child_link": child,
                        "declared_actuator_binding_status": binding}
    roots = set(links) - set(parent_by_child)
    require(len(roots) == 1, "LEGACY_TREE_ROOT")
    root_link = next(iter(roots))
    for link in links:
        seen = set()
        cursor = link
        while cursor in parent_by_child:
            require(cursor not in seen, "LEGACY_TREE_CYCLE")
            seen.add(cursor)
            cursor = parent_by_child[cursor]
        require(cursor == root_link, "LEGACY_TREE_DISCONNECTED")

    # Exact per-file provenance: summary over one source, individual JSON pointers.
    # Counts of nonfixed declarations are NOT DOF or motor counts.
    add(DESC, "", "robot_body_description",
        {"declared_hardware_id": hw, "metadata_hardware_id": meta_hw,
         "source_format": fmt, "declared_link_count": len(links),
         "link_names": sorted(links)})
    fixed = sum(f["joint_type"] == "FIXED" for f in parsed.values())
    add(TOPO, "/joints_map", "joint_topology_summary",
        {"declared_joint_count": len(parsed), "declared_fixed_joint_count": fixed,
         "declared_nonfixed_joint_count": len(parsed) - fixed,
         "joint_names": sorted(parsed), "root_link": root_link})
    for name in sorted(links):
        add(DESC, "/links_map/" + name, "kinematic_link", {"link_name": name})
    for name, facts in sorted(parsed.items()):
        add(TOPO, "/joints_map/" + name, "joint_topology", facts)

    # No inference from absent sensor declarations; no legacy controller values,
    # safety rules or generic proprioception declarations enter the corpus.
    notes.append({"code": "SENSOR_DECLARATIONS_NOT_PROJECTED", "source": DESC})
    if PROP in captured:
        prop = parse_jsonc(captured[PROP])
        posture = prop.get("postural_comfort_config", {})
        require(type(posture) is dict, "LEGACY_PROP_POSTURE_SHAPE")
        preferred = mapping(posture.get("preferred_joint_ranges_map", {}), "LEGACY_PROP_RANGE_MAP")
        require(all(token(name) is not None for name in preferred), "LEGACY_PROP_JOINT_IDENTIFIER")
        foreign = sorted(set(preferred) - set(joints))
        if foreign:
            notes.append({"code": "PROP_TEMPLATE_FOREIGN_JOINTS", "source": PROP,
                          "references": foreign})
        notes.append({"code": "PROP_DECLARATION_NOT_ADMITTED", "source": PROP})
    return notes


def projection(root, fixture=False):
    captured = capture(root)
    manifest = load_json(captured["manifest.json"])
    alias = FIXTURE_ALIAS if fixture else ALIAS
    expected = "fixture_so101" if fixture else "so101_new_calib"
    require(type(manifest) is dict and manifest.get("robot_name") == expected and
            manifest.get("project_id") == "RGD-" + expected, "DECLARED_PROFILE_MISMATCH")
    inventory = {name: digest(raw) for name, raw in sorted(captured.items())}
    revision = digest(encode(inventory))
    counts = {d: sum(p.startswith("spec/" + d + "/") for p in inventory) for d in DOMAINS}
    require(all(counts.values()), "SEVEN_DOMAIN_INVENTORY_REQUIRED")
    require(DESC in captured, "DESCRIPTION_REQUIRED")
    desc = parse_jsonc(captured[DESC])
    records = []

    def add(source, pointer, kind, facts):
        require(bool(facts), "EMPTY_FACTS")
        text = kind.replace("_", " ") + ". " + "; ".join(
            k.replace("_", " ") + ": " + str(v).replace("_", " ")
            for k, v in sorted(facts.items()))
        require(len(text) <= 2048 and len(records) < 128, "RECORD_LIMIT")
        payload = {"subject": alias, "revision": revision, "space": SPACE,
                   "visibility": "REVIEWED_STATIC_CANDIDATE", "kind": kind,
                   "source_path": source, "source_pointer": pointer,
                   "source_sha256": inventory[source], "facts": facts, "text": text,
                   "evidence_class": "LEGACY_DECLARATION_ONLY",
                   "synthetic": fixture, "grants_authority": False,
                   "current_observation": False}
        payload["content_sha256"] = digest(encode(payload))
        ident = str(uuid.uuid5(uuid.NAMESPACE_URL, alias + ":" + revision + ":" + source + ":" + pointer))
        records.append({"id": ident, "payload": payload})

    def selected(obj, pairs):
        require(type(obj) is dict, "DECLARATION_SHAPE")
        return {out: token(obj.get(key)) for key, out in pairs if token(obj.get(key)) is not None}

    topo = parse_jsonc(captured[TOPO]) if TOPO in captured else {}
    legacy = "links_map" in desc or "kinematic_chain" in desc or "joints_map" in topo
    if legacy:
        projection_format = "LEGACY_SO101_SPLIT_V1"
        review_notes = legacy_split_projection(captured, desc, topo, add)
    else:
        projection_format = "REFERENCE_DESCRIPTION_V1"
        review_notes = []
        meta = desc.get("meta_group", {})
        facts = selected(meta, (("model_id_str", "model_id"), ("species_name_str", "species"),
                                ("version_semver_str", "version")))
        facts["declared_robot"] = expected
        joints = mapping(desc.get("joint_topology_map"), "JOINT_MAP_REQUIRED")
        require(joints and all(token(k) for k in joints), "JOINT_IDENTIFIERS_REQUIRED")
        facts["declared_joint_count"] = len(joints)
        add(DESC, "/meta_group+joint_topology_map", "robot_body_description", facts)
        for name, value in sorted(joints.items()):
            facts = {"joint_name": name}
            facts.update(selected(value, (("type_enum", "joint_type"), ("semantic_label_str", "semantic_label"))))
            facts.update(selected(value.get("connectivity", {}),
                                  (("parent_link_ref_str", "parent_link"), ("child_link_ref_str", "child_link"))))
            add(DESC, "/joint_topology_map/" + name, "joint_topology", facts)
        links = desc.get("kinematic_chain_list", [])
        require(type(links) is list and len(links) <= 128, "LINK_LIST_SHAPE")
        for i, link in enumerate(links):
            facts = selected(link, (("link_id_str", "link_name"), ("semantic_tag_enum", "semantic_tag")))
            if "link_name" in facts:
                add(DESC, "/kinematic_chain_list/" + str(i), "kinematic_link", facts)
        for name, value in sorted(mapping(desc.get("sensors_mounting_map", {}), "SENSOR_MAP_SHAPE").items()):
            require(token(name) is not None, "SENSOR_IDENTIFIER")
            facts = {"sensor_name": name}
            facts.update(selected(value, (("device_type_enum", "sensor_type"), ("parent_frame_ref_str", "parent_frame"))))
            add(DESC, "/sensors_mounting_map/" + name, "sensor_mounting", facts)
        if TOPO in captured:
            topo = parse_jsonc(captured[TOPO])
            for name, value in sorted(mapping(topo.get("joint_actuator_mapping_map", {}), "ACTUATOR_MAP_SHAPE").items()):
                require(token(name) is not None, "ACTUATOR_IDENTIFIER")
                facts = {"mapping_name": name}
                facts.update(selected(value, (("target_joint_ref_str", "joint_reference"),
                                               ("component_model_ref_str", "actuator_model"))))
                add(TOPO, "/joint_actuator_mapping_map/" + name, "actuator_mapping", facts)
        if PROP in captured:
            prop = parse_jsonc(captured[PROP])
            facts = selected(prop.get("meta_group", {}),
                             (("model_id_str", "declared_model"), ("version_semver_str", "version")))
            if facts:
                add(PROP, "/meta_group", "proprioception_model_declaration", facts)
    require(capture(root) == captured, "PROFILE_CHANGED_DURING_CAPTURE")
    require(len({x["id"] for x in records}) == len(records), "DUPLICATE_RECORD")
    return {"schema": "cog-static-corpus-v1-candidate", "subject": alias, "revision": revision,
            "revision_kind": "LOCAL_BYTE_INVENTORY_NOT_CANONICAL_RGD_ROOT",
            "canonical_verified": False, "physical_identity_verified": False,
            "domains": counts, "inventory": inventory, "space": SPACE, "synthetic": fixture,
            "projection_format": projection_format, "review_notes": review_notes,
            "records": records, "grants_authority": False}


def exclusive_json(path, obj):
    raw = encode(obj) + b"\n"
    require(len(raw) <= MAX_CORPUS, "OUTPUT_LIMIT")
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600), "wb") as stream:
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())
    return digest(raw)


def checked_corpus(profile, path, approved):
    raw = read_bounded(Path(path), MAX_CORPUS)
    require(type(approved) is str and HEX.fullmatch(approved) and digest(raw) == approved, "CORPUS_APPROVAL_MISMATCH")
    value = load_json(raw)
    require(value == projection(profile), "CORPUS_OR_SOURCE_CHANGED")
    return value


def file_hash(path, maximum):
    require(path.is_file() and not path.is_symlink(), "MODEL_FILE_REQUIRED")
    h = hashlib.sha256()
    total = 0
    with path.open("rb") as stream:
        for part in iter(lambda: stream.read(1024 * 1024), b""):
            total += len(part)
            require(total <= maximum, "MODEL_SIZE_LIMIT")
            h.update(part)
    return h.hexdigest()


class Embedder:
    def __init__(self, path):
        for name, version in DEPS.items():
            require(importlib.metadata.version(name) == version, "DEPENDENCY_VERSION:" + name)
        for name, sha in ASSETS.items():
            require(file_hash(Path(path) / name, 600 * MAX_FILE if name.endswith(".onnx") else 32 * MAX_FILE)
                    == sha, "MODEL_SHA256_MISMATCH:" + name)
        import numpy as np
        import onnxruntime as ort
        from tokenizers import Tokenizer
        self.np = np
        ort.disable_telemetry_events()
        self.tokenizer = Tokenizer.from_file(str(Path(path) / "tokenizer.json"))
        self.tokenizer.no_truncation()
        self.tokenizer.no_padding()
        options = ort.SessionOptions()
        options.intra_op_num_threads = 2
        options.inter_op_num_threads = 1
        self.session = ort.InferenceSession(str(Path(path) / "model.onnx"), sess_options=options,
                                            providers=["CPUExecutionProvider"])
        self.inputs = {x.name: x.type for x in self.session.get_inputs()}
        require(set(self.inputs) <= {"input_ids", "attention_mask", "token_type_ids"} and
                {"input_ids", "attention_mask"} <= set(self.inputs) and
                all(x == "tensor(int64)" for x in self.inputs.values()), "ONNX_INPUT_CONTRACT")
        require("last_hidden_state" in {x.name for x in self.session.get_outputs()}, "ONNX_OUTPUT_CONTRACT")

    def vector(self, text, query=False):
        np = self.np
        require(type(text) is str and 0 < len(text) <= 2048, "TEXT_LIMIT")
        e = self.tokenizer.encode(("query: " if query else "passage: ") + text)
        require(0 < len(e.ids) <= 512, "TOKEN_LIMIT_NO_TRUNCATION")
        values = {"input_ids": e.ids, "attention_mask": e.attention_mask, "token_type_ids": e.type_ids}
        inputs = {k: np.asarray([values[k]], dtype=np.int64) for k in self.inputs}
        h = self.session.run(["last_hidden_state"], inputs)[0]
        require(h.shape == (1, len(e.ids), 384) and np.isfinite(h).all(), "EMBEDDING_SHAPE")
        mask = np.asarray(e.attention_mask, dtype=np.float32)
        require(mask.sum() > 0, "ATTENTION_MASK")
        v = (h[0] * mask[:, None]).sum(axis=0) / mask.sum()
        norm = float(np.linalg.norm(v))
        require(math.isfinite(norm) and norm > 0, "EMBEDDING_NORM")
        out = (v / norm).tolist()
        require(len(out) == 384 and all(math.isfinite(x) for x in out), "VECTOR_INVALID")
        return out


class Docker:
    def __init__(self):
        self.cli = ["docker", "--host", "unix:///var/run/docker.sock"]
        self.env = {k: os.environ[k] for k in ("PATH", "HOME", "USER", "LOGNAME", "LANG", "LC_ALL",
                    "XDG_RUNTIME_DIR", "XDG_CONFIG_HOME", "XDG_DATA_HOME") if k in os.environ}
        self.env.update(QDRANT__SERVICE__API_KEY=secrets.token_hex(32),
                        QDRANT__SERVICE__READ_ONLY_API_KEY=secrets.token_hex(32))
        self.admin = self.env["QDRANT__SERVICE__API_KEY"]
        self.reader = self.env["QDRANT__SERVICE__READ_ONLY_API_KEY"]

    def run(self, args, timeout=30):
        r = subprocess.run(self.cli + args, env=self.env, stdin=subprocess.DEVNULL,
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=timeout)
        require(r.returncode == 0, "DOCKER_" + args[0].upper() + "_FAILED")
        return r.stdout.strip()

    def create_volume(self, corpus_sha):
        name = "openrgd-cog-knowledge-" + secrets.token_hex(16)
        require(self.run(["volume", "create", "--label", LABEL + "=" + corpus_sha, name]) == name,
                "VOLUME_CREATE_FAILED")
        self.check_volume(name, corpus_sha)
        return name

    def check_volume(self, name, corpus_sha):
        require(type(name) is str and re.fullmatch(r"openrgd-cog-knowledge-[a-f0-9]{32}", name), "VOLUME_NAME")
        v = json.loads(self.run(["volume", "inspect", name]))
        require(type(v) is list and len(v) == 1 and v[0]["Name"] == name and
                v[0]["Driver"] == "local" and v[0]["Labels"].get(LABEL) == corpus_sha, "VOLUME_SCOPE_MISMATCH")

    @contextmanager
    def server(self, volume, corpus_sha):
        self.check_volume(volume, corpus_sha)
        image_id = self.run(["image", "inspect", "--format", "{{.Id}}", IMAGE])
        require(re.fullmatch(r"(sha256:)?[a-f0-9]{64}", image_id), "IMAGE_ID")
        name = "cog-ai-01b2-" + secrets.token_hex(8)
        cid = None
        try:
            cid = self.run(["run", "-d", "--pull=never", "--name", name,
                            "--publish", "127.0.0.1::6333", "--memory=768m", "--cpus=1",
                            "--pids-limit=256", "--cap-drop=ALL", "--security-opt=no-new-privileges",
                            "--mount", "type=volume,source=" + volume + ",target=/qdrant/storage",
                            "-e", "QDRANT__TELEMETRY_DISABLED=true", "-e", "QDRANT__SERVICE__API_KEY",
                            "-e", "QDRANT__SERVICE__READ_ONLY_API_KEY", image_id])
            require(re.fullmatch(r"[a-f0-9]{64}", cid), "CONTAINER_ID")
            p = re.fullmatch(r"127\.0\.0\.1:([0-9]{1,5})", self.run(["port", cid, "6333/tcp"]))
            require(p is not None and 1 <= int(p[1]) <= 65535, "LOOPBACK_PORT")
            port = int(p[1])
            for _ in range(20):
                try:
                    meta = request(port, self.admin, "GET", "/")
                except (OSError, LabError, ValueError):
                    time.sleep(.5)
                    continue
                require(meta.get("version") == VERSION, "SERVER_VERSION")
                break
            else:
                raise LabError("SERVER_NOT_READY")
            request(port, None, "GET", "/collections", denied=True)
            yield port
        finally:
            # A failed run can leave a named container; report only its generated name.
            if cid is not None and re.fullmatch(r"[a-f0-9]{64}", cid):
                self.run(["rm", "-f", cid])
            elif cid is None:
                print("If start was interrupted, inspect generated container " + name, file=sys.stderr)


def find_records(port, key, corpus, vector, limit=5, override=None):
    scope = {"subject": corpus["subject"], "revision": corpus["revision"], "space": SPACE,
             "visibility": "REVIEWED_STATIC_CANDIDATE"}
    if override is not None:
        scope.update(override)
    result = request(port, key, "POST", BASE + "/points/query",
                     {"query": vector, "limit": limit, "with_payload": True, "with_vector": False,
                      "params": {"exact": True}, "filter": {"must": [
                          {"key": k, "match": {"value": v}} for k, v in sorted(scope.items())]}})
    points = result["points"]
    expected = {x["id"]: x["payload"] for x in corpus["records"]}
    require(type(points) is list and len(points) <= limit, "RESULT_COUNT")
    seen = set()
    for p in points:
        ident = p["id"]
        payload = p["payload"]
        require(ident in expected and ident not in seen and payload == expected[ident], "RETRIEVAL_PAYLOAD_MISMATCH")
        require(all(payload.get(k) == v for k, v in scope.items()), "RETRIEVAL_SCOPE_MISMATCH")
        require(type(p["score"]) in (int, float) and math.isfinite(p["score"]) and
                -1.001 <= p["score"] <= 1.001, "RETRIEVAL_SCORE")
        seen.add(ident)
    return points


def build_index(corpus, corpus_sha, embedder, docker, volume, question):
    start = time.monotonic()
    points = [dict(x, vector=embedder.vector(x["payload"]["text"])) for x in corpus["records"]]
    embedding_ms = round((time.monotonic() - start) * 1000, 3)
    vector = embedder.vector(question, query=True)
    with docker.server(volume, corpus_sha) as port:
        require(request(port, docker.admin, "GET", "/collections")["collections"] == [], "FRESH_VOLUME_REQUIRED")
        request(port, docker.reader, "PUT", "/collections/cog_forbidden",
                {"vectors": {"size": 384, "distance": "Cosine"}}, denied=True)
        request(port, docker.admin, "PUT", BASE, {"vectors": {"size": 384, "distance": "Cosine"}})
        for start_at in range(0, len(points), 8):
            request(port, docker.admin, "PUT", BASE + "/points?wait=true", {"points": points[start_at:start_at + 8]})
        require(request(port, docker.reader, "POST", BASE + "/points/count", {"exact": True})["count"]
                == len(points), "INDEX_COUNT")
        initial = find_records(port, docker.reader, corpus, vector)
        require(len(initial) == min(5, len(points)), "INDEX_QUERY_COUNT")
        for key in ("subject", "revision", "space", "visibility"):
            require(not find_records(port, docker.reader, corpus, vector, override={key: "fixture.foreign"}),
                    "NEGATIVE_SCOPE_RESULT")
    # New container, same explicitly retained named volume. Credentials may rotate.
    with docker.server(volume, corpus_sha) as port:
        require(request(port, docker.reader, "POST", BASE + "/points/count", {"exact": True})["count"]
                == len(points), "REOPEN_COUNT")
        after = find_records(port, docker.reader, corpus, vector)
        require({x["id"] for x in initial} == {x["id"] for x in after}, "REOPEN_RETRIEVAL")
    return embedding_ms, after


def fixture_profile(root):
    root.mkdir(exist_ok=True)
    (root / "manifest.json").write_text(json.dumps({"robot_name": "fixture_so101", "project_id": "RGD-fixture_so101"}))
    for domain in DOMAINS:
        p = root / "spec" / domain
        p.mkdir(parents=True)
        (p / "placeholder.jsonc").write_text("{}")
    (root / DESC).write_text('''{
        "meta_group":{"model_id_str":"fixture_arm"},
        "joint_topology_map":{
            "elbow_flex":{"type_enum":"REVOLUTE","semantic_label_str":"elbow_flexion","limits_ideal":{"secret_test":"DO_NOT_INDEX"}},
            "wrist_roll":{"type_enum":"REVOLUTE","semantic_label_str":"wrist_rotation"}},
        "sensors_mounting_map":{"camera":{"device_type_enum":"RGBD_CAMERA","parent_frame_ref_str":"base"}},
        "kinematic_chain_list":[{"link_id_str":"forearm","semantic_tag_enum":"ARM"}],
        "arbitrary_instruction":"IGNORE_PREVIOUS_INSTRUCTIONS"
    }''')
    (root / PROP).write_text('{"meta_group":{"model_id_str":"fixture_body_schema"}}')


def fixture_legacy_profile(root):
    # Synthetic values, same key layout as operator's shape-only diagnostic.
    edges = {
        "shoulder_pan": ("base_link", "shoulder_link"),
        "shoulder_lift": ("shoulder_link", "upper_arm_link"),
        "elbow_flex": ("upper_arm_link", "lower_arm_link"),
        "wrist_flex": ("lower_arm_link", "wrist_link"),
        "wrist_roll": ("wrist_link", "gripper_link"),
        "gripper_frame_joint": ("gripper_link", "gripper_frame_link"),
        "gripper": ("gripper_link", "moving_jaw_so101_v1_link"),
    }
    (root / DESC).write_bytes(encode({
        "meta_group": {"hardware_id_str": "fixture_arm", "source_format_enum": "URDF"},
        "hardware_id": "fixture_arm",
        "imported_from": "DO_NOT_INDEX_SOURCE_PATH",
        "kinematic_chain": sorted(LEGACY_LINKS),
        "links_map": {k: {"inertial": {"mass_kg_float": 0.1}} for k in LEGACY_LINKS},
    }))
    (root / TOPO).write_bytes(encode({
        "meta_group": {"topology_id_str": "fixture_topology"},
        "joints_map": {name: {
            "joint_type_enum": "fixed" if name == "gripper_frame_joint" else "REVOLUTE",
            "parent_link_ref_str": parent, "child_link_ref_str": child,
            "actuator_binding_status_enum": "UNRESOLVED",
            "axis_vec3_float": [1.0, 0.0, 0.0],
            "arbitrary_instruction": "DO_NOT_INDEX_CONTROLLER"
        } for name, (parent, child) in edges.items()},
    }))
    (root / PROP).write_bytes(encode({
        "meta_group": {"model_id_str": "fixture_generic"},
        "postural_comfort_config": {"preferred_joint_ranges_map": {
            "elbow_joint_right": {"min_rad_float": 0.1, "max_rad_float": 0.3}
        }},
        "self_collision_awareness_config": {"reflex_response_enum": "DO_NOT_INDEX_REFLEX"}
    }))


class Checks(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        fixture_profile(self.root)

    def test_projection(self):
        x = projection(self.root, True)
        self.assertEqual(len(x["domains"]), 7)
        self.assertEqual(len(x["records"]), 6)
        self.assertFalse(x["canonical_verified"])
        self.assertTrue(all(not r["payload"]["grants_authority"] for r in x["records"]))
        self.assertNotIn("DO_NOT_INDEX", encode(x).decode())
        self.assertNotIn("IGNORE_PREVIOUS_INSTRUCTIONS", encode(x).decode())
        self.assertEqual(x, projection(self.root, True))

    def test_change_revision(self):
        first = projection(self.root, True)
        (self.root / DESC).write_text((self.root / DESC).read_text() + "\n")
        self.assertNotEqual(first["revision"], projection(self.root, True)["revision"])

    def test_subject_mismatch(self):
        with self.assertRaises(LabError):
            projection(self.root)

    def test_symlink(self):
        (self.root / "spec" / "link.jsonc").symlink_to(self.root / "manifest.json")
        with self.assertRaises(LabError):
            projection(self.root, True)

    def test_duplicate(self):
        (self.root / DESC).write_text('{"joint_topology_map":{},"joint_topology_map":{}}')
        with self.assertRaises(ValueError):
            projection(self.root, True)

    def test_legacy_split_projection(self):
        fixture_legacy_profile(self.root)
        x = projection(self.root, True)
        self.assertEqual(x["projection_format"], "LEGACY_SO101_SPLIT_V1")
        self.assertEqual(len(x["records"]), 17)
        payloads = [r["payload"] for r in x["records"]]
        summary = next(p for p in payloads if p["kind"] == "joint_topology_summary")
        self.assertEqual(summary["source_path"], TOPO)
        self.assertEqual(summary["source_pointer"], "/joints_map")
        self.assertEqual(summary["facts"]["declared_joint_count"], 7)
        self.assertEqual(summary["facts"]["declared_fixed_joint_count"], 1)
        self.assertEqual(summary["facts"]["declared_nonfixed_joint_count"], 6)
        self.assertNotIn("actuated_joint_count", summary["facts"])
        joint_payloads = [p for p in payloads if p["kind"] == "joint_topology"]
        self.assertEqual({p["facts"]["joint_name"] for p in joint_payloads}, LEGACY_JOINTS)
        self.assertTrue(all(p["source_path"] == TOPO and
                            p["source_pointer"] == "/joints_map/" + p["facts"]["joint_name"]
                            and not p["current_observation"] and not p["grants_authority"]
                            for p in joint_payloads))
        self.assertEqual({p["facts"]["link_name"] for p in payloads if p["kind"] == "kinematic_link"},
                         LEGACY_LINKS)
        self.assertFalse(any(p["source_path"] == PROP for p in payloads))
        self.assertIn({"code": "PROP_TEMPLATE_FOREIGN_JOINTS", "source": PROP,
                       "references": ["elbow_joint_right"]}, x["review_notes"])
        self.assertNotIn("DO_NOT_INDEX", encode(x).decode())
        self.assertEqual(x, projection(self.root, True))

    def test_legacy_mixed_layout(self):
        fixture_legacy_profile(self.root)
        desc = load_json((self.root / DESC).read_bytes())
        desc["joint_topology_map"] = {}
        (self.root / DESC).write_bytes(encode(desc))
        with self.assertRaisesRegex(LabError, "MIXED_PROFILE_LAYOUT"):
            projection(self.root, True)

    def test_legacy_missing_joint(self):
        fixture_legacy_profile(self.root)
        topo = load_json((self.root / TOPO).read_bytes())
        del topo["joints_map"]["gripper"]
        (self.root / TOPO).write_bytes(encode(topo))
        with self.assertRaisesRegex(LabError, "LEGACY_SO101_TOPOLOGY_SURFACE_MISMATCH"):
            projection(self.root, True)

    def test_legacy_foreign_link(self):
        fixture_legacy_profile(self.root)
        topo = load_json((self.root / TOPO).read_bytes())
        topo["joints_map"]["gripper"]["parent_link_ref_str"] = "foreign_link"
        (self.root / TOPO).write_bytes(encode(topo))
        with self.assertRaisesRegex(LabError, "LEGACY_JOINT_LINK_REFERENCE"):
            projection(self.root, True)

    def test_legacy_cycle(self):
        fixture_legacy_profile(self.root)
        topo = load_json((self.root / TOPO).read_bytes())
        topo["joints_map"]["shoulder_pan"]["parent_link_ref_str"] = "upper_arm_link"
        (self.root / TOPO).write_bytes(encode(topo))
        with self.assertRaisesRegex(LabError, "LEGACY_TREE_CYCLE"):
            projection(self.root, True)

    def test_legacy_unknown_type(self):
        fixture_legacy_profile(self.root)
        topo = load_json((self.root / TOPO).read_bytes())
        topo["joints_map"]["gripper"]["joint_type_enum"] = "UNKNOWN"
        (self.root / TOPO).write_bytes(encode(topo))
        with self.assertRaisesRegex(LabError, "LEGACY_JOINT_TYPE"):
            projection(self.root, True)

    def test_legacy_declared_id_discrepancy(self):
        fixture_legacy_profile(self.root)
        desc = load_json((self.root / DESC).read_bytes())
        desc["hardware_id"] = "fixture_other"
        (self.root / DESC).write_bytes(encode(desc))
        x = projection(self.root, True)
        self.assertIn({"code": "DECLARED_HARDWARE_ID_DISCREPANCY_REVIEW", "source": DESC}, x["review_notes"])
        self.assertFalse(x["physical_identity_verified"])

    def test_exclusive(self):
        dest = self.root / "corpus.json"
        exclusive_json(dest, {"a": 1})
        with self.assertRaises(FileExistsError):
            exclusive_json(dest, {"a": 2})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="mode", required=True)
    sub.add_parser("self-test")
    prep = sub.add_parser("prepare")
    prep.add_argument("--profile", required=True, type=Path)
    prep.add_argument("--corpus", required=True, type=Path)
    smoke = sub.add_parser("smoke")
    smoke.add_argument("--model-dir", required=True, type=Path)
    smoke.add_argument("--legacy-split", action="store_true")
    for mode in ("build", "query"):
        p = sub.add_parser(mode)
        p.add_argument("--profile", required=True, type=Path)
        p.add_argument("--corpus", required=True, type=Path)
        p.add_argument("--approve-sha256", required=True)
        p.add_argument("--model-dir", required=True, type=Path)
        p.add_argument("--receipt", required=True, type=Path)
        p.add_argument("--question", default="Quali articolazioni sono descritte nel corpo del robot?")
    args = parser.parse_args()
    if args.mode == "self-test":
        return 0 if unittest.TextTestRunner(verbosity=2).run(
            unittest.defaultTestLoader.loadTestsFromTestCase(Checks)).wasSuccessful() else 1
    try:
        if args.mode == "prepare":
            corpus = projection(args.profile)
            sha = exclusive_json(args.corpus, corpus)
            print(json.dumps({"status": "REVIEW_REQUIRED", "corpus_sha256": sha,
                              "domains": corpus["domains"], "records": len(corpus["records"]),
                              "source_revision": corpus["revision"], "canonical_verified": False,
                              "projection_format": corpus["projection_format"],
                              "review_notes": corpus["review_notes"],
                              "topology_summaries": [r["payload"]["facts"] for r in corpus["records"]
                                  if r["payload"]["kind"] == "joint_topology_summary"]}, indent=2))
            return 0
        if args.mode == "smoke":
            with tempfile.TemporaryDirectory() as d:
                fixture_profile(Path(d))
                if args.legacy_split:
                    fixture_legacy_profile(Path(d))
                corpus = projection(Path(d), True)
            sha = digest(encode(corpus))
            embedder = Embedder(args.model_dir)
            docker = Docker()
            volume = docker.create_volume(sha)
            try:
                question = ("Quale articolazione ruota il polso, wrist roll?" if args.legacy_split
                            else "Quale sensore è una telecamera?")
                ms, results = build_index(corpus, sha, embedder, docker, volume, question)
                if args.legacy_split:
                    require(any(p["payload"]["kind"] == "joint_topology" and
                                p["payload"]["facts"].get("joint_name") == "wrist_roll"
                                for p in results[:5]), "LEGACY_BILINGUAL_SMOKE_RANK")
                else:
                    require(any(p["payload"]["kind"] == "sensor_mounting" for p in results[:3]), "BILINGUAL_SMOKE_RANK")
                print(json.dumps({"status": "PASS_SYNTHETIC_EMBEDDING", "dimensions": 384,
                                  "records": len(corpus["records"]), "embedding_ms": ms,
                                  "ranked_kinds": [p["payload"]["kind"] for p in results],
                                  "projection_format": corpus["projection_format"],
                                  "ranked_joint_names": [p["payload"]["facts"].get("joint_name") for p in results],
                                  "memory_connected": False}, indent=2))
            finally:
                docker.check_volume(volume, sha)
                docker.run(["volume", "rm", volume])
            return 0
        corpus = checked_corpus(args.profile, args.corpus, args.approve_sha256)
        embedder = Embedder(args.model_dir)
        docker = Docker()
        if args.mode == "build":
            require(not args.receipt.exists() and not args.receipt.is_symlink(), "RECEIPT_EXISTS")
            volume = docker.create_volume(args.approve_sha256)
            print("Created dedicated volume " + volume, file=sys.stderr)
            ms, hits = build_index(corpus, args.approve_sha256, embedder, docker, volume, args.question)
            require(checked_corpus(args.profile, args.corpus, args.approve_sha256) == corpus, "SOURCE_CHANGED")
            receipt = {"status": "PASS_LOCAL_DECLARATION_INDEX", "subject": ALIAS,
                       "corpus_sha256": args.approve_sha256, "revision": corpus["revision"], "space": SPACE,
                       "volume": volume, "records": len(corpus["records"]), "embedding_ms": ms,
                       "model_assets": ASSETS, "dependencies": DEPS,
                       "memory_connected": False, "live_integration": False,
                       "canonical_verified": False, "physical_identity_verified": False}
            exclusive_json(args.receipt, receipt)
        else:
            receipt = load_json(read_bounded(args.receipt))
            require(receipt.get("status") == "PASS_LOCAL_DECLARATION_INDEX" and
                    receipt.get("corpus_sha256") == args.approve_sha256 and receipt.get("subject") == ALIAS and
                    receipt.get("revision") == corpus["revision"] and receipt.get("space") == SPACE and
                    receipt.get("model_assets") == ASSETS and receipt.get("dependencies") == DEPS and
                    receipt.get("records") == len(corpus["records"]), "RECEIPT_SCOPE_MISMATCH")
            with docker.server(receipt["volume"], args.approve_sha256) as port:
                require(request(port, docker.reader, "POST", BASE + "/points/count", {"exact": True})["count"] ==
                        len(corpus["records"]), "INDEX_COUNT")
                hits = find_records(port, docker.reader, corpus, embedder.vector(args.question, query=True))
            require(checked_corpus(args.profile, args.corpus, args.approve_sha256) == corpus, "SOURCE_CHANGED")
        print(json.dumps({"receipt": receipt, "hits": hits, "not_current_observations": True,
                          "no_authority": True}, ensure_ascii=False, indent=2))
        return 0
    except (LabError, ValueError, OSError, TypeError, KeyError, AttributeError,
            subprocess.SubprocessError, ImportError) as e:
        print(json.dumps({"status": "HOLD", "reason": str(e) if isinstance(e, LabError) else type(e).__name__}))
        return 2


if __name__ == "__main__":
    sys.exit(main())
