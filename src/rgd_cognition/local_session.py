"""On-demand local session composition, not a second runtime or admission owner."""
from __future__ import annotations

from uuid import uuid4

from .host import CognitiveHost
from .rgd_context import RGDContextResolver
from .rgd_host import RGDGroundedHost


def add_context_arguments(parser):
    parser.add_argument("--alias", default="local-session",
                        help="local operator label, never a physical identity")
    parser.add_argument("--context-profile-root",
                        help="explicit local profile source, not a verified active selection")
    parser.add_argument("--context-source-root",
                        help="expected sha256: root supplied independently by the operator")


class LocalSession:
    """Reuse the existing baseline and host. No provider, persistence or Work admission."""
    def __init__(self, alias="local-session", profile_root=None, expected_root=None, *, synthetic=False):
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
                profile_root, local_alias=alias, expected_source_root=expected_root)
            view = self.resolver.refresh()
            if view["reference_status"] != "SOURCE_INTEGRITY_VERIFIED":
                raise ValueError("CONTEXT_SOURCE_NOT_VERIFIED")
            self.host = RGDGroundedHost(self.resolver, budget_ms=1000)
        self.alias = alias
        self.revision = self.host.context["context_revision"]
        self.session_id = uuid4().hex
        self.closed = False

    @classmethod
    def from_args(cls, args):
        return cls(args.alias, args.context_profile_root, args.context_source_root)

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
        return current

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
