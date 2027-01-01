"""On-demand local session composition, not a second runtime or admission owner."""
from __future__ import annotations

from uuid import uuid4

from .host import CognitiveHost
from .rgd_context import RGDContextResolver
from .rgd_host import RGDGroundedHost
from .profile_awareness import Disclosure, report_for, topic_for


def add_context_arguments(parser):
    parser.add_argument("--alias", default="local-session",
                        help="local operator label, never a physical identity")
    parser.add_argument("--context-profile-root",
                        help="explicit local profile source, not a verified active selection")
    parser.add_argument("--context-source-root",
                        help="expected sha256: root supplied independently by the operator")
    parser.add_argument("--disclose-persona", action="store_true", help="local public persona fields, selected only")
    parser.add_argument("--disclose-aspirations", action="store_true", help="local aspiration IDs, selected only")
    parser.add_argument("--disclose-preferences", action="store_true", help="two bounded default Orchestra weights, selected only")


class LocalSession:
    """Reuse the existing baseline and host. No provider, persistence or Work admission."""
    def __init__(self, alias="local-session", profile_root=None, expected_root=None, *, synthetic=False,
                 disclose_persona=False, disclose_aspirations=False, disclose_preferences=False):
        disclosure = Disclosure(disclose_persona, disclose_aspirations, disclose_preferences)
        if profile_root is None and any((disclosure.persona, disclosure.aspirations, disclosure.preferences)):
            raise ValueError("DISCLOSURE_REQUIRES_PROFILE")
        if type(synthetic) is not bool:
            raise ValueError("INVALID_INPUT_ORIGIN")
        self.synthetic = synthetic
        if (profile_root is None) != (expected_root is None):
            raise ValueError("CONTEXT_SOURCE_PAIR_REQUIRED")
        self.resolver = None
        if profile_root is None:
            self.host = CognitiveHost(local_alias=alias, budget_ms=1000)
        else:
            self.resolver = RGDContextResolver(
                profile_root, local_alias=alias, expected_source_root=expected_root, disclosure=disclosure)
            view = self.resolver.refresh()
            if view["reference_status"] != "SOURCE_INTEGRITY_VERIFIED":
                raise ValueError("CONTEXT_SOURCE_NOT_VERIFIED")
            self.host = RGDGroundedHost(self.resolver, budget_ms=1000)
        self.alias = alias
        self.revision = self.host.context["context_revision"]
        awareness = self.resolver.read_awareness() if self.resolver is not None else None
        if self.resolver is not None and awareness is None:
            self.host.close()
            raise ValueError("PROFILE_AWARENESS_UNAVAILABLE")
        self.awareness_revision = awareness["knowledge_revision"] if awareness is not None else None
        self.session_id = uuid4().hex
        self.closed = False

    @classmethod
    def from_args(cls, args):
        return cls(args.alias, args.context_profile_root, args.context_source_root,
                   disclose_persona=args.disclose_persona, disclose_aspirations=args.disclose_aspirations,
                   disclose_preferences=args.disclose_preferences)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

    def close(self):
        if not self.closed:
            self.host.close()
            self.closed = True

    def recheck(self):
        if self.closed:
            raise ValueError("LOCAL_SESSION_CLOSED")
        # A supplied source is not an active robot-profile attestation. Capture
        # and verify it again at existing turn boundaries; do not hot-switch.
        if self.resolver is not None:
            current = self.resolver.refresh()
            if current["reference_status"] != "SOURCE_INTEGRITY_VERIFIED":
                self.close()
                raise ValueError("CONTEXT_SOURCE_CHANGED")
        current = self.host.context
        if current["context_revision"] != self.revision:
            self.close()
            raise ValueError("CONTEXT_REVISION_CHANGED")
        if self.resolver is not None:
            awareness = self.resolver.read_awareness()
            if awareness is None or awareness["knowledge_revision"] != self.awareness_revision:
                self.close()
                raise ValueError("PROFILE_AWARENESS_CHANGED")
        return current

    def self_knowledge(self, topic="all", language="it"):
        current = self.recheck()
        awareness = self.resolver.read_awareness() if self.resolver is not None else None
        if self.resolver is not None and awareness is None:
            self.close()
            raise ValueError("PROFILE_AWARENESS_UNAVAILABLE")
        result = report_for(current, awareness, topic, language)
        self.recheck()
        return result

    def profile_question(self, question, language="it"):
        topic = topic_for(question)
        # Preserve the accepted C.1 unbound identity and legacy-body route.
        if topic is None or (self.resolver is None and topic in ("identity", "body")):
            return None
        return self.self_knowledge(topic, language)

    def status(self):
        current = self.recheck()
        health = self.host.health()
        return {
            "mode": "LOCAL_READ_ONLY_CANDIDATE",
            "local_alias": self.alias,
            "identity_status": current["identity_status"],
            "reference_status": current["reference_status"],
            "source_root": current.get("source_root"),
            "context_revision": current["context_revision"],
            "profile_selection_attested": False,
            "physical_identity_verified": False,
            "memory_status": health["memory_status"],
            "provider_enabled_by_status": False,
            "answer_admitted": False,
            "may_actuate": False,
        }

    def baseline(self, question):
        self.recheck()
        # Real operator text is a local input, not a calibrated observation.
        event = {
            "schema_version": "cog_input_v0.1-candidate",
            "event_id": uuid4().hex,
            "source_id": "synthetic-cli-fixture" if self.synthetic else "local-operator-cli",
            "source_session_id": self.session_id, "local_alias": self.alias,
            "kind": "USER_TEXT", "origin": "SYNTHETIC" if self.synthetic else "PHYSICAL",
            "epistemic_status": "DERIVED",
            "evidence_level": "DECLARED_ONLY", "text": question,
            "source_refs": [], "source_clock_domain": None, "source_time": None,
            "ttl_ms": 60000, "privacy_scope": "EPHEMERAL_LOCAL",
            "calibration_status": "NOT_APPLICABLE", "chronon_status": "NOT_CONNECTED",
            "chronograf_anchor_ref": None, "may_actuate": False,
        }
        if self.host.submit(event).status != "QUEUED":
            raise ValueError("BASELINE_INPUT_REJECTED")
        result = self.host.next_result()
        self.recheck()
        if result is None:
            raise ValueError("BASELINE_RESULT_WITHHELD")
        code = result["proposal"]["response_code"]
        if code == "BASELINE_ABSTAINS":
            return None
        # Known local status, explicit unknowns and errors never go to an LLM.
        return result
