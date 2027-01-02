"""C.3 foreground conversation over the existing local runtime and evidence route.

One short-lived, typed focus; no transcript store, new interpreter, model,
retrieval implementation or authority. A resolved follow-up is local only.
"""
from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
import hashlib
import json
import re
from time import monotonic_ns
import unicodedata

from .contracts import local_digest
from .profile_awareness import TOPICS
from .connected_context import ConnectedContext


TTL_NS = 120_000_000_000
# Small explicit reference vocabulary, not a second general intent grammar.
PROFILE_FOLLOWUPS = {
    "e il nome": "name", "e il tuo nome": "name", "and your name": "name",
    "e il corpo": "body", "e il tuo corpo": "body", "and your body": "body",
    "e le capacità": "capabilities", "e le tue capacità": "capabilities",
    "and your capabilities": "capabilities",
    "e le preferenze": "preferences", "e le tue preferenze": "preferences",
    "and your preferences": "preferences",
    "e gli obiettivi": "aspirations", "e le aspirazioni": "aspirations",
    "e le tue aspirazioni": "aspirations", "and your goals": "aspirations",
    "and your aspirations": "aspirations",
    "e i limiti": "limits", "e i tuoi limiti": "limits", "and your limits": "limits",
}
BODY_FOLLOWUPS = {
    "e i link": "Quanti link sono dichiarati?",
    "e quanti link": "Quanti link sono dichiarati?",
    "and the links": "How many links are declared?",
    "and how many links": "How many links are declared?",
    "e i giunti": "Quanti giunti sono dichiarati?",
    "and the joints": "How many joints are declared?",
    "e quelli fissi": "Quanti giunti fissi sono dichiarati?",
    "and the fixed ones": "How many fixed joints are declared?",
}
# C.2 has explicit nominal record counts, not fixed/movable topology.
PROFILE_BODY_FOLLOWUPS = set(BODY_FOLLOWUPS) - {"e quelli fissi", "and the fixed ones"}
JOINT_FOLLOWUPS = {
    "e il suo tipo": "Qual è il tipo di giunto di {entity}?",
    "and its type": "What is the joint type of {entity}?",
    "e il link padre": "Qual è il link padre di {entity}?",
    "and its parent link": "What is the parent link of {entity}?",
    "e il link figlio": "Qual è il link figlio di {entity}?",
    "and its child link": "What is the child link of {entity}?",
    "e la sua posizione attuale": "Qual è la posizione attuale di {entity}?",
    "and its current position": "What is the current position of {entity}?",
    "e la sua calibrazione": "Qual è la calibrazione di {entity}?",
    "and its calibration": "What is the calibration of {entity}?",
}
PROVENANCE = {"come lo sai", "da dove lo sai", "su cosa ti basi", "qual è la fonte",
              "come fai a saperlo", "how do you know", "what is your source", "what's your source"}
GREETINGS = {"ciao", "buongiorno", "buonasera", "salve", "hello", "hi", "good morning"}
THANKS = {"grazie", "grazie mille", "thank you", "thanks"}
BODY_PROPERTIES = {"BODY_STRUCTURE", "DECLARED_JOINT_COUNT", "DECLARED_LINK_COUNT",
                   "DECLARED_JOINTS", "DECLARED_LINKS", "DECLARED_FIXED_JOINT_COUNT",
                   "DECLARED_NONFIXED_JOINT_COUNT"}
ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,95}\Z")


def question_key(question):
    if (type(question) is not str or not 1 <= len(question.strip()) <= 384
            or len(question) > 384
            or any(unicodedata.category(c).startswith("C") for c in question)):
        raise ValueError("CONVERSATION_QUESTION_LIMIT")
    # Keep interior punctuation; a compound utterance cannot match an exact
    # follow-up by normalization that deletes its second clause.
    return " ".join(question.strip().casefold().rstrip("?!.").split())


