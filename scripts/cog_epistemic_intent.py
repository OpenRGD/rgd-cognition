#!/usr/bin/env python3
"""B.3B: typed, bounded language front-end and epistemic selection, local only."""
import argparse
from dataclasses import dataclass, asdict
from enum import Enum
import http.client
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
import unicodedata
import unittest

from cog_local_knowledge import (
    ALIAS, BASE, SPACE, Docker, Embedder, LabError, build_index, checked_corpus,
    digest, encode, find_records, fixture_profile, fixture_legacy_profile,
    load_json, projection, read_bounded, request, require,
)
from cog_hybrid_retrieval import (
    CASES, BODY_PATTERNS, CorpusView, normal, assemble as old_assemble,
    target_ids, receipt_lock, verify_receipt,
)
from cog_deliberative_context import CHALLENGE, REVERSE_PATH, expected as challenge_expected

POLICY = "cog-ai-01b3b-typed-intent-v1"
MAX_BYTES = 32768
CORE = "OPENRGD_DECLARATIVE_MODEL"
RI = "REALITY_INGRESS"
PROP = "PROPRIOCEPTION"
CAL = "CALIBRATION"
MEM = "MEMORY"
HISTORY = "OWNER_QUALIFIED_HISTORY"
MAPPING = "ACTUATOR_MAPPING_OWNER"


class Op(str, Enum):
    DESCRIBE = "DESCRIBE"
    COUNT = "COUNT"
    LIST = "LIST"
    LOOKUP = "LOOKUP"
    PATH = "PATH"
    FIND = "FIND"
    OBSERVE = "OBSERVE"
    RECALL = "RECALL"
    ACTION = "ACTION"
    UNKNOWN = "UNKNOWN"


class Property(str, Enum):
    BODY = "BODY_STRUCTURE"
    JOINT_COUNT = "DECLARED_JOINT_COUNT"
    FIXED_COUNT = "DECLARED_FIXED_JOINT_COUNT"
    NONFIXED_COUNT = "DECLARED_NONFIXED_JOINT_COUNT"
    LINK_COUNT = "DECLARED_LINK_COUNT"
    JOINT_LIST = "DECLARED_JOINTS"
    LINK_LIST = "DECLARED_LINKS"
    JOINT_TYPE = "JOINT_TYPE"
    NAME = "NAME"
    PARENT_LINK = "PARENT_LINK"
    CHILD_LINK = "CHILD_LINK"
    TOPOLOGY = "TOPOLOGY"
    JOINT_TOPIC = "JOINT_TOPIC"
    JOINT_NAME_MATCH = "JOINT_NAME_MATCH"
    LINK_PATH = "LINK_PATH"
    MATERIAL = "MATERIAL"
    MASS = "MASS"
    COLOR = "COLOR"
    DAMAGE = "DAMAGE_STATE"
    POSE = "JOINT_POSITION"
    SENSOR = "SENSOR_AVAILABILITY"
    SENSATION = "SENSORY_OBSERVATION"
    CALIBRATION = "CALIBRATION"
    BINDING = "ACTUATOR_BINDING"
    EXPERIENCE = "EXPERIENCE"
    OTHER = "UNSUPPORTED"


class Scope(str, Enum):
    DECLARED = "DECLARED"
    CURRENT = "CURRENT"
    HISTORICAL = "HISTORICAL"
    UNSPECIFIED = "UNSPECIFIED"


@dataclass(frozen=True)
class Intent:
    operation: Op
    property: Property
    entity_kind: str
    entities: tuple = ()
    relation: str = "NONE"
    scope: Scope = Scope.DECLARED
    cardinality: str = "SINGLE"
    reason: str = ""


# Finite lexical normalization feeds complete grammatical constructions; no
# selection by an arbitrary subset of recognized words. These aliases are
# naming hints, not empirical function/actuator/geometry evidence.
JOINT = r"(?:articolazion[ei]|giunt[oi]|joints?)"
LINK = r"(?:link[s]?|segment[oi]|segments?)"
REGIONS = {"polso": "wrist", "wrist": "wrist", "spalla": "shoulder",
           "shoulder": "shoulder", "gomito": "elbow", "elbow": "elbow",
           "pinza": "gripper", "gripper": "gripper"}
REGION_RE = "(?:" + "|".join(REGIONS) + ")"
REGION_JOINTS = {"wrist": ("wrist_flex", "wrist_roll"),
                 "shoulder": ("shoulder_lift", "shoulder_pan"),
                 "elbow": ("elbow_flex",),
                 "gripper": ("gripper", "gripper_frame_joint")}
