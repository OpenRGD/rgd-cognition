"""C.4.2 isolated owner-reader review, not a live deployment adapter.

Host provisions actual reviewed Core and Manager interfaces. No loader,
transport, credentials, grant, installer, schema or runtime dependency.
"""
from __future__ import annotations

import re

from .contracts import local_digest


class ActiveProfileReview:
    """Fence one existing synthetic LocalSession with Core #96 ActiveReader.

    The host must use the same immutable source and independently reviewed
    root for both readers. No source path, record or Life identity is issued
    here. A changed owner selection ends this conversation, even if the
    selected source bytes are identical. Owner publication remains separate.
    """
    def __init__(self, runtime, reader):
        if (runtime.synthetic is not True or runtime.resolver is None
                or not all(callable(getattr(reader, name, None))
                           for name in ("begin", "recheck", "invalidate"))):
            raise ValueError("ACTIVE_PROFILE_REVIEW_CONFIGURATION")
        self.runtime, self._reader = runtime, reader
        self._selection = self._pending = None
        self.closed = False

    def _match(self, turn):
        current = self.runtime.recheck()
        profile = current["profile"]
        awareness = self.runtime.resolver.read_awareness()
        if (current["reference_status"] != "SOURCE_INTEGRITY_VERIFIED"
                or awareness is None or turn.selection.expected_root != current["source_root"]
                or turn.kernel_reference_id != profile["kernel_reference_id"]
                or turn.selected_refs != tuple(row["path"] for row in profile["modules"])
                or turn.selected_sha256 != tuple((row["path"], row["sha256"]) for row in profile["modules"])
                or awareness["knowledge_revision"] != self.runtime.awareness_revision):
            raise ValueError("ACTIVE_PROFILE_SOURCE_MISMATCH")
        # COG cannot widen the separate owner disclosure. Its existing
        # projection may be more restrictive than the Core review.
        for name, state, values in (
                ("persona", turn.persona_state, dict(turn.public_persona)),
                ("aspirations", turn.aspirations_state, list(turn.aspiration_ids))):
            section = awareness["sections"][name]
            if section["state"] in ("ABSENT", "UNSELECTED") and section["state"] != state:
                raise ValueError("ACTIVE_PROFILE_SELECTION_MISMATCH")
            if section["state"] == "DISCLOSED":
                fields = section["fields"]
                disclosed = fields if name == "persona" else fields["declared_aspiration_ids"]
                if state != "DISCLOSED" or disclosed != values:
                    raise ValueError("ACTIVE_PROFILE_DISCLOSURE_MISMATCH")

    def begin(self):
        if self.closed or self._pending is not None:
            self.close()
            raise ValueError("ACTIVE_PROFILE_REVIEW_CLOSED")
        try:
            turn = self._reader.begin()
            self._match(turn)
            if self._selection is not None and turn.selection != self._selection:
                raise ValueError("ACTIVE_PROFILE_SELECTION_CHANGED")
            self._pending = turn
        except Exception:
            self.close()
            raise ValueError("ACTIVE_PROFILE_REVIEW_WITHHELD") from None

    def report(self):
        if self._pending is None or self.closed:
            raise ValueError("ACTIVE_PROFILE_REVIEW_REQUIRED")
        turn = self._pending
        return {"state": "OWNER_LOCAL_SELECTION_MATCHED",
                "source_root": turn.selection.expected_root,
                "selection_generation": turn.selection.generation,
                "selected_module_count": len(turn.selected_refs),
                "instance_scope": "SESSION_SCOPED_OWNER_REVIEW",
                "active_deployment_attested": False}

    def finish(self):
        try:
            turn = self._pending
            if turn is None or self.closed:
                raise ValueError("ACTIVE_PROFILE_REVIEW_REQUIRED")
            self._match(turn)
            # Consume the exact owner turn last, immediately before returning
            # the conversational reply. This does not make publication atomic.
            self._reader.recheck(turn)
            self._selection, self._pending = turn.selection, None
        except Exception:
            self.close()
            raise ValueError("ACTIVE_PROFILE_REVIEW_WITHHELD") from None

    def close(self):
        if not self.closed:
            self.closed = True
            self._pending = self._selection = None
            try:
                self._reader.invalidate()
            except Exception:
                pass
            self.runtime.close()


