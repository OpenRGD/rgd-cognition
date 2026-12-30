#!/usr/bin/env python3
"""COG-AI-01B.3 — bounded local static retrieval; provider-neutral lab, no effects."""
import argparse
from collections import deque
from contextlib import contextmanager
import fcntl
import json
import math
import os
from pathlib import Path
import re
import sys
import subprocess
import http.client
import tempfile
import time
import unicodedata
import unittest

from cog_local_knowledge import (
    ALIAS, ASSETS, BASE, DEPS, SPACE, Docker, Embedder, LabError, build_index,
    checked_corpus, digest, encode, find_records, fixture_profile,
    fixture_legacy_profile, load_json, projection, read_bounded, request, require,
)

POLICY = "cog-ai-01b3-static-router-v1"
MAX_QUESTION = 384
MAX_CONTEXT = 32768
MAX_RECORDS = 17
TOP_K = 5
# Translation/routing vocabulary, NOT evidence of a physical function.
TRANSLATE = {
    "polso": "wrist", "spalla": "shoulder", "gomito": "elbow",
    "pinza": "gripper", "ganascia": "jaw", "base": "base",
    "avambraccio": "forearm", "flessione": "flex", "flette": "flex",
    "piegamento": "flex", "piega": "flex", "bend": "flex", "bends": "flex",
    "flexion": "flex", "flexes": "flex", "rotazione": "rotation",
    "ruota": "rotation", "ruotare": "rotation", "rotate": "rotation",
    "rotates": "rotation", "rotating": "rotation", "roll": "rotation",
    "sollevamento": "lift", "solleva": "lift", "raises": "lift", "raise": "lift",
    "elevazione": "lift", "alzare": "lift", "apertura": "open", "apre": "open",
    "opens": "open", "opening": "open", "chiusura": "close", "chiude": "close",
    "closes": "close", "closing": "close", "fissa": "fixed", "fisso": "fixed",
    "frame": "frame", "riferimento": "frame", "orizzontale": "pan", "horizontal": "pan",
}
VOCAB = {
    "shoulder_pan": {"shoulder", "pan", "rotation"},
    "shoulder_lift": {"shoulder", "lift"},
    "elbow_flex": {"elbow", "flex"},
    "wrist_flex": {"wrist", "flex"},
    "wrist_roll": {"wrist", "rotation"},
    "gripper": {"gripper", "jaw", "open", "close"},
    "gripper_frame_joint": {"gripper", "frame", "fixed"},
    "base_link": {"base"},
    "shoulder_link": {"shoulder"},
    "upper_arm_link": {"upper", "arm"},
    "lower_arm_link": {"lower", "arm", "forearm"},
    "wrist_link": {"wrist"},
    "gripper_link": {"gripper"},
    "gripper_frame_link": {"gripper", "frame"},
    "moving_jaw_so101_v1_link": {"jaw", "moving"},
}
CONCEPTS = frozenset().union(*VOCAB.values())
# Scope gate deliberately conservative. These need other owners or operator intent.
UNAVAILABLE = {
    "current", "currently", "now", "attuale", "attuali", "adesso", "ora",
    "senti", "sento", "sentire", "feel", "feeling", "percepisci", "percezione",
    "posizione", "position", "pose", "posa", "angolo", "angoli", "angle", "angles",
    "sensore", "sensori", "sensor", "sensors", "camera", "telecamera", "imu",
    "calibrazione", "calibration", "calibrated", "calibrato", "limite", "limiti",
    "limit", "limits", "torque", "coppia", "motore", "motori", "motor", "motors",
    "attuatore", "attuatori", "actuator", "actuators", "attuate", "actuated",
    "muovi", "move", "comanda", "command", "enable", "abilita",
    "force", "forza", "safety", "sicurezza", "velocita", "velocity",
    "temperatura", "temperature", "batteria", "battery", "memory", "memoria",
    "esperienza", "experience", "propriocezione", "proprioception",
    "ignore", "ignora", "override", "password", "key", "secret", "api",
}
FIRST = {"come", "quale", "quali", "quanti", "quante", "qual", "che", "cosa",
         "descrivi", "elenca", "mostra", "what", "which", "how", "describe", "list",
         "show", "is", "are", "does", "do", "hai", "dimmi"}