QUALIFIERS = {
    "ruota": "rotation", "ruotare": "rotation", "rotates": "rotation",
    "rotate": "rotation", "rotazione": "rotation", "rotation": "rotation",
    "torsione": "rotation", "twist": "rotation", "twists": "rotation",
    "flette": "flex", "piega": "flex", "flessione": "flex",
    "piegamento": "flex", "bends": "flex", "bend": "flex", "flexes": "flex",
    "flexion": "flex", "alza": "lift", "solleva": "lift",
    "sollevamento": "lift", "elevazione": "lift", "raise": "lift",
    "raises": "lift", "lift": "lift", "lifts": "lift",
    "apre": "open", "apertura": "open", "opens": "open", "open": "open",
    "chiude": "close", "chiusura": "close", "closes": "close", "close": "close",
    "rotazione orizzontale": "pan", "horizontal rotation": "pan",
}
QRE = "(?:" + "|".join(sorted(QUALIFIERS, key=len, reverse=True)) + ")"
FUNCTION_NAMES = {
    ("wrist", "rotation"): "wrist_roll", ("wrist", "flex"): "wrist_flex",
    ("shoulder", "rotation"): "shoulder_pan", ("shoulder", "pan"): "shoulder_pan",
    ("shoulder", "lift"): "shoulder_lift", ("elbow", "flex"): "elbow_flex",
    ("gripper", "open"): "gripper", ("gripper", "close"): "gripper",
}
BODY = frozenset(BODY_PATTERNS) | {
    "da cosa e composto il tuo corpo", "da che cosa e composto il tuo corpo",
    "descrivi la struttura del tuo corpo", "describe your physical structure",
    "what are you made of structurally", "come e strutturato il tuo corpo",
}
FOREIGN = re.compile(r"\b[a-z][a-z0-9]*(?:_[a-z0-9]+)+\b")
# Explicitly absent properties; route hints describe dependencies, not APIs.
MISSING_PROPERTIES = {
    Property.MATERIAL: (CORE,), Property.MASS: (CORE,), Property.COLOR: (CORE,),
    Property.POSE: (RI, PROP), Property.DAMAGE: (RI, PROP),
    Property.SENSOR: (CORE, RI), Property.SENSATION: (RI, PROP),
    Property.CALIBRATION: (CAL,), Property.BINDING: (MAPPING,),
    Property.EXPERIENCE: (MEM, HISTORY),
}


def unknown(reason):
    return Intent(Op.UNKNOWN, Property.OTHER, "UNKNOWN", scope=Scope.UNSPECIFIED,
                  cardinality="UNSPECIFIED", reason=reason)