def digest_question(q):
    return "sha256:" + hashlib.sha256(q.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class Focus:
    source: str
    topic: str | None
    entity: str | None
    body: bool
    reference: str
    source_refs: tuple[tuple[str, str], ...]
    evidence_sha256: str
    reply_sha256: str
    context_revision: str
    knowledge_revision: str | None
    expires_ns: int


def profile_text(report, language):
    """Conversational rendering of C.2's selected fields, no new facts."""
    it = language == "it"
    if report["reference_status"] != "SOURCE_INTEGRITY_VERIFIED":
        return report["text"]
    topic, sections = report["topic"], report["sections"]
    def fields(name):
        section = sections.get(name, {})
        return section.get("fields", {}) if section.get("state") == "DISCLOSED" else {}
    def unavailable(name):
        state = sections.get(name, {}).get("state")
        choices = {
            "UNSELECTED": ("Il modulo non è selezionato dal kernel del profilo fornito.",
                           "The module is not selected by the supplied profile's kernel."),
            "WITHHELD": ("La consultazione locale di questi dati non è stata richiesta.",
                         "Local disclosure of these fields has not been requested."),
            "ABSENT": ("Il profilo fornito non contiene questo modulo.",
                       "The supplied profile does not contain this module."),
        }
        return choices.get(state, ("Non dispongo di una dichiarazione utilizzabile.",
                                   "I do not have a usable declaration."))[0 if it else 1]
    persona, body = fields("persona"), fields("body")
    if topic == "identity":
        ref = fields("kernel").get("kernel_reference_id")
        text = "Sono Cognition, il modulo cognitivo di OpenRGD." if it else "I am Cognition, the OpenRGD cognitive module."
        if ref:
            text += (f" Il profilo fornito dichiara il riferimento {ref}." if it else
                     f" The supplied profile declares the reference {ref}.")
        if persona.get("public_name_str"):
            text += (f" Il nome pubblico dichiarato è {persona['public_name_str']}." if it else
                     f" Its declared public name is {persona['public_name_str']}.")
        if body.get("model_id"):
            text += (f" Il modello corporeo dichiarato è {body['model_id']}." if it else
                     f" Its declared body model is {body['model_id']}.")
        return text + (" Identità fisica e revisione attiva non sono attestate." if it else
                       " Physical identity and the active revision are not attested.")
    if topic == "name":
        name = persona.get("public_name_str")
        if name:
            return (f"Il nome pubblico dichiarato nel profilo fornito è {name}; non attesta la mia identità fisica."
                    if it else f"The supplied profile declares the public name {name}; this does not attest my physical identity.")
        return unavailable("persona") + (" Non posso attribuirmi un nome." if it else " I cannot claim a name.")
    if topic == "body":
        if not body:
            return unavailable("body")
        items = []
        if "model_id" in body:
            items.append(("modello " if it else "model ") + body["model_id"])
        for key, label in (("declared_joint_records", ("record di giunti", "joint records")),
                           ("declared_link_records", ("record di link", "link records"))):
            if key in body:
                items.append(f"{body[key]} {label[0 if it else 1]}")
        return (("Il profilo fornito dichiara " if it else "The supplied profile declares ") +
                ", ".join(items) + (". Sono dati nominali, non una misura o una topologia completa del robot."
                                    if it else ". These are nominal records, not measurements or a complete robot topology."))
    if topic == "capabilities":
        skills = fields("capabilities").get("declared_skill_ids")
        if skills is None:
            return unavailable("capabilities")
        names = ", ".join(skills) if skills else ("nessuna" if it else "none")
        return (f"Il profilo dichiara queste skill: {names}. Non so ancora quali siano installate, disponibili o autorizzate."
                if it else f"The profile declares these skills: {names}. I do not yet know which are installed, available or authorized.")
    if topic == "preferences":
        orchestra = fields("orchestra")
        weights = orchestra.get("soft_weights") if orchestra.get("weights_state") == "DISCLOSED" else None
        if not orchestra:
            return unavailable("orchestra")
        names = {"task_success_weight_float": ("successo del compito", "task success"),
                 "divergent_thinking_weight_float": ("pensiero divergente", "divergent thinking")}
        if weights:
            pairs = ", ".join(f"{names[k][0 if it else 1]} {v}" for k, v in weights.items() if k in names)
            return (f"Nel profilo Orchestra default sono dichiarati questi pesi soft: {pairs}. La modalità attiva non è verificata."
                    if it else f"The declared default Orchestra soft weights are: {pairs}. The active mode is unverified.")
        return ("Il profilo dichiara preferenze Orchestra, ma i pesi non sono disponibili per questa consultazione. La modalità attiva è sconosciuta."
                if it else "The profile declares Orchestra preferences, but weights are unavailable in this view. The active mode is unknown.")
    if topic == "aspirations":
        ids = fields("aspirations").get("declared_aspiration_ids")
        if ids is None:
            return unavailable("aspirations")
        names = ", ".join(ids) if ids else ("nessuna" if it else "none")
        return (f"Le aspirazioni dichiarate sono: {names}. Non conosco i progressi effettivi."
                if it else f"The declared aspirations are: {names}. Actual progress is unknown.")
    # Keep C.2's detailed local report for limits and all.
    return report["text"]


class Conversation:
    """One foreground session; at most one typed focus, never raw history.

    route is the existing trusted local_or_knowledge adapter, if supplied.
    Its second argument controls whether the unchanged single-turn provider
    transport may be offered. Profile-only conversation uses LocalSession.
    """
    def __init__(self, runtime, language="it", *, route=None, binding=None,
                 source_check=None, clock=monotonic_ns, connected=None):
        if language not in ("it", "en"):
            raise ValueError("INVALID_LANGUAGE")
        if (route is None) != (binding is None) or (route is None) != (source_check is None):
            raise ValueError("CONVERSATION_SOURCE_PAIR")
        self.runtime, self.language = runtime, language
        if connected is not None and (not isinstance(connected, ConnectedContext)
                                      or connected.runtime is not runtime):
            raise ValueError("CONVERSATION_CONNECTED_CONTEXT")
        self.connected = connected if connected is not None else ConnectedContext(runtime)
        self.route, self.binding, self.source_check = route, deepcopy(binding), source_check
        self.clock = clock
        self._last_ns = -1
        self._focus = None
        self.sequence = 0
        self.closed = False

    def reset(self):
        self._focus = None

    def close(self):
        self.reset()
        self.closed = True
        self.connected.close()

    def _now(self):
        now = self.clock()
        if type(now) is not int or now < 0 or now < self._last_ns:
            self.reset()
            raise ValueError("CONVERSATION_CLOCK_INVALID")
        self._last_ns = now
        return now

    def _valid_focus(self, current, now):
        f = self._focus
        if f is None:
            return None
        if (now >= f.expires_ns or current["context_revision"] != f.context_revision
                or self.runtime.awareness_revision != f.knowledge_revision):
            self.reset()
            return None
        if f.source == "CORPUS":
            self.source_check()
        return f

    def _direct(self, question, allow_provider):
        if self.route is not None:
            return self.route(question, allow_provider and self.runtime.resolver is None)
        report = self.runtime.profile_question(question, self.language)
        if report is not None:
            return "PROFILE", report
        local = self.runtime.baseline(question)
        return ("LOCAL", local) if local is not None else ("UNSUPPORTED", None)

    def _clarify(self):
        return ("Mi serve un riferimento più preciso: indica il profilo, il giunto o la proprietà che intendi."
                if self.language == "it" else "Please specify the profile, joint or property you mean.")

    def _source_text(self, f):
        if f.source == "PROFILE":
            return ("Mi baso sul profilo RGD fornito, verificato nei contenuti, e sui moduli selezionati. "
                    "Non è una verifica dell'identità fisica." if self.language == "it" else
                    "I use the supplied, integrity-verified RGD profile and its selected modules. This does not verify physical identity.")
        return ("Mi baso sul corpus statico dichiarato e sui record selezionati dal resolver, non su misure attuali."
                if self.language == "it" else
                "I use the declared static corpus and resolver-selected records, not current measurements.")

    def turn(self, question):
        if self.closed:
            raise ValueError("CONVERSATION_CLOSED")
        try:
            self.connected.begin_turn()
            result = self._turn(question)
            self.connected.finish_turn()
            return result
        except Exception:
            self.reset()
            self.connected.abort_turn()
            if self.runtime.closed:
                self.close()
            raise

    def _turn(self, question):
        key = question_key(question)
        current = self.runtime.recheck()
        f = self._valid_focus(current, self._now())
        self.sequence += 1
        resolution, route, result, text = "DIRECT", "UNSUPPORTED", None, None
        prior, resolved = None, None
        keep_focus = False
        it = self.language == "it"
        if key in GREETINGS or key in THANKS:
            resolution, route, keep_focus = "SOCIAL", "SOCIAL", True
            text = (("Prego." if it else "You're welcome.") if key in THANKS else
                    ("Ciao, sono Cognition. Di cosa vuoi parlare?" if it else "Hello, I am Cognition. What would you like to discuss?"))
        elif key in PROVENANCE:
            if f is not None:
                resolution, route, prior, keep_focus = "SOURCE_EXPLANATION", "PROVENANCE", f, True
                text = self._source_text(f)
            else:
                resolution, route, text = "CLARIFICATION", "CLARIFICATION", self._clarify()
        elif key in PROFILE_FOLLOWUPS or key in BODY_FOLLOWUPS or key in JOINT_FOLLOWUPS:
            if f is not None and f.source == "PROFILE" and (key in PROFILE_FOLLOWUPS or key in PROFILE_BODY_FOLLOWUPS):
                topic = PROFILE_FOLLOWUPS.get(key, "body")
                if key not in PROFILE_BODY_FOLLOWUPS or f.topic in ("body", "identity", "all"):
                    prior, resolution, route = f, "CONTEXTUAL", "PROFILE"
                    result = self.runtime.self_knowledge(topic, self.language)
                    resolved = "profile-topic:" + topic
            elif f is not None and f.source == "CORPUS" and f.body and key in BODY_FOLLOWUPS:
                prior, resolution = f, "CONTEXTUAL"
                resolved = BODY_FOLLOWUPS[key]
                route, result = self._direct(resolved, False)
            elif f is not None and f.source == "CORPUS" and f.entity and key in JOINT_FOLLOWUPS:
                prior, resolution = f, "CONTEXTUAL"
                resolved = JOINT_FOLLOWUPS[key].format(entity=f.entity)
                route, result = self._direct(resolved, False)
            if result is None:
                resolution, route, text = "CLARIFICATION", "CLARIFICATION", self._clarify()
        elif key.startswith(("e ", "and ", "quindi ", "then ")):
            # An unresolved reference must not become an independent model query.
            resolution, route, text = "CLARIFICATION", "CLARIFICATION", self._clarify()
        else:
            result = self.connected.question(key, self.language)
            if result is not None:
                route = "CONNECTED"
            else:
                route, result = self._direct(question, True)

        # A non-grounded turn cannot silently leave an old referent in scope.
        if not keep_focus:
            self.reset()
        reference = evidence_hash = topic = entity = None
        source_kind = None
        source_refs = ()
        body = False
        new_source = None
        provider_attempted = False
        semantic_review = False
        if route == "PROFILE":
            if result["provider_attempted"] is not False:
                raise ValueError("CONVERSATION_PROFILE_EGRESS")
            text = profile_text(result, self.language)
            evidence_hash = result["report_sha256"]
            reference = result["source_root"]
            source_kind = "PROFILE" if reference is not None else None
            topic = result["topic"]
            if result["reference_status"] == "SOURCE_INTEGRITY_VERIFIED":
                if (result["context_revision"] != current["context_revision"]
                        or result["source_root"] != current["source_root"]
                        or result["knowledge_revision"] != self.runtime.awareness_revision
                        or topic not in TOPICS):
                    raise ValueError("CONVERSATION_PROFILE_REVISION")
                source_refs = tuple((s["path"], s["source_sha256"]) for s in result["sections"].values()
                                    if s["state"] == "DISCLOSED")
                new_source = "PROFILE"
        elif route == "CONNECTED":
            if (result["context_revision"] != current["context_revision"]
                    or result["knowledge_revision"] != self.runtime.awareness_revision
                    or result["provider_attempted"] is not False):
                raise ValueError("CONVERSATION_CONNECTED_REVISION")
            text = result["text"]
            source_kind = "CONNECTED_CONTEXT"
            evidence_hash = result["report_sha256"]
            # No focus: no reuse of prior owner access or egress.
        elif route == "LOCAL":
            text = result["proposal"]["response_text"]
            evidence_hash = result["proposal"]["proposal_id"]
        elif route == "KNOWLEDGE":
            preview = result["preview"]
            if preview["source_binding"] != self.binding:
                raise ValueError("CONVERSATION_CORPUS_BINDING")
            self.source_check()
            provider_attempted = result["provider_attempted"]
            if provider_attempted and (resolution == "CONTEXTUAL" or self.runtime.resolver is not None):
                raise ValueError("CONVERSATION_CONTEXT_EGRESS")
            semantic_review = preview["requires_semantic_review"]
            text = preview["text"]
            if self.runtime.resolver is not None:
                text = ("[Corpus statico separato] " if it else "[Separate static corpus] ") + text
            reference = self.binding["corpus_sha256"]
            source_kind = "CORPUS"
            evidence_hash = preview["preview_sha256"]
            source_refs = tuple((row["record_id"], row["source_sha256"]) for row in preview["evidence"])
            intent = preview["envelope"]["intent"]
            # Review-only/model/owner/action/ambiguous results cannot seed
            # new referents. Use only a deterministic selected static record.
            if (preview["origin"] == "DETERMINISTIC" and preview["gate"] == "BASELINE_AGREEMENT"
                    and preview["status"] == "STATIC_DECLARATION_PREVIEW"
                    and not semantic_review and source_refs):
                if intent["entity_kind"] == "BODY" and intent["property"] in BODY_PROPERTIES:
                    new_source, body = "CORPUS", True
                elif intent["entity_kind"] == "JOINT" and len(intent["entities"]) == 1:
                    candidate = intent["entities"][0]
                    if ID.fullmatch(candidate):
                        new_source, entity = "CORPUS", candidate
        elif route == "PROVENANCE":
            reference, evidence_hash, source_refs = prior.reference, prior.evidence_sha256, prior.source_refs
            source_kind = prior.source
        elif text is None:
            text = ("Non dispongo di elementi sufficienti per rispondere a questa domanda."
                    if it else "I do not have enough grounded information to answer that question.")
        if prior is not None and resolution == "CONTEXTUAL" and prior.source != source_kind:
            raise ValueError("CONVERSATION_CROSS_SOURCE_REFERENCE")
        after = self.runtime.recheck()
        if after["context_revision"] != current["context_revision"]:
            raise ValueError("CONVERSATION_CONTEXT_CHANGED")
        now = self._now()
        if prior is not None and now >= prior.expires_ns:
            raise ValueError("CONVERSATION_FOCUS_EXPIRED")
        # No authority or source fact is promoted by the conversation envelope.
        reply = {
            "schema": "cog-conversation-preview-v1-candidate",
            "session_id": self.runtime.session_id, "sequence": self.sequence,
            "question_sha256": digest_question(question), "resolution": resolution,
            "resolved_question_sha256": digest_question(resolved) if resolved is not None else None,
            "prior_reply_sha256": prior.reply_sha256 if prior is not None else None,
            "route": route, "source_kind": source_kind, "reference": reference,
            "evidence_sha256": evidence_hash, "source_refs": [list(x) for x in source_refs],
            "context_revision": current["context_revision"],
            "knowledge_revision": self.runtime.awareness_revision,
            "text": text, "provider_attempted": provider_attempted,
            "requires_semantic_review": semantic_review,
            "profile_selection_attested": False, "physical_identity_verified": False,
            "answer_admitted": False, "automatic_readback": False,
            "work_admitted": False, "may_actuate": False, "grants_authority": False,
            "persistent_memory": False,
        }
        reply["reply_sha256"] = local_digest(reply)
        if new_source is not None:
            self._focus = Focus(new_source, topic, entity, body, reference, source_refs,
                                evidence_hash, reply["reply_sha256"], current["context_revision"],
                                self.runtime.awareness_revision, now + TTL_NS)
        return reply, result


def run_dialogue(conversation, *, diagnostics=False, stopped=lambda: False):
    """Shared CLI dialogue. No additional transcript is written."""
    it = conversation.language == "it"
    print("Cognition — contesto temporaneo. /reset per azzerarlo, /exit per uscire."
          if it else "Cognition — temporary context. /reset clears it, /exit exits.")
    try:
        while not stopped():
            try:
                question = input("\nTu > " if it else "\nYou > ").strip()
            except (EOFError, KeyboardInterrupt):
                break
            if question == "/exit":
                break
            if question == "/reset":
                conversation.reset()
                print("Contesto conversazionale azzerato." if it else "Conversational context cleared.")
                continue
            if not question:
                continue
            try:
                question_key(question)
            except ValueError:
                conversation.reset()
                print("Domanda non valida. Riformulala in una frase breve."
                      if it else "Invalid question. Please use a short sentence.")
                continue
            reply, result = conversation.turn(question)
            print("\nCognition > " + reply["text"], flush=True)
            if diagnostics:
                print(json.dumps({"conversation": reply, "evidence": result}, ensure_ascii=False), flush=True)
    finally:
        conversation.close()
