"""M3.1A: pure fixture-only inference request/result conformance.

Not a model, provider invocation, queue, evidence store, grant, dispatch,
release API or canonical ABI. Trusted owner supplies current Work snapshots,
authorized synthetic evidence and time/budget facts. The owner remains
responsible for current-state checks, one-flight execution and final disclosure.
No network, filesystem, worker launch, arbitrary prompt, model-selected tools
or new Work operations.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
from uuid import uuid4

from .attention_c1 import SourceBinding, _validate, _digest as c1_digest
from .contracts import encode, decode
from .core_b_adapter import CoreBSchema, check_detail, digest, wire, validate_result_bundle
from .core_b_c1 import cue_goal

PROFILE = "cog.inference.fixture-review.v0.1-candidate"
TASK = "cog.task.v1:imu-uncertainty"
MAX_BYTES = 4096
MAX_NS = (1 << 63) - 1
LIMITATIONS = ("SYNTHETIC_FIXTURE_ONLY", "DECLARED_ONLY", "CALIBRATION_UNVERIFIED",
               "NO_BODY_OR_WORLD_POSE", "SOURCE_MEASUREMENT_TIME_UNKNOWN",
               "IDENTITY_UNBOUND", "MEMORY_NOT_CONNECTED")
MISSING = frozenset({"CALIBRATION", "FRAME_TRANSFORM", "QUALIFIED_TIME",
                     "CROSS_SENSOR_CORRELATION"})
FINDINGS = frozenset({"CALIBRATION_UNRESOLVED", "POSSIBLE_SENSOR_AXIS_ROTATION"})
CODES = frozenset({"ANALYSIS_COMPLETE", "INSUFFICIENT_EVIDENCE", "ABSTAIN"})


class InferenceError(ValueError):
    """Fixed diagnostic only; never raw provider output or private evidence."""


def _require(ok, reason):
    if not ok:
        raise InferenceError(reason)


def _ns(value):
    return type(value) is int and 0 <= value <= MAX_NS


def _hash(raw):
    return hashlib.sha256(raw).hexdigest()


def _frame(value):
    raw = encode(value)
    _require(0 < len(raw) <= MAX_BYTES, "INFERENCE_FRAME_LIMIT")
    return raw


@dataclass(frozen=True)
class FixtureInferencePolicy:
    """Proposed resource ceilings, not measured provider capability.

    Token limits are requested limits only. No tokenizer, provider accounting
    or runtime enforcement of token budgets is implemented in this wave.
    """
    enabled: bool = False
    wall_ms: int = 750
    max_input_tokens: int = 2048
    max_output_tokens: int = 128

    def __post_init__(self):
        _require(type(self.enabled) is bool, "INVALID_INFERENCE_POLICY")
        for value, maximum in ((self.wall_ms, 1000),
                               (self.max_input_tokens, 2048),
                               (self.max_output_tokens, 256)):
            _require(type(value) is int and 1 <= value <= maximum,
                     "INVALID_INFERENCE_POLICY")


@dataclass(frozen=True)
class PreparedFixture:
    """Host-local immutable bytes and cap; not a credential or public handle."""
    request_bytes: bytes
    ticket_bytes: bytes
    admission_ref: str
    prepared_ns: int
    expires_ns: int


def prepare_fixture(schema, *, proposal, ticket, binding, samples, policy,
                    now_ns, remaining_wall_ms, remaining_steps,
                    authorization_end_ns):
    """Prepare minimal synthetic evidence for an already RUNNING owner ticket.

    Reconstruct the existing cue/goal projection, not a second admission.
    The supplied current ticket and exact per-job remaining allowances must
    come from the trusted owner. This pure function cannot prove that they
    are current, authenticate evidence or prevent multiple dispatches.
    """
    try:
        _require(type(schema) is CoreBSchema and type(policy) is FixtureInferencePolicy
                 and policy.enabled, "INFERENCE_DISABLED")
        _require(type(binding) is SourceBinding and binding.mode == "SYNTHETIC_REPLAY",
                 "FIXTURE_ONLY")
        # Detach all borrowed mutable data using the existing bounded codec.
        proposal = decode(encode(proposal))
        ticket = decode(wire(ticket))
        _require(set(proposal) == {"goal", "detail", "admission"}, "PROPOSAL_SHAPE")
        goal = schema.check("CognitiveGoalCandidate", proposal["goal"])
        detail = check_detail("TaskDetail", proposal["detail"])
        admission = schema.check("GoalAdmissionDecision", proposal["admission"])
        cue = detail["source_cue"]
        _require(goal["task_ref"] == TASK and goal["provenance"]["class"] == "SYNTHETIC"
                 and cue["origin"] == "SYNTHETIC", "FIXTURE_ONLY")
        expected = cue_goal(schema, cue, context=goal["context"],
                            created_ns=detail["created_monotonic_ns"],
                            clock_domain=goal["lifetime"]["clock_domain"],
                            producer_ref=goal["provenance"]["producer_ref"],
                            budget=goal["budget"])
        _require(expected["goal"] == goal and expected["detail"] == detail,
                 "TASK_BINDING_MISMATCH")
        _require(admission["outcome"] == "ADMIT" and
                 all(admission[k] == goal[k] for k in
                     ("goal_id", "goal_revision", "context", "lifetime")) and
                 admission["allocated_budget"] == goal["budget"] and
                 admission["eligible_effects"] == ["INTERNAL_READ_ONLY"],
                 "ADMISSION_BINDING_MISMATCH")
        _require(set(ticket) == {"goal_id", "goal_revision", "context", "task_generation"} and
                 all(ticket[k] == goal[k] for k in ("goal_id", "goal_revision", "context")) and
                 type(ticket["task_generation"]) is int and ticket["task_generation"] > 0,
                 "TICKET_BINDING_MISMATCH")
        _require(_ns(now_ns) and _ns(authorization_end_ns), "INVALID_HOST_TIME")
        life = goal["lifetime"]
        original_end = (life["created_ms"] + life["ttl_ms"]) * 1_000_000
        _require(_ns(original_end) and life["created_ms"] * 1_000_000 <= now_ns < original_end
                 and original_end <= authorization_end_ns, "ORIGINAL_LIFETIME_UNAVAILABLE")
        _require(type(remaining_steps) is int and 1 <= remaining_steps <= goal["budget"]["steps"]
                 and type(remaining_wall_ms) is int and
                 1 <= remaining_wall_ms <= goal["budget"]["wall_time_ms"],
                 "WORK_BUDGET_UNAVAILABLE")
        end = min(original_end, authorization_end_ns,
                  (now_ns // 1_000_000 + remaining_wall_ms) * 1_000_000,
                  now_ns + policy.wall_ms * 1_000_000)
        # Conservative whole-ms allowance for the candidate call; the exact
        # half-open deadline remains a host-only fact, never provider chosen.
        wall_ms = (end - now_ns) // 1_000_000
        _require(wall_ms > 0, "NO_INFERENCE_TIME_BUDGET")
        end = now_ns + wall_ms * 1_000_000

        refs = goal["provenance"]["evidence_refs"]
        _require(type(samples) is list and 1 <= len(samples) <= 8 and
                 len(samples) == len(refs) and len(set(refs)) == len(refs),
                 "EVIDENCE_SET_MISMATCH")
        projected = []
        for sample, ref in zip(samples, refs):
            row = _validate("ConsoleImuRecord", decode(encode(sample)))
            _require(tuple(row[k] for k in ("robot_id", "source_id", "sensor_id",
                "sensor_frame_id", "session_id")) ==
                (binding.console_robot_alias, binding.source_id, binding.sensor_id,
                 binding.sensor_frame_id, binding.source_session_id), "SOURCE_SCOPE_MISMATCH")
            # This is the existing C1 fingerprint, not new RI hashing or
            # identity verification. Bind the full original record before
            # exposing only the task-specific minimum numerical projection.
            _require(c1_digest({"scope": vars(binding), "payload_digest": c1_digest(row)}) == ref,
                     "EVIDENCE_CONTENT_MISMATCH")
            projected.append({"evidence_ref": ref,
                              "acceleration_m_s2": row["acceleration_m_s2"],
                              "angular_velocity_rad_s": row["angular_velocity_rad_s"]})
        request = {
            "profile": PROFILE, "fixture_only": True,
            "request_id": uuid4().hex, "ticket_digest": digest(ticket), "task_ref": TASK,
            "cue_reason": cue["reason_code"], "evidence": projected,
            "limitations": list(LIMITATIONS),
            "limits": {"wall_ms": wall_ms, "max_input_tokens": policy.max_input_tokens,
                       "max_output_tokens": policy.max_output_tokens},
        }
        return PreparedFixture(_frame(request), wire(ticket), admission["decision_id"],
                               now_ns, end)
    except InferenceError:
        raise
    except Exception:
        raise InferenceError("INFERENCE_REQUEST_INVALID") from None


def validate_fixture_reply(prepared, raw, *, now_ns):
    """Treat all reply bytes as untrusted. Produce arguments for existing Work.

    No truth, model execution, current authorization or token usage is
    certified by structural/content validation.
    """
    try:
        _require(type(prepared) is PreparedFixture and _ns(now_ns) and
                 prepared.prepared_ns <= now_ns < prepared.expires_ns,
                 "INFERENCE_DEADLINE_EXPIRED")
        _require(type(raw) is bytes and 0 < len(raw) <= MAX_BYTES, "INFERENCE_FRAME_LIMIT")
        request = decode(prepared.request_bytes)
        reply = decode(raw)
        _require(_frame(reply) == raw, "NONCANONICAL_INFERENCE_REPLY")
        _require(set(reply) == {"profile", "request_id", "request_sha256",
                                "ticket_digest", "code", "findings", "missing_evidence"},
                 "INFERENCE_REPLY_SHAPE")
        _require(reply["profile"] == PROFILE and
                 reply["request_id"] == request["request_id"] and
                 reply["request_sha256"] == _hash(prepared.request_bytes) and
                 reply["ticket_digest"] == request["ticket_digest"],
                 "INFERENCE_REPLY_BINDING")
        code, findings, missing = reply["code"], reply["findings"], reply["missing_evidence"]
        _require(type(code) is str and code in CODES and type(findings) is list
                 and len(findings) <= 2 and type(missing) is list and len(missing) <= 4
                 and all(type(x) is str and x in MISSING for x in missing)
                 and len(set(missing)) == len(missing), "INFERENCE_REPLY_VALUES")
        _require((bool(findings) == (code == "ANALYSIS_COMPLETE")) and
                 (code != "INSUFFICIENT_EVIDENCE" or bool(missing)),
                 "INFERENCE_RESULT_SEMANTICS")
        refs = [row["evidence_ref"] for row in request["evidence"]]
        cited, kinds = set(), set()
        for item in findings:
            _require(type(item) is dict and set(item) == {"code", "evidence_refs"},
                     "INFERENCE_FINDING_SHAPE")
            kind, evidence = item["code"], item["evidence_refs"]
            _require(type(kind) is str and kind in FINDINGS and kind not in kinds,
                     "INFERENCE_FINDING_UNSUPPORTED")
            _require(type(evidence) is list and 1 <= len(evidence) <= len(refs) and
                     all(type(x) is str and x in refs for x in evidence) and
                     len(set(evidence)) == len(evidence), "INFERENCE_EVIDENCE_UNKNOWN")
            # Do not implement another signal detector. The rotation hint
            # is admissible only as an unverified hypothesis supported by
            # the already emitted C1 reason and its complete window.
            if kind == "POSSIBLE_SENSOR_AXIS_ROTATION":
                _require(request["cue_reason"] == "SUSTAINED_RATE_UNVERIFIED_FRAME"
                         and evidence == refs, "INFERENCE_FINDING_NOT_SUPPORTED_BY_CUE")
            cited.update(evidence)
            kinds.add(kind)
        return {"code": code, "evidence_refs": [x for x in refs if x in cited],
                "findings": findings, "missing_evidence": missing}
    except InferenceError:
        raise
    except Exception:
        raise InferenceError("INFERENCE_REPLY_INVALID") from None


def bind_fixture_outcome(schema, prepared, raw, bundle, *, now_ns):
    """Ephemeral review companion; never a Work/History writer or release.

    Caller must have used actual Work.finish with the original current ticket,
    then recheck authority/time at any eventual external disclosure boundary.
    Existing Work commits code/refs, not the provider's findings or raw reply.
    Matching a bundle is therefore NOT a Work commitment to the assessment.
    No IMU interpretation is inserted into the existing Oneiric-only field.
    """
    try:
        accepted = validate_fixture_reply(prepared, raw, now_ns=now_ns)
        result = validate_result_bundle(schema, bundle)
        ticket = decode(prepared.ticket_bytes)
        outcome, trace = result["outcome"], result["cognitive_trace"]
        _require(all(outcome[k] == ticket[k] for k in
                     ("goal_id", "goal_revision", "context", "task_generation")) and
                 outcome["admission_ref"] == prepared.admission_ref and
                 outcome["task_ref"] == TASK and
                 outcome["code"] == accepted["code"] and
                 outcome["evidence_refs"] == accepted["evidence_refs"] and
                 outcome["verification"] == "UNVERIFIED" and outcome["interpretation"] is None and
                 trace["provenance_class"] == "SYNTHETIC" and
                 trace["may_actuate"] is False and trace["grants_authority"] is False,
                 "INFERENCE_OUTCOME_BINDING")
        return {"status": "EPHEMERAL_UNVERIFIED_CANDIDATE", "fixture_only": True,
                "request_sha256": _hash(prepared.request_bytes),
                "reply_sha256": _hash(raw),
                "work_trace_ref": trace["trace_id"], "work_outcome_digest": trace["outcome_digest"],
                "assessment": accepted, "limitations": list(LIMITATIONS),
                "reply_committed_by_work": False,
                "verification": "UNVERIFIED", "may_disclose": False,
                "may_actuate": False, "grants_authority": False}
    except InferenceError:
        raise
    except Exception:
        raise InferenceError("INFERENCE_OUTCOME_INVALID") from None