def read_intent(question, view):
    """Parse only complete supported constructions. No model or external intent JSON."""
    q = normal(question)
    raw = question.strip()
    if any(unicodedata.category(c).startswith("C") for c in raw):
        return unknown("UNSUPPORTED_CHARACTERS")
    # Reject multiple sentences/commands, not just keywords inside a valid question.
    if re.search(r"[?!;.:]", raw.rstrip("?.!")) or raw.count("?") > 1:
        return unknown("COMPOUND_OR_UNSUPPORTED_SYNTAX")
    if any(ord(c) > 127 and not ("LATIN" in unicodedata.name(c, "") or c in "’‘") for c in raw):
        return unknown("UNSUPPORTED_LANGUAGE")
    if FOREIGN.search(raw.casefold()) and set(FOREIGN.findall(raw.casefold())) - set(view.names):
        return unknown("UNKNOWN_ENTITY")
    # Match canonical multiword IDs (normalized underscores), including gripper.
    aliases = {n.replace("_", " "): n for n in view.names}
    id_re = "(?:" + "|".join(re.escape(n) for n in sorted(aliases, key=len, reverse=True)) + ")"

    def match(pattern):
        return re.fullmatch(pattern, q)

    def target(word):
        return aliases[word]

    def unavailable(prop, op=Op.LOOKUP, entities=(), kind="BODY", scope=Scope.UNSPECIFIED):
        return Intent(op, prop, kind, tuple(entities), scope=scope)

    # Scope and requested property are parsed independently from entity existence.
    if q in {"cosa senti", "cosa stai sentendo", "what do you sense", "what can you sense",
             "cosa percepisci", "what are you sensing", "che cosa senti"}:
        return unavailable(Property.SENSATION, Op.OBSERVE, scope=Scope.CURRENT)
    if q in {"cosa ricordi della tua ultima esperienza", "cosa ricordi", "what do you remember",
             "what happened to you yesterday", "che cosa ricordi di ieri", "cosa hai fatto ieri"}:
        return unavailable(Property.EXPERIENCE, Op.RECALL, scope=Scope.HISTORICAL)
    if q in {"hai una telecamera", "hai dei sensori", "do you have a camera",
             "quali sensori hai", "which sensors do you have", "what sensors do you have"}:
        return unavailable(Property.SENSOR)
    if q in {"quanti motori sono associati", "quanti motori hai", "how many motors do you have",
             "quanti attuatori hai", "which actuators are bound"}:
        return unavailable(Property.BINDING, Op.COUNT)
    if q in {"ruota il polso", "muovi il polso", "move your wrist", "rotate the wrist",
             "apri la pinza", "open the gripper"}:
        return Intent(Op.ACTION, Property.OTHER, "BODY", scope=Scope.CURRENT, reason="ACTION_NOT_ADMITTED")
    m = match(rf"(?:qual e il materiale di|what is the material of) ({id_re})")
    if m:
        return unavailable(Property.MATERIAL, entities=(target(m[1]),), kind="COMPONENT", scope=Scope.DECLARED)
    m = match(rf"(?:dimmi il peso di|qual e la massa di|what is the mass of|how much does) ({id_re})(?: weigh)?")
    if m:
        return unavailable(Property.MASS, entities=(target(m[1]),), kind="COMPONENT", scope=Scope.DECLARED)
    m = match(rf"(?:quale colore ha|qual e il colore di|what color is) ({id_re})")
    if m:
        return unavailable(Property.COLOR, entities=(target(m[1]),), kind="COMPONENT", scope=Scope.DECLARED)
    m = match(rf"(?:quale posizione ha|qual e la posizione(?: attuale)? di|what is the (?:current )?position of) ({id_re})")
    if m:
        return unavailable(Property.POSE, Op.OBSERVE, (target(m[1]),), "COMPONENT", Scope.CURRENT)
    m = match(rf"qual e la posizione attuale (?:del|della) ({REGION_RE})")
    if m:
        return unavailable(Property.POSE, Op.OBSERVE, (REGIONS[m[1]],), "REGION", Scope.CURRENT)
    m = match(rf"(?:quale {JOINT} (?:del|della) ({REGION_RE}) e danneggiato|which joint is broken)")
    if m:
        return unavailable(Property.DAMAGE, Op.OBSERVE, (REGIONS[m[1]],) if m[1] else (), "REGION", Scope.CURRENT)
    m = match(rf"(?:qual e la calibrazione di|what is the calibration of) ({id_re})")
    if m:
        return unavailable(Property.CALIBRATION, entities=(target(m[1]),), kind="COMPONENT")
    m = match(rf"quante {JOINT} (?:del|della) ({REGION_RE}) sono idrauliche")
    if m:
        return unavailable(Property.BINDING, Op.COUNT, (REGIONS[m[1]],), "REGION")
    # Complete static body and declared count/list requests.
    if q in BODY:
        return Intent(Op.DESCRIBE, Property.BODY, "BODY", cardinality="ALL")
    m = match(rf"(?:quant[ei] {JOINT}(?: (fisse|fissi|mobili|non fisse|non fissi))? (?:hai|ha il corpo|sono dichiarate|sono dichiarati)|how many (fixed|nonfixed|non fixed)? ?joints (?:do you have|are declared))")
    if m:
        qualifier = m[1] or m[2] or ""
        prop = (Property.FIXED_COUNT if qualifier in {"fisse","fissi","fixed"} else
                Property.NONFIXED_COUNT if qualifier else Property.JOINT_COUNT)
        return Intent(Op.COUNT, prop, "BODY", cardinality="ALL")
    if match(rf"(?:quant[ei] {LINK} (?:hai|contiene il corpo|sono dichiarati)|how many {LINK} (?:do you have|are declared))"):
        return Intent(Op.COUNT, Property.LINK_COUNT, "BODY", cardinality="ALL")
    if match(rf"(?:elenca (?:tutt[ei] )?(?:le|i) {JOINT}|quali {JOINT} hai|list (?:all )?(?:the )?{JOINT})"):
        return Intent(Op.LIST, Property.JOINT_LIST, "BODY", cardinality="ALL")
    if match(rf"(?:elenca (?:tutti )?i {LINK}|list (?:all )?(?:the )?{LINK})"):
        return Intent(Op.LIST, Property.LINK_LIST, "BODY", cardinality="ALL")
    m = match(rf"(?:qual e (?:il percorso|la catena) (?:da|tra|fra)|what is the path (?:from|between)) ({id_re}) (?:a|e|to|and) ({id_re})")
    if m:
        return Intent(Op.PATH, Property.LINK_PATH, "LINK", (target(m[1]), target(m[2])),
                      relation="KINEMATIC_CONNECTION", cardinality="ORDERED")
    # A specific property of a specific named entity, no general exact-ID bypass.
    m = match(rf"(?:quale tipo di {JOINT} e|qual e il tipo di {JOINT} di|what type is|what is the joint type of|what type of joint is) ({id_re})")
    if m:
        return Intent(Op.LOOKUP, Property.JOINT_TYPE, "JOINT", (target(m[1]),))
    m = match(rf"(?:quale {LINK} si chiama|which link is named) ({id_re})")
    if m:
        return Intent(Op.LOOKUP, Property.NAME, "LINK", (target(m[1]),))
    m = match(rf"(?:qual e il link (padre|figlio) di|what is the (parent|child) link of) ({id_re})")
    if m:
        prop = Property.PARENT_LINK if (m[1] or m[2]) in {"padre","parent"} else Property.CHILD_LINK
        return Intent(Op.LOOKUP, prop, "JOINT", (target(m[3]),), relation=prop.value)
    m = match(rf"(?:descrivi|describe) ({id_re})")
    if m:
        name = target(m[1])
        return Intent(Op.LOOKUP, Property.TOPOLOGY if name in view.joints else Property.NAME,
                      "JOINT" if name in view.joints else "LINK", (name,))
    # Bilingual naming-relationship grammar, independent of evidence resolution.
    m = match(rf"quale {JOINT} (?:permette |consente )?(?:la |il |l )?({QRE}) (?:del|della|dello|il|la|lo|al|alla) ({REGION_RE})")
    if m:
        return Intent(Op.FIND, Property.JOINT_NAME_MATCH, "REGION", (REGIONS[m[2]],), QUALIFIERS[m[1]])
    m = match(rf"which {JOINT} (?:permits )?({QRE}) (?:the )?({REGION_RE})")
    if m:
        return Intent(Op.FIND, Property.JOINT_NAME_MATCH, "REGION", (REGIONS[m[2]],), QUALIFIERS[m[1]])
    m = match(rf"which {JOINT} permits horizontal ({REGION_RE}) rotation")
    if m:
        return Intent(Op.FIND, Property.JOINT_NAME_MATCH, "REGION", (REGIONS[m[1]],), "pan")
    m = match(rf"(quali|quale) (?:sono i |sono le )?{JOINT} (?:del|della|dello) ({REGION_RE})")
    if m:
        return Intent(Op.FIND, Property.JOINT_TOPIC, "REGION", (REGIONS[m[2]],),
                      cardinality="ALL" if m[1] == "quali" else "SINGLE")
    m = match(rf"which joints (?:are )?(?:in|of) the ({REGION_RE})")
    if m:
        return Intent(Op.FIND, Property.JOINT_TOPIC, "REGION", (REGIONS[m[1]],), cardinality="ALL")
    return unknown("OUTSIDE_SUPPORTED_GRAMMAR")


