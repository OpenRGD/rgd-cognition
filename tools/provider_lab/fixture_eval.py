"""Development-only synthetic evaluation; no provider/transport or Work release."""
from __future__ import annotations

import hashlib
from pathlib import Path

from rgd_cognition.attention_c1_demo import FixtureClock, fixture_sample
from rgd_cognition.attention_session_lab import AttentionSessionLab, FixtureLease
from rgd_cognition.contracts import decode, encode
from rgd_cognition.core_b_adapter import CoreBSchema
from rgd_cognition.inference_fixture import (
    FixtureInferencePolicy, InferenceError, prepare_fixture, validate_fixture_reply,
)
from rgd_cognition.rgd_context import RGDContextResolver

ROOT = "sha256:c049dc3fb91c19e668ef0d35b9b40d9052caf1a458b1a108d58b1896189dd5f9"
CASES = ("LOW_RATE", "SUSTAINED_RATE")
GRAMMAR = r'''
root ::= "{" ws "\"code\"" ws ":" ws code ws "," ws "\"findings\"" ws ":" ws findings ws "," ws "\"missing_evidence\"" ws ":" ws missing ws "}"
code ::= "\"ANALYSIS_COMPLETE\"" | "\"INSUFFICIENT_EVIDENCE\"" | "\"ABSTAIN\""
findings ::= "[" ws (finding (ws "," ws finding)?)? ws "]"
finding ::= "{" ws "\"code\"" ws ":" ws kind ws "," ws "\"indices\"" ws ":" ws indices ws "}"
kind ::= "\"CALIBRATION_UNRESOLVED\"" | "\"POSSIBLE_SENSOR_AXIS_ROTATION\""
indices ::= "[" ws index (ws "," ws index){0,2} ws "]"
index ::= "0" | "1" | "2"
missing ::= "[" ws (missing-kind (ws "," ws missing-kind){0,3})? ws "]"
missing-kind ::= "\"CALIBRATION\"" | "\"FRAME_TRANSFORM\"" | "\"QUALIFIED_TIME\"" | "\"CROSS_SENSOR_CORRELATION\""
ws ::= [ \t\n\r]*
'''.strip()


def make_fixture(core, core_b, case):
    if case not in CASES:
        raise ValueError("UNKNOWN_FIXED_CASE")
    raw = (Path(core_b) / "contracts/kernel/v0.1.0/schemas/kernel-goal-effect.schema.json").read_bytes()
    schema, clock = CoreBSchema(raw), FixtureClock()
    resolver = RGDContextResolver(Path(core), local_alias="lab-robot",
        expected_source_root=ROOT, clock=clock)
    if resolver.refresh()["reference_status"] != "SOURCE_INTEGRITY_VERIFIED":
        raise RuntimeError("FIXTURE_CONTEXT_INVALID")
    lease = None

    def current(scope):
        nonlocal lease
        if lease is None:
            lease = FixtureLease(scope, 1, clock() + 10_000_000_000)
        return lease

    lab = AttentionSessionLab(raw, resolver=resolver, clock_ns=clock,
                              read_current=current, enabled=True)
    try:
        lab.open()
        lab.set_resources("NORMAL")
        rows = []
        for i in range(3):
            row = fixture_sample(i, rate=0.6 if case == "SUSTAINED_RATE" else 0.0)
            rows.append(row)
            clock.value = row["host_monotonic_ns"]
            value = lab.consume_fixture(row, original_receipt_ns=clock())
        proposal = value["proposal"]
        if proposal["admission"]["outcome"] != "ADMIT":
            raise RuntimeError("FIXTURE_NOT_ADMITTED")
        ticket = lab.start_work(proposal["goal"]["goal_id"])
        report = lab.heartbeat()
        if len(report["goals"]) != 1:
            raise RuntimeError("FIXTURE_MULTIPLE_GOALS")
        p = prepare_fixture(schema, proposal=proposal, ticket=ticket,
            binding=lab.scope.binding, samples=rows,
            policy=FixtureInferencePolicy(enabled=True), now_ns=clock(),
            remaining_wall_ms=report["usage"]["reserved_wall_ms"],
            remaining_steps=report["usage"]["reserved_steps"],
            authorization_end_ns=lease.expires_ns)
    finally:
        closed = lab.close()
        if closed["state"] != "CLOSED" or any(closed["usage"][k] for k in
            ("reserved_steps", "reserved_wall_ms", "reserved_slots")):
            raise RuntimeError("FIXTURE_CLOSE_FAILED")
    # Work is already closed before any model sees synthetic data. This is
    # historical fixture evaluation, NOT dispatch, fresh authority or release.
    return p


