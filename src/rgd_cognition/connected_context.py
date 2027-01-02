"""C.4 first owner-local metadata consumer; no discovery, grant or transport.

Host provisioning is trusted Python, not an authentication mechanism. Reuse
the RI owner reader and existing COG reference consumer; never access stores,
open sensors, request grants, or infer current measurements in Cognition.
"""
from __future__ import annotations

import re

from .contracts import decode, local_digest
from .ri_observation_ref import RIReferenceConsumer
from .owner_context import ActiveProfileReview, ModuleStatusReview


QUESTIONS = {
    "quali moduli sono collegati": "connections",
    "quali fonti sono collegate": "connections",
    "which modules are connected": "connections",
    "which sources are connected": "connections",
    "hai un riferimento di osservazione": "observation_reference",
    "do you have an observation reference": "observation_reference",
    "quali osservazioni puoi consultare": "observation_reference",
    "which observations can you consult": "observation_reference",
    "il tuo profilo è attivo": "active_profile",
    "is your profile active": "active_profile",
    "quali moduli sono installati": "manager",
    "which modules are installed": "manager",
    "quali moduli sono in esecuzione": "manager",
    "which modules are running": "manager",
    "quali moduli sono disponibili": "manager",
    "which modules are available": "manager",
    "quali operazioni sono autorizzate": "manager",
    "which operations are authorized": "manager",
    "hai un tempo qualificato": "time",
    "do you have qualified time": "time",
    "conosci la tua postura attuale": "proprioception",
    "do you know your current posture": "proprioception",
    "hai memoria delle tue esperienze": "history",
    "do you remember your experiences": "history",
    "cosa hai imparato dalle esperienze": "evolution",
    "what have you learned from your experiences": "evolution",
}
OBS = re.compile(r"obs_[0-9a-f]{32}\Z")
# Map the exact owner availability labels only; never echo arbitrary owner
# error strings, observation IDs, payloads, leases, or filesystem locations.
DENIED = {"NOT_AUTHORIZED", "EXPIRED", "RESTRICTED", "REDACTED", "ERASURE_REPORTED"}
UNAVAILABLE = {"UNKNOWN", "UNAVAILABLE", "MISSING", "CORRUPT_OR_UNSUPPORTED"}


class RIMetadataView:
    """One explicitly provisioned owner reader and one selected reference.

    The reader method, grant, observation ID, and existing RI COG consumer
    come from a trusted host outside conversational input. No dynamic loading.
    The existing owner checks current purpose/consent/retention/read budget
    on every explicit read. A duplicate cannot re-publish cached evidence.
    """
    def __init__(self, *, reader, grant, observation_id, consumer, reader_channel):
        if (not callable(reader) or type(grant) is not object
                or type(reader_channel) is not object
                or type(observation_id) is not str or OBS.fullmatch(observation_id) is None
                or not isinstance(consumer, RIReferenceConsumer)
                or consumer.policy.payload_access or consumer.policy.same_boot_clock_trusted
                or not consumer.policy.metadata_access or not consumer.policy.consent
                or reader_channel is not consumer.owners.reader):
            raise ValueError("RI_METADATA_HOST_CONFIGURATION")
        self._reader, self._grant, self._obs = reader, grant, observation_id
        self._consumer, self._channel = consumer, reader_channel

    def read(self):
        # One owner call. Never request payloads or retry with another grant.
        try:
            result = self._reader(self._grant, self._obs, purpose="cognition", include_payload=False)
            if (result.payload_bytes is not None
                    or any(getattr(result, name) is not False for name in
                           ("erasure_verified", "source_verified", "robot_binding_verified",
                            "history_committed", "actuation_enabled"))):
                return {"state": "REJECTED_OWNER_RESULT"}
            if result.status != "REFERENCE_ONLY":
                if result.reference_json is not None:
                    return {"state": "REJECTED_OWNER_RESULT"}
                if result.availability in DENIED | UNAVAILABLE:
                    return {"state": result.availability}
                return {"state": "REJECTED_OWNER_RESULT"}
            if (result.availability != "UNKNOWN" or result.integrity_scope != "NOT_CHECKED"
                    or type(result.reference_json) is not bytes):
                return {"state": "REJECTED_OWNER_RESULT"}
            ref = decode(result.reference_json)
            if (ref.get("observation_id") != self._obs
                    or ref.get("integrity_status") != "not_verified"):
                return {"state": "REJECTED_OWNER_RESULT"}
            accepted = self._consumer.accept(self._channel, ref, evidence_state="UNKNOWN")
            if accepted["status"] == "DUPLICATE":
                return {"state": "DUPLICATE_INERT"}
            if accepted["status"] != "ACCEPTED_REFERENCE":
                return {"state": "NOT_AUTHORIZED"}
            notice = accepted["notice"]
            # Only the existing consumer's checked notice can seed the
            # ephemeral reply; no raw reference, ID or payload digest exposed.
            if (notice["freshness"] != "UNKNOWN" or notice["time_alignment"] != "NOT_ESTABLISHED"
                    or notice["payload_checked_at_cog"] is not False):
                return {"state": "REJECTED_OWNER_RESULT"}
            return {"state": "REFERENCE_ONLY", "modality": notice["reference"]["modality"],
                    "notice_sha256": local_digest(notice), "freshness": "UNKNOWN",
                    "source_authentication": "NOT_VERIFIED", "payload_available": "UNKNOWN"}
        except (ValueError, RuntimeError, TypeError, KeyError, AttributeError, OSError):
            return {"state": "READ_UNAVAILABLE"}