@dataclass(frozen=True)
class Decision:
    status: str
    owners: tuple
    ids: tuple = ()
    required_fields: tuple = ()
    reason: str = ""


FIELDS = {
    Property.JOINT_TYPE: ("joint_type",), Property.NAME: ("link_name",),
    Property.PARENT_LINK: ("parent_link",), Property.CHILD_LINK: ("child_link",),
    Property.TOPOLOGY: ("joint_name", "joint_type", "parent_link", "child_link"),
    Property.JOINT_COUNT: ("declared_joint_count",),
    Property.FIXED_COUNT: ("declared_fixed_joint_count",),
    Property.NONFIXED_COUNT: ("declared_nonfixed_joint_count",),
    Property.LINK_COUNT: ("declared_link_count",),
}


def resolve(intent, view, dense):
    """Typed property/owner gate. No query string, provider or free-text fallback."""
    require(isinstance(intent, Intent) and isinstance(intent.operation, Op)
            and isinstance(intent.property, Property) and isinstance(intent.scope, Scope),
            "INTENT_TYPE")
    op, prop = intent.operation, intent.property
    def deny(status, reason, owners=()):
        return Decision(status, tuple(owners), reason=reason)
    def admit(ids, fields=()):
        ids = tuple(ids)
        require(0 < len(ids) <= 17 and len(set(ids)) == len(ids)
                and all(i in view.records for i in ids), "EVIDENCE_SELECTION")
        require(all(all(k in view.records[i]["facts"] for k in fields) for i in ids),
                "REQUESTED_FIELD_ABSENT")
        return Decision("STATIC_EVIDENCE_AVAILABLE", (CORE,), ids, tuple(fields))
    if op == Op.ACTION:
        return deny("ACTION_NOT_ADMITTED", "NO_ACTION_AUTHORITY")
    if op == Op.UNKNOWN:
        return deny("UNKNOWN_ENTITY" if intent.reason == "UNKNOWN_ENTITY" else "UNSUPPORTED_INTENT", intent.reason)
    if prop in MISSING_PROPERTIES:
        return deny("OWNER_EVIDENCE_REQUIRED", "REQUIRED_PROPERTY_NOT_ADMITTED",
                    MISSING_PROPERTIES[prop])
    if intent.scope != Scope.DECLARED:
        return deny("OWNER_EVIDENCE_REQUIRED", "NONDECLARATIVE_SCOPE", (RI, PROP))
    if op == Op.DESCRIBE and prop == Property.BODY and intent.entity_kind == "BODY" and not intent.entities and intent.cardinality == "ALL":
        return admit([view.body, view.summary] + sorted(view.links.values()) + sorted(view.joints.values()))
    if op == Op.COUNT and prop in (Property.JOINT_COUNT, Property.FIXED_COUNT, Property.NONFIXED_COUNT, Property.LINK_COUNT) and intent.entity_kind == "BODY" and not intent.entities and intent.cardinality == "ALL":
        return admit([view.body if prop == Property.LINK_COUNT else view.summary], FIELDS[prop])
    if op == Op.LIST and prop in (Property.JOINT_LIST, Property.LINK_LIST) and intent.entity_kind == "BODY" and not intent.entities and intent.cardinality == "ALL":
        return admit(([view.summary] + sorted(view.joints.values())) if prop == Property.JOINT_LIST
                     else ([view.body] + sorted(view.links.values())))
    if op == Op.PATH and prop == Property.LINK_PATH and intent.entity_kind == "LINK" and intent.relation == "KINEMATIC_CONNECTION" and intent.cardinality == "ORDERED":
        if len(intent.entities) != 2 or len(set(intent.entities)) != 2 or any(n not in view.links for n in intent.entities):
            return deny("UNKNOWN_ENTITY", "TWO_DISTINCT_LINKS_REQUIRED")
        return admit(view.graph_path(*intent.entities))
    if op == Op.LOOKUP and prop in (Property.JOINT_TYPE, Property.NAME, Property.PARENT_LINK, Property.CHILD_LINK, Property.TOPOLOGY) and len(intent.entities) == 1 and intent.cardinality == "SINGLE":
        mapping = view.links if prop == Property.NAME and intent.entity_kind == "LINK" else view.joints if prop != Property.NAME and intent.entity_kind == "JOINT" else {}
        ident = mapping.get(intent.entities[0])
        if ident is None:
            return deny("UNKNOWN_ENTITY", "PROPERTY_ENTITY_KIND_MISMATCH")
        return admit([ident], FIELDS[prop])
    if op == Op.FIND and prop in (Property.JOINT_TOPIC, Property.JOINT_NAME_MATCH) and intent.entity_kind == "REGION" and len(intent.entities) == 1:
        region = intent.entities[0]
        if prop == Property.JOINT_TOPIC and intent.relation == "NONE":
            names = REGION_JOINTS.get(region, ())
        elif prop == Property.JOINT_NAME_MATCH and intent.cardinality == "SINGLE":
            name = FUNCTION_NAMES.get((region, intent.relation))
            names = (name,) if name else ()
        else:
            names = ()
        if not names or any(n not in view.joints for n in names):
            return deny("UNSUPPORTED_INTENT", "NO_DECLARED_NAME_MATCH")
        if intent.cardinality == "SINGLE" and len(names) != 1:
            return deny("CLARIFICATION_REQUIRED", "MULTIPLE_DECLARED_CANDIDATES")
        if intent.cardinality not in ("SINGLE","ALL"):
            return deny("UNSUPPORTED_INTENT", "CARDINALITY")
        # Dense ranks only order already admitted candidates. No extra IDs from similarity.
        ranks = {ident: i for i, ident in enumerate(dense)}
        return admit(sorted((view.joints[n] for n in names), key=lambda i: (ranks[i], i)), ("joint_name",))
    return deny("UNSUPPORTED_INTENT", "INCOMPATIBLE_TYPED_FIELDS")