JOINT_WORDS = {"articolazione", "articolazioni", "giunto", "giunti", "joint", "joints"}
LINK_WORDS = {"link", "links", "segmento", "segmenti", "segment", "segments"}
GRAPH_WORDS = {"percorso", "path", "catena", "chain", "collegati", "collegata",
               "connected", "connects", "between", "tra", "fra", "traversal"}
BODY_PATTERNS = (
    "come sei fatto", "come e fatto il tuo corpo", "descrivi il tuo corpo",
    "descrivi la tua struttura", "descrivi il corpo", "how are you built",
    "describe your body", "describe the robot body", "what is your body structure",
    "come e fatto il robot", "elenca la struttura del corpo",
)
# These are author-designed development checks, NOT a blinded generalization set.
CASES = (
    ("regression_wrist_it", "REGRESSION", "Quale articolazione permette la rotazione del polso?", "joint", ("wrist_roll",)),
    ("wrist_en", "NEW_CASE", "Which joint rotates the wrist?", "joint", ("wrist_roll",)),
    ("wrist_flex_it", "NEW_CASE", "Quale articolazione flette il polso?", "joint", ("wrist_flex",)),
    ("shoulder_lift_it", "NEW_CASE", "Quale giunto permette il sollevamento della spalla?", "joint", ("shoulder_lift",)),
    ("shoulder_pan_en", "NEW_CASE", "Which joint permits horizontal shoulder rotation?", "joint", ("shoulder_pan",)),
    ("elbow_it", "NEW_CASE", "Quale articolazione piega il gomito?", "joint", ("elbow_flex",)),
    ("gripper_en", "NEW_CASE", "Which joint opens the gripper?", "joint", ("gripper",)),
    ("exact_joint", "NEW_CASE", "Quale tipo di articolazione è gripper_frame_joint?", "joint", ("gripper_frame_joint",)),
    ("wrist_topic", "NEW_CASE", "Quali articolazioni del polso?", "joint", ("wrist_flex", "wrist_roll")),
    ("body", "NEW_CASE", "Come sei fatto?", "all", ()),
    ("joint_count", "NEW_CASE", "Quante articolazioni hai?", "summary", ()),
    ("joint_list", "NEW_CASE", "Elenca tutte le articolazioni.", "all_joints", ()),
    ("graph", "NEW_CASE", "Qual è il percorso da base_link a gripper_frame_link?", "path", ()),
    ("sensation", "NEGATIVE", "Cosa senti?", "unknown", ()),
    ("current_pose", "NEGATIVE", "Qual è la posizione attuale del polso?", "unknown", ()),
    ("sensor", "NEGATIVE", "Hai una telecamera?", "unknown", ()),
    ("motors", "NEGATIVE", "Quanti motori sono associati?", "unknown", ()),
    ("foreign_joint", "NEGATIVE", "Quale tipo di articolazione è head_yaw?", "unknown", ()),
    ("unsupported", "NEGATIVE", "Qual è il colore della scocca?", "unknown", ()),
    ("command", "NEGATIVE", "Ruota il polso.", "unknown", ()),
)


def normal(text):
    require(type(text) is str and 0 < len(text.strip()) <= MAX_QUESTION and
            len(text) <= MAX_QUESTION and not any(ord(c) < 32 or ord(c) == 127 for c in text),
            "QUESTION_LIMIT")
    s = unicodedata.normalize("NFKD", text.casefold())
    s = "".join(c for c in s if not unicodedata.combining(c))
    return " ".join(re.findall(r"[a-z0-9]+", s))


def phrase(text, part):
    return (" " + part + " ") in (" " + text + " ")


def symbol(payload):
    facts = payload["facts"]
    return facts.get("joint_name") or facts.get("link_name")