class ConnectedContext:
    """Local query companion, not an availability or identity authority."""
    def __init__(self, runtime, *, ri=None, active_profile=None, manager=None):
        if ri is not None and not isinstance(ri, RIMetadataView):
            raise ValueError("INVALID_RI_METADATA_VIEW")
        if (active_profile is not None and (not isinstance(active_profile, ActiveProfileReview)
                                           or active_profile.runtime is not runtime)
                or manager is not None and not isinstance(manager, ModuleStatusReview)
                or (active_profile is not None or manager is not None) and runtime.synthetic is not True):
            raise ValueError("OWNER_CONTEXT_REVIEW_CONFIGURATION")
        self.runtime, self._ri = runtime, ri
        self._active, self._manager = active_profile, manager

    def begin_turn(self):
        if self._active is not None:
            self._active.begin()

    def finish_turn(self):
        if self._active is not None:
            self._active.finish()

    def abort_turn(self):
        if self._active is not None:
            self._active.close()
            if self._manager is not None:
                self._manager.close()

    def close(self):
        self.abort_turn()
        if self._manager is not None:
            self._manager.close()

    def question(self, key, language):
        topic = QUESTIONS.get(key)
        if topic is None:
            return None
        before = self.runtime.recheck()
        it = language == "it"
        if not it and language != "en":
            raise ValueError("INVALID_LANGUAGE")
        sections = {}
        if topic == "connections":
            sections = {
                "core": {"state": "OWNER_LOCAL_READER_CONFIGURED" if self._active is not None
                         else "SUPPLIED_PROFILE_ONLY" if before["reference_status"] == "SOURCE_INTEGRITY_VERIFIED"
                         else "NOT_CONNECTED"},
                "manager": {"state": ("OWNER_LOCAL_READER_WITHDRAWN" if self._manager.withdrawn
                                      else "OWNER_LOCAL_READER_CONFIGURED") if self._manager is not None
                            else "NOT_CONNECTED"},
                "chronograf": {"state": "NOT_CONNECTED"},
                "reality_ingress": {"state": "OWNER_LOCAL_READER_CONFIGURED" if self._ri is not None
                                    else "NOT_CONNECTED"},
                "proprioception": {"state": "NOT_CONNECTED"},
                "memory": {"state": "NOT_CONNECTED"},
                "evolution": {"state": "NOT_CONNECTED"},
            }
            text = ("Posso consultare il profilo RGD fornito." if before["reference_status"] == "SOURCE_INTEGRITY_VERIFIED"
                    else "Non ho un profilo RGD fornito e verificato.") if it else (
                    "I can consult the supplied RGD profile." if before["reference_status"] == "SOURCE_INTEGRITY_VERIFIED"
                    else "No supplied, integrity-verified profile is available.")
            if self._active is not None:
                text += (" Reader Core configurato per la revisione locale di prova."
                         if it else " Core reader configured for isolated review.")
            if self._manager is not None:
                text += ((" Lettura Manager ritirata; serve un nuovo collegamento esplicito." if self._manager.withdrawn
                          else " Lettura passiva Manager configurata per un modulo selezionato.") if it else
                         (" Manager read withdrawn; explicit new binding required." if self._manager.withdrawn
                          else " Passive Manager read configured for one selected module."))
            if self._ri is not None:
                text += (" È configurata una lettura locale RI su richiesta; la disponibilità non è attestata."
                         if it else " An explicit local RI read is configured; availability is not attested.")
            text += (" Manager, Chronograf, Proprioception, Memory ed Evolution non sono collegati operativamente."
                     if it else " Manager, Chronograf, Proprioception, Memory and Evolution are not connected operationally.")
            if self._ri is None:
                text += " Reality Ingress non è collegato." if it else " Reality Ingress is not connected."
        elif topic == "observation_reference":
            info = self._ri.read() if self._ri is not None else {"state": "NOT_CONNECTED"}
            sections["reality_ingress"] = info
            if info["state"] == "REFERENCE_ONLY":
                text = ("Il reader locale di Reality Ingress ha restituito un riferimento di osservazione. "
                        "Non ho consultato il payload e non conosco lo stato fisico corrente."
                        if it else "The local Reality Ingress reader returned an observation reference. "
                        "I did not read its payload and do not know the current physical state.")
            elif info["state"] == "DUPLICATE_INERT":
                text = ("Il riferimento è già stato presentato in questa sessione. Non lo ripubblico come nuova osservazione."
                        if it else "This reference was already presented in this session. I will not republish it as a new observation.")
            else:
                text = ("Non dispongo di un riferimento di osservazione consultabile in questa richiesta."
                        if it else "No observation reference is available for this request.")
        elif topic == "active_profile" and self._active is not None:
            sections["core"] = self._active.report()
            generation = sections["core"]["selection_generation"]
            text = (f"Il reader candidato Core conferma la revisione selezionata nella sessione locale di prova, "
                    f"generazione {generation}. Non attesta l'identità fisica o una selezione live."
                    if it else f"The Core candidate reader matches the selected revision in this local review session, "
                    f"generation {generation}. It does not attest physical identity or live selection.")
        elif topic == "manager" and self._manager is not None:
            info = self._manager.read()
            sections["manager"] = info
            if info["state"] == "OWNER_LOCAL_STATUS":
                key_text = info["module_id"] + "@" + info["module_version"]
                text = (f"Per il modulo selezionato {key_text}, Manager riporta "
                        f"installazione={info['installation']}, integrità={info['integrity']}, "
                        f"attivazione={info['activation']}, esecuzione={info['execution']}. "
                        "Ricevuta, disponibilità e autorizzazione operative non attestate."
                        if it else f"For selected module {key_text}, Manager reports "
                        f"installation={info['installation']}, integrity={info['integrity']}, "
                        f"activation={info['activation']}, execution={info['execution']}. "
                        "Operational receipt, availability and authorization are not attested.")
            else:
                text = ("Lettura Manager ritirata. Serve un nuovo collegamento esplicito del proprietario."
                        if it else "Manager read withdrawn. A new explicit owner binding is required.")
        else:
            owner, italian, english = {
                "active_profile": ("core", "Il profilo fornito non attesta la revisione attiva del robot.",
                                   "The supplied profile does not attest the robot's active revision."),
                "manager": ("manager", "Non posso attestare i moduli installati: manca una lettura corrente da Manager.",
                            "I cannot attest installed modules without a current Manager read."),
                "time": ("chronograf", "Non dispongo di un riferimento temporale qualificato da Chronograf.",
                         "I have no Chronograf-qualified temporal reference."),
                "proprioception": ("proprioception", "Non dispongo di uno stato corporeo corrente qualificato da Proprioception.",
                                   "I have no current body state qualified by Proprioception."),
                "history": ("memory", "Non dispongo di accesso qualificato alla memoria delle esperienze.",
                            "I have no qualified access to episodic memory."),
                "evolution": ("evolution", "Non dispongo di una revisione di apprendimento attestata da Evolution.",
                              "I have no learning revision attested by Evolution."),
            }[topic]
            sections[owner] = {"state": "NOT_CONNECTED"}
            text = italian if it else english
        after = self.runtime.recheck()
        if (after["context_revision"] != before["context_revision"]
                or self.runtime.closed):
            raise ValueError("CONNECTED_CONTEXT_CHANGED")
        report = {"kind": "LOCAL_CONNECTED_CONTEXT_PREVIEW", "topic": topic,
                  "context_revision": before["context_revision"],
                  "knowledge_revision": self.runtime.awareness_revision,
                  "sections": sections, "text": text,
                  "provider_attempted": False, "profile_selection_attested": False,
                  "physical_identity_verified": False, "qualified_time": False,
                  "current_observation": False, "answer_admitted": False,
                  "automatic_readback": False, "work_admitted": False,
                  "may_actuate": False, "grants_authority": False}
        report["report_sha256"] = local_digest(report)
        return report
