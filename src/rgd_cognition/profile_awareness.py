"""C.2 local disclosure of selected source declarations, never an identity authority.

Only the already inspected Core snapshot is consumed. No file loading, Core
replacement, model, persistence, runtime selection, or effect admission here.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import math
import re
import unicodedata

from .contracts import local_digest

KERNEL = "00_core/kernel.jsonc"
BODY = "01_foundation/description.jsonc"
SKILLS = "03_agency/skills_library.jsonc"
SOCIAL = "02_operation/social_identity.jsonc"
ALIGNMENT = "04_volition/alignment.jsonc"
ORCHESTRA = "04_volition/orchestra.jsonc"
ASPIRATIONS = "04_volition/aspirations.jsonc"
PUBLIC_FIELDS = ("public_name_str", "primary_role_str", "preferred_pronoun_str")
# The two exact fields already editable by RGD Profile 01A.
SOFT_FIELDS = (
    ("drivers_weights", "task_success_weight_float"),
    ("cognitive_routing_weights", "divergent_thinking_weight_float"),
)
TOPICS = ("identity", "name", "body", "capabilities", "preferences", "aspirations", "limits", "all")
TOPIC_SECTIONS = {
    "identity": ("kernel", "persona", "body", "capabilities"),
    "name": ("kernel", "persona"),
    "body": ("body",),
    "capabilities": ("capabilities",),
    "preferences": ("persona", "orchestra"),
    "aspirations": ("aspirations",),
    "limits": ("alignment",),
    "all": ("kernel", "persona", "body", "capabilities", "alignment", "orchestra", "aspirations"),
}


@dataclass(frozen=True)
class Disclosure:
    """Explicit local viewing choice; not an owner authorization or live selection."""
    persona: bool = False
    aspirations: bool = False
    preferences: bool = False

    def __post_init__(self):
        if any(type(x) is not bool for x in (self.persona, self.aspirations, self.preferences)):
            raise ValueError("INVALID_LOCAL_DISCLOSURE")


def public_text(value):
    return (isinstance(value, str) and 1 <= len(value.strip()) <= 80 and len(value) <= 80
            and not any(unicodedata.category(c).startswith("C") for c in value))


def identifier(value):
    return isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}", value) is not None


def identifiers(values):
    if (not isinstance(values, list) or len(values) > 128
            or not all(identifier(x) for x in values) or len(set(values)) != len(values)):
        return None
    return values


def object_at(doc, key):
    value = doc.get(key)
    return value if isinstance(value, dict) else {}


def persona_fields(doc):
    group = object_at(doc, "persona_group")
    values = {k: group[k] for k in PUBLIC_FIELDS if k in group}
    return values if values and all(public_text(v) for v in values.values()) else None


def body_fields(doc):
    out = {}
    meta = object_at(doc, "meta_group")
    if identifier(meta.get("model_id_str")):
        out["model_id"] = meta["model_id_str"]
    # Counts of explicit declaration records only, not complete topology or DOF.
    # No legacy/split geometry interpretation here (Core #98 owns that boundary).
    joints = doc.get("joint_topology_map")
    if isinstance(joints, dict) and len(joints) <= 512 and all(identifier(k) and isinstance(v, dict) for k, v in joints.items()):
        out["declared_joint_records"] = len(joints)
    links = doc.get("kinematic_chain_list")
    if isinstance(links, list) and len(links) <= 512:
        names = [x.get("link_id_str") if isinstance(x, dict) else None for x in links]
        if all(identifier(x) for x in names) and len(set(names)) == len(names):
            out["declared_link_records"] = len(names)
    return out or None


def capability_fields(doc, projection):
    skills = doc.get("skills_map")
    if not isinstance(skills, dict):
        return None
    # Reuse the already validated COG-02 capability projection.
    ids = identifiers([row["capability_id"] for row in projection["declared_capabilities"]])
    if ids is None or set(ids) != set(skills):
        return None
    return {"declared_skill_ids": ids, "installation": "UNKNOWN",
            "availability": "UNKNOWN", "physical_verification": "UNKNOWN", "authorization": "NOT_GRANTED"}


def alignment_fields(doc):
    meta = object_at(doc, "meta_group")
    rows = doc.get("hard_invariants_list")
    if not isinstance(rows, list) or not identifier(meta.get("alignment_profile_id_str")):
        return None
    ids = identifiers([row.get("invariant_id_str") if isinstance(row, dict) else None for row in rows])
    return {"alignment_profile_id": meta["alignment_profile_id_str"], "invariant_ids": ids} if ids is not None else None


def orchestra_fields(doc, disclosure):
    rows = doc.get("profiles_list")
    if not isinstance(rows, list):
        return None
    ids = identifiers([row.get("profile_id_str") if isinstance(row, dict) else None for row in rows])
    if ids is None:
        return None
    out = {"declared_profile_ids": ids, "runtime_mode": "UNKNOWN", "weights_state": "WITHHELD"}
    if disclosure.preferences:
        default = next((row for row in rows if row["profile_id_str"] == "default"), None)
        out["weights_state"] = "UNSUPPORTED"
        if default is not None:
            weights = {}
            for group, key in SOFT_FIELDS:
                value = object_at(default, group).get(key)
                if type(value) in (float, int) and 0 <= value <= 1 and math.isfinite(value):
                    weights[key] = value
            if weights:
                out.update(weights_state="DISCLOSED", preference_profile="default", soft_weights=weights)
    return out


def aspiration_fields(doc):
    rows = doc.get("core_aspirations_list")
    if not isinstance(rows, list):
        return None
    ids = identifiers([row.get("aspiration_id_str") if isinstance(row, dict) else None for row in rows])
    return {"declared_aspiration_ids": ids, "progress": "UNKNOWN", "work_admission": "NOT_GRANTED"} if ids is not None else None


def project_selected(snapshot, captured, projection, disclosure):
    """Project only eligible fields from the same verified snapshot as COG-02."""
    if not isinstance(disclosure, Disclosure):
        raise ValueError("INVALID_LOCAL_DISCLOSURE")
    selected = {module.ref: module for module in snapshot.modules}

    def section(ref, permitted, project):
        if ref not in selected:
            return {"path": ref, "state": "UNSELECTED" if ref in captured else "ABSENT"}
        module = selected[ref]
        out = {"path": ref, "source_sha256": "sha256:" + module.sha256}
        if not permitted:
            return dict(out, state="WITHHELD")
        data = project(module.content)
        return dict(out, state="DISCLOSED", fields=data) if data is not None else dict(out, state="UNSUPPORTED")

    kernel = {"path": KERNEL, "source_sha256": "sha256:" + hashlib.sha256(captured[KERNEL]).hexdigest()}
    if identifier(snapshot.robot_id):
        kernel.update(state="DISCLOSED", fields={"kernel_reference_id": snapshot.robot_id,
                                                  "selected_module_count": len(selected)})
    else:
        kernel["state"] = "UNSUPPORTED"
    return {
        "kernel": kernel,
        "persona": section(SOCIAL, disclosure.persona, persona_fields),
        "body": section(BODY, True, body_fields),
        "capabilities": section(SKILLS, True, lambda doc: capability_fields(doc, projection)),
        "alignment": section(ALIGNMENT, True, alignment_fields),
        "orchestra": section(ORCHESTRA, True, lambda doc: orchestra_fields(doc, disclosure)),
        "aspirations": section(ASPIRATIONS, disclosure.aspirations, aspiration_fields),
    }


# A small explicit local command vocabulary, not a second general intent engine.
_QUESTIONS = {
    "identity": ("chi sei", "who are you", "qual è la tua identità", "what is your identity"),
    "name": ("come ti chiami", "qual è il tuo nome", "what is your name", "what's your name"),
    "body": ("quante articolazioni hai", "quanti giunti hai", "descrivi il tuo corpo",
             "how many joints do you have", "describe your body"),
    "capabilities": ("cosa sai fare", "quali sono le tue capacità", "what can you do", "what are your capabilities"),
    "preferences": ("quali sono le tue preferenze", "qual è la tua personalità", "what are your preferences", "what is your personality"),
    "aspirations": ("quali sono i tuoi obiettivi", "quali sono le tue aspirazioni", "what are your goals", "what are your aspirations"),
    "limits": ("quali sono i tuoi limiti", "what are your limitations"),
}
_QUESTION_TOPICS = {q: topic for topic, questions in _QUESTIONS.items() for q in questions}


def topic_for(question):
    if not isinstance(question, str):
        raise ValueError("INVALID_PROFILE_QUESTION")
    return _QUESTION_TOPICS.get(" ".join(question.strip().casefold().rstrip("?!." ).split()))


def render_report(report, language):
    it = language == "it"
    if not it and language != "en":
        raise ValueError("INVALID_LANGUAGE")
    if report["reference_status"] != "SOURCE_INTEGRITY_VERIFIED":
        return ("Non ho un profilo RGD fornito e verificato da consultare. Identità e attivazione non attestate."
                if it else "No supplied, integrity-verified RGD profile is available. Identity and activation are not attested.")
    intro = ("Sono il modulo Cognition di OpenRGD. Il profilo fornito e verificato nei contenuti dichiara:"
             if it else "I am the OpenRGD Cognition module. The supplied, integrity-verified profile declares:")
    names = {
        "kernel": ("Kernel", "Kernel"), "persona": ("Persona", "Persona"),
        "body": ("Corpo nominale", "Nominal body"), "capabilities": ("Capacità dichiarate", "Declared capabilities"),
        "alignment": ("Vincoli dichiarati", "Declared constraints"), "orchestra": ("Preferenze dichiarate", "Declared preferences"),
        "aspirations": ("Aspirazioni dichiarate", "Declared aspirations"),
    }
    states = {"ABSENT": ("assente", "absent"), "UNSELECTED": ("non selezionato dal kernel", "not selected by the kernel"),
              "WITHHELD": ("disclosure non richiesta", "disclosure not requested"),
              "UNSUPPORTED": ("forma non supportata", "unsupported shape")}
    labels = {
        "kernel_reference_id": ("riferimento kernel", "kernel reference"),
        "selected_module_count": ("moduli selezionati", "selected modules"),
        "public_name_str": ("nome pubblico", "public name"),
        "primary_role_str": ("ruolo", "role"), "preferred_pronoun_str": ("pronome", "pronoun"),
        "model_id": ("modello", "model"),
        "declared_joint_records": ("record di giunti", "joint records"),
        "declared_link_records": ("record di link", "link records"),
        "declared_skill_ids": ("skill", "skills"),
        "alignment_profile_id": ("profilo", "profile"),
        "invariant_ids": ("invarianti", "invariants"),
        "declared_profile_ids": ("profili Orchestra", "Orchestra profiles"),
        "declared_aspiration_ids": ("obiettivi dichiarati", "declared goals"),
    }
    lines = [intro]
    col = 0 if it else 1
    for name, section in report["sections"].items():
        if section["state"] != "DISCLOSED":
            lines.append(names[name][col] + ": " + states[section["state"]][col] + ".")
            continue
        fields = section["fields"]
        visible = []
        for key, label in labels.items():
            if key in fields:
                v = fields[key]
                visible.append(label[col] + "=" + (", ".join(v) or ("nessuno" if it else "none") if isinstance(v, list) else str(v)))
        if name == "orchestra":
            if fields["weights_state"] == "DISCLOSED":
                visible.append(("pesi soft del profilo default" if it else "default profile soft weights") + "=" +
                               ", ".join(k + ":" + str(v) for k, v in fields["soft_weights"].items()))
            else:
                visible.append("pesi " + states[fields["weights_state"]][col] if it else "weights " + states[fields["weights_state"]][col])
        lines.append(names[name][col] + ": " + "; ".join(visible) + ".")
    lines.append("Identità fisica e revisione attiva non attestate; capacità, stato fisico, modalità Orchestra e progressi non verificati."
                 if it else "Physical identity and active revision are not attested; capabilities, physical state, Orchestra mode and progress are unverified.")
    return "\n".join(lines)


def report_for(context, awareness, topic, language="it"):
    if topic not in TOPICS:
        raise ValueError("INVALID_PROFILE_TOPIC")
    if awareness is not None:
        if (context["reference_status"] != "SOURCE_INTEGRITY_VERIFIED" or
                awareness["context_revision"] != context["context_revision"] or awareness["source_root"] != context["source_root"]):
            raise ValueError("PROFILE_CONTEXT_MISMATCH")
    sections = {name: awareness["sections"][name] for name in TOPIC_SECTIONS[topic]} if awareness is not None else {}
    report = {
        "kind": "LOCAL_PROFILE_DECLARATION_PREVIEW", "topic": topic,
        "reference_status": context["reference_status"] if awareness is not None else "NONE",
        "source_root": context["source_root"] if awareness is not None else None,
        "context_revision": context["context_revision"],
        "knowledge_revision": awareness["knowledge_revision"] if awareness is not None else None,
        "identity_status": context["identity_status"], "sections": sections,
        "profile_selection_attested": False, "physical_identity_verified": False,
        "provider_attempted": False, "answer_admitted": False, "may_actuate": False,
        "work_admitted": False, "grants_authority": False,
    }
    report["text"] = render_report(report, language)
    report["report_sha256"] = local_digest(report)
    return report