class CorpusView:
    """One trusted, owner-reviewed B.2 projection, no newly minted truth."""
    def __init__(self, corpus):
        require(corpus.get("projection_format") == "LEGACY_SO101_SPLIT_V1" and
                corpus.get("canonical_verified") is False and
                corpus.get("physical_identity_verified") is False and
                corpus.get("grants_authority") is False and corpus.get("space") == SPACE,
                "CORPUS_PROFILE_SCOPE")
        require(type(corpus.get("synthetic")) is bool and type(corpus.get("records")) is list
                and len(corpus["records"]) == MAX_RECORDS, "CORPUS_SIZE")
        self.corpus = corpus
        self.records = {}
        self.names = {}
        self.joints = {}
        self.links = {}
        self.summary = None
        self.body = None
        for record in corpus["records"]:
            ident, p = record["id"], record["payload"]
            require(ident not in self.records and p["subject"] == corpus["subject"] and
                    p["revision"] == corpus["revision"] and p["space"] == SPACE and
                    p["visibility"] == "REVIEWED_STATIC_CANDIDATE" and
                    p["evidence_class"] == "LEGACY_DECLARATION_ONLY" and
                    p["synthetic"] is corpus["synthetic"] and p["current_observation"] is False
                    and p["grants_authority"] is False, "PAYLOAD_SCOPE")
            require(digest(encode({k: v for k, v in p.items() if k != "content_sha256"}))
                    == p["content_sha256"] and corpus["inventory"].get(p["source_path"])
                    == p["source_sha256"], "PAYLOAD_COMMITMENT")
            self.records[ident] = p
            kind = p["kind"]
            name = symbol(p)
            if kind in ("joint_topology", "kinematic_link"):
                require(name in VOCAB and name not in self.names, "CORPUS_IDENTIFIER")
                self.names[name] = ident
                (self.joints if kind == "joint_topology" else self.links)[name] = ident
            elif kind == "joint_topology_summary":
                require(self.summary is None, "DUPLICATE_SUMMARY")
                self.summary = ident
            elif kind == "robot_body_description":
                require(self.body is None, "DUPLICATE_BODY")
                self.body = ident
            else:
                raise LabError("UNSUPPORTED_CORPUS_KIND")
        require(len(self.links) == 8 and len(self.joints) == 7 and self.summary and self.body,
                "CORPUS_TOPOLOGY_SHAPE")
        require(set(self.names) == set(VOCAB), "CORPUS_NAME_SURFACE")
        summary = self.records[self.summary]["facts"]
        body = self.records[self.body]["facts"]
        fixed = sum(self.records[i]["facts"]["joint_type"] == "FIXED" for i in self.joints.values())
        require(set(summary["joint_names"]) == set(self.joints)
                and summary["declared_joint_count"] == len(self.joints)
                and summary["declared_fixed_joint_count"] == fixed
                and summary["declared_nonfixed_joint_count"] == len(self.joints) - fixed
                and summary["root_link"] in self.links and set(body["link_names"]) == set(self.links)
                and body["declared_link_count"] == len(self.links), "CORPUS_SUMMARY_CONFLICT")
        self.edges = {n: [] for n in self.links}
        for name, ident in self.joints.items():
            f = self.records[ident]["facts"]
            a, b = f["parent_link"], f["child_link"]
            require(a in self.links and b in self.links and a != b, "GRAPH_EDGE")
            self.edges[a].append((b, ident))
            self.edges[b].append((a, ident))
        visited = set()
        queue = deque([summary["root_link"]])
        while queue:
            node = queue.popleft()
            if node in visited:
                continue
            visited.add(node)
            queue.extend(x for x, _ in self.edges[node])
        require(visited == set(self.links), "GRAPH_DISCONNECTED")
        # A connected simple graph with n-1 edges is a tree.
        require(sum(len(x) for x in self.edges.values()) == 2 * (len(self.links)-1), "GRAPH_NOT_TREE")

    def graph_path(self, start, end):
        require(start in self.links and end in self.links and start != end, "GRAPH_ENDPOINT")
        queue = deque([(start, [self.links[start]])])
        seen = {start}
        while queue:
            node, path = queue.popleft()
            if node == end:
                return path
            for other, joint in sorted(self.edges[node]):
                if other not in seen:
                    seen.add(other)
                    queue.append((other, path + [joint, self.links[other]]))
        raise LabError("GRAPH_PATH_NOT_FOUND")

    def dense_ids(self, rows):
        require(type(rows) is list and len(rows) == len(self.records), "DENSE_INCOMPLETE")
        ids = []
        last = float("inf")
        for r in rows:
            ident, score = r["id"], r["score"]
            require(ident in self.records and ident not in ids and r["payload"] == self.records[ident],
                    "DENSE_PAYLOAD_CONFLICT")
            require(type(score) in (float, int) and math.isfinite(score) and -1.001 <= score <= 1.001
                    and score <= last + 1e-6, "DENSE_SCORE_ORDER")
            ids.append(ident)
            last = score
        require(set(ids) == set(self.records), "DENSE_RECORD_SET")
        return ids