def prompt_for(prepared):
    request = decode(prepared.request_bytes)
    evidence = [dict(index=i, acceleration_m_s2=row["acceleration_m_s2"],
                     angular_velocity_rad_s=row["angular_velocity_rad_s"])
                for i, row in enumerate(request["evidence"])]
    # Do not expose ticket/UUID/hash or original record metadata to the model.
    data = {"cue_reason": request["cue_reason"], "evidence": evidence,
            "limitations": request["limitations"]}
    instructions = (
        "Assess a synthetic IMU uncertainty inquiry. Output only the JSON object "
        "with code, findings, missing_evidence. Use ANALYSIS_COMPLETE for supported "
        "unverified findings, INSUFFICIENT_EVIDENCE if you cannot, or ABSTAIN. "
        "Finding objects have code and indices (zero-based sample indices). "
        "CALIBRATION_UNRESOLVED is supported by unverified calibration. "
        "POSSIBLE_SENSOR_AXIS_ROTATION is only supported by the sustained-rate cue "
        "and all three sample indices. Never infer body pose, physical truth or "
        "actions. Identify missing CALIBRATION, FRAME_TRANSFORM, QUALIFIED_TIME "
        "or CROSS_SENSOR_CORRELATION as applicable. Be concise."
    )
    return ("<|im_start|>system\n" + instructions + "<|im_end|>\n"
            "<|im_start|>user\n" + encode(data).decode("utf-8") +
            "<|im_end|>\n<|im_start|>assistant\n")


def assess(prepared, content, *, elapsed_ns):
    """Bind model-selected indices without rewriting its semantic choices.

    The semantic check is performed at the fixture preparation time ONLY
    because the actual Work session has already been closed. The separate
    real elapsed comparison NEVER renews or asserts an actual Work deadline.
    """
    if type(content) is not str or len(content.encode("utf-8")) > 4096:
        raise InferenceError("MODEL_CONTENT_LIMIT")
    choice = decode(content)
    if set(choice) != {"code", "findings", "missing_evidence"}:
        raise InferenceError("MODEL_CHOICE_SHAPE")
    request = decode(prepared.request_bytes)
    refs = [row["evidence_ref"] for row in request["evidence"]]
    if type(choice["findings"]) is not list or len(choice["findings"]) > 2:
        raise InferenceError("MODEL_CHOICE_SHAPE")
    findings = []
    for finding in choice["findings"]:
        if type(finding) is not dict or set(finding) != {"code", "indices"}:
            raise InferenceError("MODEL_CHOICE_SHAPE")
        indices = finding["indices"]
        if (type(indices) is not list or not 1 <= len(indices) <= len(refs)
                or any(type(i) is not int or not 0 <= i < len(refs) for i in indices)
                or len(set(indices)) != len(indices)):
            raise InferenceError("MODEL_INDEX_INVALID")
        findings.append({"code": finding["code"], "evidence_refs": [refs[i] for i in indices]})
    reply = {"profile": request["profile"], "request_id": request["request_id"],
        "request_sha256": hashlib.sha256(prepared.request_bytes).hexdigest(),
        "ticket_digest": request["ticket_digest"], "code": choice["code"],
        "findings": findings, "missing_evidence": choice["missing_evidence"]}
    checked = validate_fixture_reply(prepared, encode(reply), now_ns=prepared.prepared_ns)
    expected = ("POSSIBLE_SENSOR_AXIS_ROTATION" if
                request["cue_reason"] == "SUSTAINED_RATE_UNVERIFIED_FRAME"
                else "CALIBRATION_UNRESOLVED")
    kinds = {item["code"] for item in checked["findings"]}
    return {"contract_valid": True, "expected_finding_present": expected in kinds,
        "uncertainty_explicit": {"CALIBRATION", "FRAME_TRANSFORM"} <= set(checked["missing_evidence"]),
        "within_fixture_wall_cap": type(elapsed_ns) is int and
            0 <= elapsed_ns < prepared.expires_ns - prepared.prepared_ns,
        "choice": choice, "work_session_closed": True,
        "may_disclose": False, "may_actuate": False}