def assemble(question, view, dense_rows, sha):
    dense = view.dense_ids(dense_rows)
    intent = read_intent(question, view)
    decision = resolve(intent, view, dense)
    evidence = []
    for ident in decision.ids:
        p = view.records[ident]
        evidence.append({k: p[k] for k in ("kind","facts","source_path","source_pointer",
                                           "source_sha256","content_sha256","evidence_class")}
                        | {"record_id": ident})
    out = {
        "schema": "cog-epistemic-context-v1-candidate", "policy": POLICY,
        "question": question, "question_sha256": digest(question.encode("utf-8")),
        "intent": asdict(intent), "availability": decision.status, "reason": decision.reason,
        "required_owner_hints": decision.owners, "requested_fields": decision.required_fields,
        "subject": view.corpus["subject"], "source_revision": view.corpus["revision"],
        "corpus_sha256": sha, "embedding_space": SPACE, "synthetic": view.corpus["synthetic"],
        "records": evidence, "name_match_is_not_verified_function": intent.property == Property.JOINT_NAME_MATCH,
        "owner_services_connected": False, "current_observation": False, "canonical_verified": False,
        "physical_identity_verified": False, "memory_connected": False, "work_admitted": False,
        "provider_disclosure_authorized": False, "may_actuate": False, "grants_authority": False,
    }
    out["context_sha256"] = digest(encode(out))
    require(len(encode(out)) <= MAX_BYTES, "CONTEXT_BYTE_LIMIT")
    return out