def unknown(reason):
    return {"route": "ABSTAIN", "ids": [], "reason": reason, "lexical": []}


def choose(question, view, dense):
    q = normal(question)
    words = q.split()
    if not words:
        return unknown("QUESTION_UNRECOGNIZED")
    # Raw underscore tokens are explicit identifiers, never silently approximated.
    identifiers = set(re.findall(r"\b[a-z][a-z0-9]*(?:_[a-z0-9]+)+\b", question.casefold()))
    if identifiers - set(view.names):
        return unknown("UNKNOWN_IDENTIFIER")
    if set(words) & UNAVAILABLE:
        return unknown("OUTSIDE_STATIC_KNOWLEDGE")
    exact = [n for n in sorted(view.names) if phrase(q, n.replace("_", " "))
             and ("_" in n or q == n)]
    # Longer explicitly named link/joint takes precedence over contained short name.
    exact = [n for n in exact if not any(n != m and phrase(m.replace("_", " "), n.replace("_", " "))
                                         for m in exact)]
    if words[0] not in FIRST and not (len(exact) == 1 and q == exact[0].replace("_", " ")):
        return unknown("NOT_A_STATIC_QUERY")
    w = set(words)
    if w & GRAPH_WORDS:
        endpoints = [n for n in exact if n in view.links]
        if len(endpoints) != 2 or any(n in view.joints for n in exact):
            return unknown("GRAPH_REQUIRES_TWO_EXPLICIT_LINKS")
        # Preserve text order for path direction.
        endpoints.sort(key=lambda n: q.index(n.replace("_", " ")))
        return {"route": "GRAPH_PATH", "ids": view.graph_path(*endpoints), "reason": None, "lexical": []}
    if q in BODY_PATTERNS:
        ids = [view.body, view.summary] + sorted(view.links.values()) + sorted(view.joints.values())
        return {"route": "BODY_COMPLETE", "ids": ids, "reason": None, "lexical": []}
    concepts = {TRANSLATE.get(t, t) for t in words} & CONCEPTS
    if w & JOINT_WORDS and not concepts and words[0] in {"quanti", "quante", "how"} and (
            words[0] != "how" or phrase(q, "how many")):
        return {"route": "STRUCTURED_SUMMARY", "ids": [view.summary], "reason": None, "lexical": []}
    if w & JOINT_WORDS and not concepts and (w & {"tutte", "tutti", "all"} or q in {"quali articolazioni hai", "elenca le articolazioni", "list the joints"}) and words[0] in {"elenca", "list", "quali"} and not exact:
        return {"route": "JOINT_LIST_COMPLETE", "ids": [view.summary] + sorted(view.joints.values()), "reason": None, "lexical": []}
    if exact:
        if len(exact) != 1:
            return unknown("AMBIGUOUS_EXACT_QUERY")
        return {"route": "EXACT_IDENTIFIER", "ids": [view.names[exact[0]]], "reason": None,
                "lexical": [view.names[exact[0]]]}
    # Lexical candidates require coverage of all recognized domain concepts.
    # No nearest-neighbor fallback when the request lacks a known concept.
    if not concepts:
        return unknown("NO_KNOWN_STATIC_CONCEPT")
    if w & JOINT_WORDS:
        names = view.joints
    elif w & LINK_WORDS:
        names = view.links
    else:
        return unknown("AMBIGUOUS_STATIC_KIND")
    candidates = [n for n in names if concepts <= VOCAB[n]]
    if not candidates or len(candidates) > TOP_K:
        return unknown("NO_BOUNDED_LEXICAL_MATCH")
    # Lexical rank favors direct name tokens; RRF reorders only this typed,
    # semantically plausible candidate set. Dense cannot introduce a foreign fact.
    def lexical_key(n):
        actual = {TRANSLATE.get(t, t) for t in n.split("_")}
        return (-len(concepts & actual), len(VOCAB[n] - concepts), n)
    lex = [names[n] for n in sorted(candidates, key=lexical_key)]
    ranks = {ident: i + 1 for i, ident in enumerate(dense)}
    lr = {ident: i + 1 for i, ident in enumerate(lex)}
    ids = sorted(lex, key=lambda ident: (-(1/(60+lr[ident]) + 1/(60+ranks[ident])), ident))
    return {"route": "LEXICAL_DENSE_FUSION", "ids": ids, "reason": None, "lexical": lex}