MODULE_ID = re.compile(r"[a-z][a-z0-9]*(?:\.[a-z][a-z0-9-]*)+\Z")
VERSION = re.compile(r"[0-9]+\.[0-9]+\.[0-9]+\Z")
INSTANCE = re.compile(r"[a-f0-9]{32}\Z")
AXES = {
    "compatibility": {"unknown"},
    "installation": {"absent", "source_only", "present", "unknown"},
    "integrity": {"unknown", "verified_local", "mismatch"},
    "activation": {"disabled", "enabled", "unknown"},
    "execution": {"unknown", "running", "stopping", "stopped", "failed"},
    "health": {"unknown"},
}


class ModuleStatusReview:
    """Read one owner-selected legacy key via an existing validated client.

    The trusted host supplies read_status(id, version) returning the actual
    Manager ABI envelope after canonical request/response validation and
    transport checks. It independently selects the current service instance.
    No generic RPC method or endpoint comes from a question. Any loss or
    mismatch withdraws this binding; a new explicit owner binding is needed.
    """
    def __init__(self, *, read_status, module_id, module_version, service_instance_id):
        if (not callable(read_status) or type(module_id) is not str
                or len(module_id) > 160 or MODULE_ID.fullmatch(module_id) is None
                or type(module_version) is not str or len(module_version) > 32
                or VERSION.fullmatch(module_version) is None
                or type(service_instance_id) is not str or INSTANCE.fullmatch(service_instance_id) is None):
            raise ValueError("MANAGER_STATUS_REVIEW_CONFIGURATION")
        self._read, self._key = read_status, (module_id, module_version)
        self._instance = service_instance_id
        self.withdrawn = False

    def close(self):
        self.withdrawn = True

    def read(self):
        if self.withdrawn:
            return {"state": "OWNER_LOCAL_READER_WITHDRAWN"}
        try:
            reply = self._read(*self._key)
            if (reply["service_instance_id"] != self._instance
                    or reply["method"] != "lifecycle.status"
                    or reply["abi_version"] != "0.1.0"
                    or reply["schema_version"] != "openrgd.manager-service-response.v0.1-candidate"
                    or reply["grants_authority"] is not False):
                raise ValueError("MANAGER_REPLY_SCOPE")
            if reply["status"] != "OK" or reply["error"] is not None:
                raise ValueError("MANAGER_REPLY_UNAVAILABLE")
            value = reply["result"]
            if ((value["module_id"], value["module_version"]) != self._key
                    or value["schema_version"] != "openrgd.local-lifecycle-status.v0.1-candidate"
                    or value["operational_status"] != "NOT_ESTABLISHED"
                    or value["execution_scope"] != "TRUSTED_PASSIVE_ADAPTER_DIRECT_CHILD"
                    or type(value["recovery_required"]) is not bool
                    or any(value[name] is not False for name in (
                        "provider_binary_execution_verified", "physical_operation_verified",
                        "auto_start", "actuation_enabled", "grants_authority"))
                    or any(value[name] not in allowed for name, allowed in AXES.items())):
                raise ValueError("MANAGER_RESULT_SCOPE")
            # Passive local axes are owner-reported observations, not a signed
            # install receipt, current endpoint health, or actor operation grant.
            return {"state": "OWNER_LOCAL_STATUS", "module_id": self._key[0],
                    "module_version": self._key[1],
                    **{name: value[name] for name in AXES},
                    "recovery_required": value["recovery_required"],
                    "installation_receipt": "NOT_ATTESTED", "active": "NOT_ATTESTED",
                    "availability": "UNKNOWN", "authorization": "NOT_ATTESTED",
                    "owner_reply_sha256": local_digest(reply)}
        except Exception:
            self.close()
            return {"state": "OWNER_LOCAL_READER_WITHDRAWN"}