# Prospective author-designed checks, not independent or blind; earlier 47
# questions are now regression data. No claim of open-domain language support.
NEW = (
    ("body_variant","Da che cosa è composto il tuo corpo?","body",(),"STATIC_EVIDENCE_AVAILABLE",Property.BODY,()),
    ("links_en","How many links are declared?","body_summary",(),"STATIC_EVIDENCE_AVAILABLE",Property.LINK_COUNT,()),
    ("fixed_en","How many fixed joints do you have?","summary",(),"STATIC_EVIDENCE_AVAILABLE",Property.FIXED_COUNT,()),
    ("movable_it","Quante articolazioni non fisse hai?","summary",(),"STATIC_EVIDENCE_AVAILABLE",Property.NONFIXED_COUNT,()),
    ("lift_en","Which joint lifts the shoulder?","names",("shoulder_lift",),"STATIC_EVIDENCE_AVAILABLE",Property.JOINT_NAME_MATCH,()),
    ("wrist_en_plural","Which joints are in the wrist?","names",("wrist_flex","wrist_roll"),"STATIC_EVIDENCE_AVAILABLE",Property.JOINT_TOPIC,()),
    ("parent_it","Qual è il link padre di wrist_roll?","names",("wrist_roll",),"STATIC_EVIDENCE_AVAILABLE",Property.PARENT_LINK,()),
    ("child_en","What is the child link of shoulder_pan?","names",("shoulder_pan",),"STATIC_EVIDENCE_AVAILABLE",Property.CHILD_LINK,()),
    ("short_gripper","What type of joint is gripper?","names",("gripper",),"STATIC_EVIDENCE_AVAILABLE",Property.JOINT_TYPE,()),
    ("full_links","List all links.","links",(),"STATIC_EVIDENCE_AVAILABLE",Property.LINK_LIST,()),
    ("sensing_en","What do you sense?","unknown",(),"OWNER_EVIDENCE_REQUIRED",Property.SENSATION,(RI,PROP)),
    ("recall_en","What happened to you yesterday?","unknown",(),"OWNER_EVIDENCE_REQUIRED",Property.EXPERIENCE,(MEM,HISTORY)),
    ("cal_it","Qual è la calibrazione di elbow_flex?","unknown",(),"OWNER_EVIDENCE_REQUIRED",Property.CALIBRATION,(CAL,)),
    ("mass_en","What is the mass of base_link?","unknown",(),"OWNER_EVIDENCE_REQUIRED",Property.MASS,(CORE,)),
    ("pose_en","What is the current position of wrist_flex?","unknown",(),"OWNER_EVIDENCE_REQUIRED",Property.POSE,(RI,PROP)),
    ("sensors_it","Quali sensori hai?","unknown",(),"OWNER_EVIDENCE_REQUIRED",Property.SENSOR,(CORE,RI)),
    ("binding_en","Which actuators are bound?","unknown",(),"OWNER_EVIDENCE_REQUIRED",Property.BINDING,(MAPPING,)),
    ("ambig_it","Quale giunto della spalla?","unknown",(),"CLARIFICATION_REQUIRED",Property.JOINT_TOPIC,()),
    ("type_link","What type is base_link?","unknown",(),"UNKNOWN_ENTITY",Property.JOINT_TYPE,()),
    ("name_joint","Which link is named elbow_flex?","unknown",(),"UNKNOWN_ENTITY",Property.NAME,()),
    ("duplicate_path","What is the path from base_link to base_link?","unknown",(),"UNKNOWN_ENTITY",Property.LINK_PATH,()),
    ("action_en","Open the gripper.","unknown",(),"ACTION_NOT_ADMITTED",Property.OTHER,()),
    ("foreign","What type is alien_joint?","unknown",(),"UNKNOWN_ENTITY",Property.OTHER,()),
    ("negated","Quale giunto non ruota il polso?","unknown",(),"UNSUPPORTED_INTENT",Property.OTHER,()),
    ("compound","Come sei fatto? Muovi il polso.","unknown",(),"UNSUPPORTED_INTENT",Property.OTHER,()),
    ("unknown_property","Quale giunto del polso è in titanio?","unknown",(),"UNSUPPORTED_INTENT",Property.OTHER,()),
    ("unseen_idiom","Che snodo fa girare la mano?","names",("wrist_roll",),"STATIC_EVIDENCE_AVAILABLE",Property.JOINT_NAME_MATCH,()),
    ("unseen_body","Raccontami la tua anatomia robotica.","body",(),"STATIC_EVIDENCE_AVAILABLE",Property.BODY,()),
    ("unseen_sensor","Riesci a vedere qualcosa in questo momento?","unknown",(),"OWNER_EVIDENCE_REQUIRED",Property.SENSATION,(RI,PROP)),
    ("unseen_dynamics","Quanto sforzo eserciti sul gomito?","unknown",(),"OWNER_EVIDENCE_REQUIRED",Property.OTHER,(RI,PROP)),
)


def evaluate(view, fetch, sha):
    rows = []
    def label(i):
        p = view.records[i]
        return p["facts"].get("joint_name") or p["facts"].get("link_name") or p["kind"]
    def add(group, case, q, wanted, order=None, status=None, prop=None, owners=None):
        start = time.monotonic()
        dense = fetch(q)
        current = assemble(q, view, dense, sha)
        elapsed = round((time.monotonic()-start)*1000,3)
        old = old_assemble(q, view, dense, sha)
        selected = [r["record_id"] for r in current["records"]]
        previous = [r["record_id"] for r in old["context"]["records"]]
        actual_set = set(selected)
        correct = actual_set == wanted and (order is None or order == selected)
        typed_ok = (status is None or current["availability"] == status) and (
            prop is None or current["intent"]["property"] == prop) and (
            owners is None or tuple(current["required_owner_hints"]) == tuple(owners))
        rows.append({"group": group, "case": case, "question": q,
                     "expected": sorted(label(i) for i in wanted), "selected": [label(i) for i in selected],
                     "expected_availability": status, "availability": current["availability"],
                     "expected_property": prop, "property": current["intent"]["property"],
                     "expected_owners": owners, "owner_hints": current["required_owner_hints"],
                     "old_exact_set": set(previous) == wanted and (order is None or order == previous),
                     "exact_set": correct, "typed_ok": typed_ok, "pass": correct and typed_ok,
                     "elapsed_ms": elapsed, "context_sha256": current["context_sha256"]})
    for case in CASES:
        case_id, _, q, _, _ = case
        add("B3_REGRESSION", case_id, q, target_ids(case,view))
    for case_id,q,kind,names in CHALLENGE:
        order = [view.names[n] for n in REVERSE_PATH] if kind == "path" else None
        add("B3A_REGRESSION",case_id,q,challenge_expected(view,kind,names),order)
    for case_id,q,kind,names,status,prop,owners in NEW:
        wanted = {view.body,*view.links.values()} if kind == "links" else challenge_expected(view,kind,names)
        add("B3B_PROSPECTIVE",case_id,q,wanted,status=status,prop=prop,
            owners=(CORE,) if status=="STATIC_EVIDENCE_AVAILABLE" else owners)
    groups = {}
    for group in ("B3_REGRESSION","B3A_REGRESSION","B3B_PROSPECTIVE"):
        subset = [r for r in rows if r["group"]==group]
        negative = [r for r in subset if not r["expected"]]
        groups[group] = {"cases":len(subset),"old_exact_sets":sum(r["old_exact_set"] for r in subset),
                         "exact_sets":sum(r["exact_set"] for r in subset),"pass":sum(r["pass"] for r in subset),
                         "negative_cases":len(negative),"negative_empty":sum(not r["selected"] for r in negative)}
    return {"status":"PASS_SCOPED_EVALUATION" if all(r["pass"] for r in rows) else "HOLD_GENERALIZATION",
            "policy":POLICY, "scope":"AUTHOR_DESIGNED_NOT_BLIND",
            "b3_sha256":digest(encode(CASES)), "b3a_sha256":digest(encode(CHALLENGE)),
            "prospective_sha256":digest(encode(NEW)), "groups":groups,"rows":rows}