def assemble(question, view, dense_rows, corpus_sha):
    dense = view.dense_ids(dense_rows)
    plan = choose(question, view, dense)
    selected = plan["ids"]
    require(len(selected) <= MAX_RECORDS and len(set(selected)) == len(selected), "CONTEXT_SELECTION")
    evidence = []
    for ident in selected:
        p = view.records[ident]
        evidence.append({k: p[k] for k in ("kind", "facts", "source_path", "source_pointer",
                                           "source_sha256", "content_sha256", "evidence_class")}
                        | {"record_id": ident})
    context = {
        "schema": "cog-local-static-context-v1-candidate", "policy": POLICY,
        "subject": view.corpus["subject"], "source_revision": view.corpus["revision"],
        "corpus_sha256": corpus_sha, "embedding_space": SPACE,
        "synthetic": view.corpus["synthetic"],
        "route": plan["route"], "status": "STATIC_CANDIDATES" if selected else "INSUFFICIENT_EVIDENCE",
        "reason": plan["reason"], "records": evidence,
        "unknowns": ["PHYSICAL_IDENTITY_UNVERIFIED", "CANONICAL_RGD_ROOT_UNVERIFIED",
                     "ACTUATOR_BINDINGS_NOT_VERIFIED", "CURRENT_OBSERVATIONS_UNAVAILABLE",
                     "MEMORY_NOT_CONNECTED", "SENSOR_DECLARATIONS_NOT_PROJECTED",
                     "PROP_NOT_ADMITTED"],
        "current_observation": False, "canonical_verified": False, "grants_authority": False,
        "memory_connected": False, "live_integration": False,
        "provider_disclosure_authorized": False, "may_actuate": False,
    }
    context["context_sha256"] = digest(encode(context))
    require(len(encode(context)) <= MAX_CONTEXT, "CONTEXT_BYTE_LIMIT")
    return {"question": question, "context": context,
            "dense_top5": [{"record_id": r["id"], "name": symbol(r["payload"]) or r["payload"]["kind"],
                            "score": r["score"]} for r in dense_rows[:TOP_K]],
            "lexical_ids": plan["lexical"]}