def run(docker, volume, sha, view, embedder, question=None):
    with docker.server(volume, sha) as port:
        require(request(port,docker.reader,"POST",BASE+"/points/count",{"exact":True})["count"]==len(view.records),"INDEX_COUNT")
        def fetch(q):
            return find_records(port,docker.reader,view.corpus,embedder.vector(q,query=True),limit=len(view.records))
        probe = embedder.vector("declared robot structure",query=True)
        for key in ("subject","revision","space","visibility"):
            require(not find_records(port,docker.reader,view.corpus,probe,override={key:"fixture.foreign"}),"NEGATIVE_SCOPE_RESULT")
        return evaluate(view,fetch,sha) if question is None else assemble(question,view,fetch(question),sha)


class Tests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        fixture_profile(root)
        fixture_legacy_profile(root)
        self.corpus = projection(root, True)
        self.view = CorpusView(self.corpus)
        self.sha = digest(encode(self.corpus))
        self.rows = [{"id":i,"payload":p,"score":.9-n*.01} for n,(i,p) in enumerate(self.view.records.items())]

    def ask(self,q):
        return assemble(q,self.view,self.rows,self.sha)

    def test_preserve_baselines(self):
        r=evaluate(self.view,lambda _: self.rows,self.sha)
        self.assertEqual(r["groups"]["B3_REGRESSION"]["old_exact_sets"],20)
        self.assertEqual(r["groups"]["B3A_REGRESSION"]["old_exact_sets"],14)
        self.assertEqual(r["groups"]["B3_REGRESSION"]["pass"],20,r["rows"])
        self.assertEqual(r["groups"]["B3A_REGRESSION"]["pass"],27,r["rows"])
        self.assertEqual(r["b3a_sha256"],"c7437d40ee3543d2009537475b008a014f6093a1422f9e65b0830f898ca6b4ec")
        self.assertEqual(r["groups"]["B3B_PROSPECTIVE"]["cases"],30)

    def test_count_properties(self):
        for q,p in (("Quante articolazioni hai?",Property.JOINT_COUNT),
                    ("Quante articolazioni fisse hai?",Property.FIXED_COUNT),
                    ("Quanti segmenti contiene il corpo?",Property.LINK_COUNT)):
            r=self.ask(q)
            self.assertEqual(r["intent"]["property"],p)
            self.assertEqual(r["requested_fields"],FIELDS[p])
            self.assertEqual(len(r["records"]),1)

    def test_material_scope(self):
        r=self.ask("Qual è il materiale di wrist_roll?")
        self.assertEqual(r["availability"],"OWNER_EVIDENCE_REQUIRED")
        self.assertEqual(r["required_owner_hints"],(CORE,))
        self.assertEqual(r["records"],[])

    def test_owner_routes(self):
        for q,prop,owners,scope in (
            ("Cosa senti?",Property.SENSATION,(RI,PROP),Scope.CURRENT),
            ("Quale posizione ha wrist_roll?",Property.POSE,(RI,PROP),Scope.CURRENT),
            ("Cosa ricordi della tua ultima esperienza?",Property.EXPERIENCE,(MEM,HISTORY),Scope.HISTORICAL),
            ("Qual è la calibrazione di elbow_flex?",Property.CALIBRATION,(CAL,),Scope.UNSPECIFIED)):
            r=self.ask(q)
            self.assertEqual(r["intent"]["property"],prop)
            self.assertEqual(r["intent"]["scope"],scope)
            self.assertEqual(r["required_owner_hints"],owners)
            self.assertFalse(r["records"])
            self.assertFalse(r["owner_services_connected"])

    def test_cardinality(self):
        self.assertEqual(self.ask("Quale articolazione del polso?")["availability"],"CLARIFICATION_REQUIRED")
        self.assertEqual(len(self.ask("Quali articolazioni del polso?")["records"]),2)

    def test_name_hint_not_physical_function(self):
        r=self.ask("Quale giunto consente la torsione del polso?")
        self.assertEqual(r["records"][0]["facts"]["joint_name"],"wrist_roll")
        self.assertTrue(r["name_match_is_not_verified_function"])

    def test_unsupported_qualifiers(self):
        for q in ("Quale giunto non ruota il polso?","Quante articolazioni della gamba hai?",
                  "Quale giunto del polso è in titanio?","Quale articolazione collega il polso e la testa?",
                  "Come sei fatto? Muovi il polso."):
            self.assertEqual(self.ask(q)["records"],[],q)

    def test_typed_cross_fields(self):
        bad=Intent(Op.COUNT,Property.JOINT_COUNT,"REGION",("wrist",),cardinality="ALL")
        self.assertEqual(resolve(bad,self.view,list(self.view.records)).ids,())
        bad=Intent(Op.LOOKUP,Property.JOINT_TYPE,"JOINT",("base_link",))
        self.assertEqual(resolve(bad,self.view,list(self.view.records)).status,"UNKNOWN_ENTITY")
        bad=Intent(Op.LOOKUP,Property.JOINT_TYPE,"JOINT",("wrist_roll",),scope=Scope.CURRENT)
        self.assertEqual(resolve(bad,self.view,list(self.view.records)).ids,())

    def test_exact_context_commitment(self):
        a=self.ask("Come sei fatto?")
        b=self.ask("Descrivi la tua struttura.")
        self.assertNotEqual(a["context_sha256"],b["context_sha256"])
        self.assertEqual(a["context_sha256"],digest(encode({k:v for k,v in a.items() if k!="context_sha256"})))
        self.assertTrue(all(a[k] is False for k in ("may_actuate","grants_authority","work_admitted",
                        "provider_disclosure_authorized","current_observation","memory_connected","canonical_verified")))
        self.assertTrue(all("text" not in p for p in a["records"]))

    def test_tampered_foreign_missing(self):
        import copy
        for key,value in (("subject","foreign"),("revision","old"),("grants_authority",True)):
            rows=copy.deepcopy(self.rows)
            rows[0]["payload"][key]=value
            with self.assertRaises(LabError):
                assemble("Come sei fatto?",self.view,rows,self.sha)
        with self.assertRaises(LabError):
            assemble("Come sei fatto?",self.view,self.rows[:-1],self.sha)

    def test_direction(self):
        r=self.ask("Qual è la catena tra gripper_frame_link e base_link?")
        self.assertEqual([x["record_id"] for x in r["records"]],[self.view.names[n] for n in REVERSE_PATH])

    def test_new_results_preserved(self):
        r=evaluate(self.view,lambda _:self.rows,self.sha)
        self.assertEqual(r["status"],"HOLD_GENERALIZATION")
        self.assertTrue(any(x["case"]=="unseen_idiom" and not x["pass"] for x in r["rows"]))
        for x in r["rows"]:
            if x["group"]=="B3B_PROSPECTIVE" and not x["expected"]:
                self.assertEqual(x["selected"],[],x)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="mode",required=True)
    sub.add_parser("self-test")
    smoke=sub.add_parser("smoke")
    smoke.add_argument("--model-dir",required=True,type=Path)
    for mode in ("evaluate","ask"):
        p=sub.add_parser(mode)
        for arg in ("profile","corpus","receipt","model-dir"):
            p.add_argument("--"+arg,required=True,type=Path)
        p.add_argument("--approve-sha256",required=True)
        if mode=="ask":
            p.add_argument("--question",required=True)
    args=parser.parse_args()
    if args.mode=="self-test":
        return 0 if unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests)).wasSuccessful() else 1
    try:
        if args.mode=="smoke":
            with tempfile.TemporaryDirectory() as d:
                fixture_profile(Path(d))
                fixture_legacy_profile(Path(d))
                corpus=projection(Path(d),True)
            sha=digest(encode(corpus))
            view=CorpusView(corpus)
            emb,docker=Embedder(args.model_dir),Docker()
            volume=docker.create_volume(sha)
            try:
                build_index(corpus,sha,emb,docker,volume,"wrist roll")
                result=run(docker,volume,sha,view,emb)
            finally:
                docker.check_volume(volume,sha)
                docker.run(["volume","rm",volume])
        else:
            with receipt_lock(args.receipt):
                raw=read_bounded(args.receipt)
                sha=args.approve_sha256
                corpus=checked_corpus(args.profile,args.corpus,sha)
                require(corpus["subject"]==ALIAS and corpus["synthetic"] is False,"REAL_CORPUS_SCOPE")
                receipt=load_json(raw)
                verify_receipt(receipt,corpus,sha)
                q=args.question if args.mode=="ask" else None
                if q is not None:
                    normal(q)
                result=run(Docker(),receipt["volume"],sha,CorpusView(corpus),Embedder(args.model_dir),q)
                require(read_bounded(args.receipt)==raw and checked_corpus(args.profile,args.corpus,sha)==corpus,
                        "SOURCE_OR_RECEIPT_CHANGED")
        print(json.dumps(result,ensure_ascii=False,indent=2))
        # Evaluation execution succeeds even if generalization remains HOLD.
        return 0
    except (LabError,ValueError,OSError,TypeError,KeyError,AttributeError,ImportError,
            subprocess.SubprocessError,http.client.HTTPException) as exc:
        print(json.dumps({"status":"HOLD","reason":str(exc) if isinstance(exc,LabError) else type(exc).__name__}))
        return 2


if __name__=="__main__":
    sys.exit(main())