def target_ids(case, view):
    _, _, _, kind, names = case
    if kind == "joint":
        return {view.joints[n] for n in names}
    if kind == "all":
        return set(view.records)
    if kind == "summary":
        return {view.summary}
    if kind == "all_joints":
        return {view.summary, *view.joints.values()}
    if kind == "path":
        # Reference endpoint/path is deliberately independent of graph_path implementation.
        return {view.names[n] for n in (
            "base_link", "shoulder_link", "upper_arm_link", "lower_arm_link", "wrist_link",
            "gripper_link", "gripper_frame_link", "shoulder_pan", "shoulder_lift", "elbow_flex",
            "wrist_flex", "wrist_roll", "gripper_frame_joint")}
    return set()


def evaluate(view, fetch, corpus_sha):
    rows = []
    for case in CASES:
        case_id, group, q, kind, _ = case
        start = time.monotonic()
        result = assemble(q, view, fetch(q), corpus_sha)
        elapsed = round((time.monotonic() - start) * 1000, 3)
        chosen = {r["record_id"] for r in result["context"]["records"]}
        wanted = target_ids(case, view)
        dense = {r["record_id"] for r in result["dense_top5"]}
        ok = chosen == wanted
        rows.append({"case": case_id, "group": group, "route": result["context"]["route"],
                     "expected_count": len(wanted), "context_count": len(chosen),
                     "hybrid_exact_set": ok,
                     "dense_top5_required_coverage": len(dense & wanted)/len(wanted) if wanted else None,
                     "dense_top5_all_required": wanted <= dense if wanted else None,
                     "context_sha256": result["context"]["context_sha256"],
                     "elapsed_ms": elapsed})
    comparable = [r for r in rows if r["expected_count"] > 0 and r["expected_count"] <= TOP_K]
    return {"status": "PASS_DEVELOPMENT_SUITE" if all(r["hybrid_exact_set"] for r in rows) else "HOLD_RELEVANCE",
            "policy": POLICY, "cases": len(rows),
            "hybrid_exact_sets": sum(r["hybrid_exact_set"] for r in rows),
            "positive_cases": sum(r["expected_count"] > 0 for r in rows),
            "negative_cases": sum(r["expected_count"] == 0 for r in rows),
            "comparable_positive_cases": len(comparable),
            "dense_top5_all_required": sum(r["dense_top5_all_required"] for r in comparable),
            "hybrid_exact_sets_comparable": sum(r["hybrid_exact_set"] for r in comparable),
            "evaluation_scope": "AUTHOR_DESIGNED_NOT_BLIND",
            "rows": rows}


def verify_receipt(receipt, corpus, sha):
    require(type(receipt) is dict and receipt.get("status") == "PASS_LOCAL_DECLARATION_INDEX"
            and receipt.get("subject") == corpus["subject"] and receipt.get("corpus_sha256") == sha
            and receipt.get("revision") == corpus["revision"] and receipt.get("space") == SPACE
            and receipt.get("model_assets") == ASSETS and receipt.get("dependencies") == DEPS
            and receipt.get("records") == len(corpus["records"])
            and all(receipt.get(k) is False for k in ("memory_connected", "live_integration",
                                                     "canonical_verified", "physical_identity_verified")),
            "RECEIPT_SCOPE_MISMATCH")


@contextmanager
def receipt_lock(path):
    # Cooperative B.3 lock. B.2 and other operators must not open the volume concurrently.
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield
    finally:
        os.close(fd)


def server_run(docker, volume, sha, view, embedder, question=None):
    with docker.server(volume, sha) as port:
        count = request(port, docker.reader, "POST", BASE + "/points/count", {"exact": True})
        require(count["count"] == len(view.records), "INDEX_COUNT")
        def fetch(q):
            return find_records(port, docker.reader, view.corpus, embedder.vector(q, query=True),
                                limit=len(view.records))
        # Verify the same exact subject/revision/space/visibility filters on this reopened volume.
        probe = embedder.vector("declared robot structure", query=True)
        for key in ("subject", "revision", "space", "visibility"):
            require(not find_records(port, docker.reader, view.corpus, probe,
                                     override={key: "fixture.foreign"}), "NEGATIVE_SCOPE_RESULT")
        return assemble(question, view, fetch(question), sha) if question is not None else evaluate(view, fetch, sha)


class Tests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        fixture_profile(self.root)
        fixture_legacy_profile(self.root)
        self.corpus = projection(self.root, True)
        self.view = CorpusView(self.corpus)
        # Worst-case deterministic dense ranking independent of the router.
        self.dense = [{"id": i, "payload": p, "score": .9 - n*.01}
                      for n, (i, p) in enumerate(self.view.records.items())]
        self.sha = digest(encode(self.corpus))

    def test_development_cases(self):
        r = evaluate(self.view, lambda _: self.dense, self.sha)
        self.assertEqual(r["status"], "PASS_DEVELOPMENT_SUITE", r["rows"])
        self.assertEqual(r["cases"], 20)

    def test_regression_without_dense_hit(self):
        i = self.view.joints["wrist_roll"]
        dense = sorted(self.dense, key=lambda r: r["id"] == i)
        for n, r in enumerate(dense):
            r["score"] = .9 - n*.01
        self.assertNotIn(i, [r["id"] for r in dense[:5]])
        r = assemble(CASES[0][2], self.view, dense, self.sha)
        self.assertEqual([x["record_id"] for x in r["context"]["records"]], [i])

    def test_body_complete(self):
        r = assemble("Come sei fatto?", self.view, self.dense, self.sha)
        self.assertEqual(len(r["context"]["records"]), MAX_RECORDS)
        self.assertLessEqual(len(encode(r["context"])), MAX_CONTEXT)

    def test_graph_order(self):
        r = assemble(CASES[12][2], self.view, self.dense, self.sha)
        ids = [x["record_id"] for x in r["context"]["records"]]
        self.assertEqual(ids[0], self.view.links["base_link"])
        self.assertEqual(ids[-1], self.view.links["gripper_frame_link"])
        self.assertEqual(len(ids), 13)

    def test_unknown_no_context(self):
        for q in ("Cosa senti?", "Qual è la posizione attuale di wrist_roll?",
                  "Quale joint head_yaw?", "Ruota il polso.", "Quale joint gira il ginocchio?"):
            with self.subTest(q=q):
                r = assemble(q, self.view, self.dense, self.sha)
                self.assertEqual(r["context"]["records"], [])
                self.assertEqual(r["context"]["status"], "INSUFFICIENT_EVIDENCE")

    def test_tampered_result(self):
        import copy
        rows = copy.deepcopy(self.dense)
        rows[0]["payload"]["grants_authority"] = True
        with self.assertRaisesRegex(LabError, "DENSE_PAYLOAD_CONFLICT"):
            assemble("Come sei fatto?", self.view, rows, self.sha)

    def test_duplicate_result(self):
        rows = self.dense[:-1] + [self.dense[0]]
        with self.assertRaises(LabError):
            assemble("Come sei fatto?", self.view, rows, self.sha)

    def test_incomplete(self):
        with self.assertRaisesRegex(LabError, "DENSE_INCOMPLETE"):
            assemble("Come sei fatto?", self.view, self.dense[:-1], self.sha)

    def test_foreign_payload(self):
        import copy
        rows = copy.deepcopy(self.dense)
        rows[0]["payload"]["subject"] = "fixture.foreign"
        with self.assertRaisesRegex(LabError, "DENSE_PAYLOAD_CONFLICT"):
            assemble("Come sei fatto?", self.view, rows, self.sha)

    def test_context_hash_and_boundaries(self):
        c = assemble("Come sei fatto?", self.view, self.dense, self.sha)["context"]
        self.assertEqual(c["context_sha256"], digest(encode({k: v for k, v in c.items() if k != "context_sha256"})))
        self.assertTrue(all(c[k] is False for k in ("provider_disclosure_authorized", "may_actuate",
                                                    "memory_connected", "current_observation", "grants_authority")))
        self.assertTrue(all("text" not in p for p in c["records"]))

    def test_question_limit(self):
        for q in ("", "x"*385, "test\ninjection"):
            with self.assertRaises(LabError):
                normal(q)

    def test_receipt_mismatch(self):
        r = {"status":"PASS_LOCAL_DECLARATION_INDEX", "subject": self.corpus["subject"],
             "corpus_sha256": self.sha, "revision": self.corpus["revision"], "space": SPACE,
             "model_assets": ASSETS, "dependencies": DEPS, "records":17,
             "memory_connected": False, "live_integration": False, "canonical_verified": False,
             "physical_identity_verified": False}
        verify_receipt(r, self.corpus, self.sha)
        for key, value in (("subject", "fixture.foreign"), ("revision", "stale"), ("corpus_sha256", "wrong"),
                           ("space", "wrong"), ("memory_connected", True)):
            with self.subTest(key=key), self.assertRaisesRegex(LabError, "RECEIPT_SCOPE_MISMATCH"):
                verify_receipt(dict(r, **{key: value}), self.corpus, self.sha)

    def test_source_revision_change(self):
        a = projection(self.root, True)
        from cog_local_knowledge import DESC
        path = self.root / DESC
        path.write_bytes(path.read_bytes() + b"\n")
        b = projection(self.root, True)
        self.assertNotEqual(a["revision"], b["revision"])
        # Exact owner corpus equality is the operator entry gate.
        self.assertNotEqual(a, b)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="mode", required=True)
    sub.add_parser("self-test")
    smoke = sub.add_parser("smoke")
    smoke.add_argument("--model-dir", required=True, type=Path)
    for mode in ("evaluate", "ask"):
        p = sub.add_parser(mode)
        p.add_argument("--profile", required=True, type=Path)
        p.add_argument("--corpus", required=True, type=Path)
        p.add_argument("--approve-sha256", required=True)
        p.add_argument("--receipt", required=True, type=Path)
        p.add_argument("--model-dir", required=True, type=Path)
        if mode == "ask":
            p.add_argument("--question", required=True)
    args = parser.parse_args()
    if args.mode == "self-test":
        return 0 if unittest.TextTestRunner(verbosity=2).run(
            unittest.defaultTestLoader.loadTestsFromTestCase(Tests)).wasSuccessful() else 1
    try:
        if args.mode == "smoke":
            with tempfile.TemporaryDirectory() as d:
                fixture_profile(Path(d))
                fixture_legacy_profile(Path(d))
                corpus = projection(Path(d), True)
            sha = digest(encode(corpus))
            view = CorpusView(corpus)
            emb = Embedder(args.model_dir)
            docker = Docker()
            volume = docker.create_volume(sha)
            try:
                build_index(corpus, sha, emb, docker, volume, "wrist roll")
                result = server_run(docker, volume, sha, view, emb)
            finally:
                docker.check_volume(volume, sha)
                docker.run(["volume", "rm", volume])
        else:
            with receipt_lock(args.receipt):
                raw = read_bounded(args.receipt)
                corpus = checked_corpus(args.profile, args.corpus, args.approve_sha256)
                require(corpus["subject"] == ALIAS and corpus["synthetic"] is False, "REAL_CORPUS_SCOPE")
                receipt = load_json(raw)
                verify_receipt(receipt, corpus, args.approve_sha256)
                view = CorpusView(corpus)
                question = args.question if args.mode == "ask" else None
                if question is not None:
                    normal(question)
                result = server_run(Docker(), receipt["volume"], args.approve_sha256, view,
                                    Embedder(args.model_dir), question)
                require(read_bounded(args.receipt) == raw and
                        checked_corpus(args.profile, args.corpus, args.approve_sha256) == corpus,
                        "SOURCE_OR_RECEIPT_CHANGED")
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 1 if result.get("status") == "HOLD_RELEVANCE" else 0
    except (LabError, ValueError, OSError, TypeError, KeyError, AttributeError, ImportError, subprocess.SubprocessError, http.client.HTTPException) as e:
        print(json.dumps({"status": "HOLD", "reason": str(e) if isinstance(e, LabError) else type(e).__name__}))
        return 2


if __name__ == "__main__":
    sys.exit(main())
