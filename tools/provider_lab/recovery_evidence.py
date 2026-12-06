"""Bounded local evidence recovery, not an authority or signed audit ledger."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import stat

ORIGINAL_HEAD = "15aad68016c31a98a253271d9ecd1014d240d100"
ORIGINAL_REPORT_SHA = "aea552cfa775da81b2ce9fad15c6a806b8c72744e6962544fc6e4ed1c751e49a"
ORIGINAL_ROWS_SHA = "281c1f7b6f958e57af4ee2a0d0cef7a174270234ea3fb4a7f94b8cd2306fee99"
PROMPTS = {
    "LOW_RATE": "6d3f0f88695b4edaec82d6c94adbdba43c2ceabd24a15c6b94fc746e9b2f12ae",
    "SUSTAINED_RATE": "fa6a3ac9a83b20d4b12682faf86070e66713e86825ed01640f8cce06093c8a34",
}
CASES = tuple(PROMPTS)
MODEL = "qwen25-15b"
PLAN = "TWO_FRESH_PROCESSES_TWO_CASES_EACH"
MAX_LINE = 16384
MAX_EVENTS = 64
MAX_JOURNAL = MAX_LINE * MAX_EVENTS
KINDS = frozenset({"TRIAL_START", "SESSION_START", "PROVIDER_STARTED", "READY",
                   "REQUEST_START", "COMPLETION_START", "REQUEST_COMPLETE",
                   "FAILURE", "SESSION_END", "TRIAL_END"})


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def encode(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True,
                      allow_nan=False).encode("ascii")


def decode(raw):
    def pairs(items):
        result = {}
        for k, v in items:
            require(k not in result, "DUPLICATE_KEY")
            result[k] = v
        return result

    def bad(_):
        raise ValueError("NONFINITE_NUMBER")

    return json.loads(raw, object_pairs_hook=pairs, parse_constant=bad)


def read_bounded(path, cap):
    p = Path(path)
    st = p.lstat()
    require(stat.S_ISREG(st.st_mode) and 0 < st.st_size <= cap, "EVIDENCE_FILE_LIMIT")
    with p.open("rb") as h:
        raw = h.read(cap + 1)
    require(len(raw) == st.st_size and len(raw) <= cap, "EVIDENCE_FILE_CHANGED")
    return raw


def fsync_dir(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def write_new(path, obj):
    """Exclusive derivative report, no overwriting any earlier trial."""
    p = Path(path)
    raw = json.dumps(obj, sort_keys=True, indent=2, allow_nan=False).encode() + b"\n"
    require(len(raw) <= MAX_JOURNAL, "REPORT_SIZE_LIMIT")
    with p.open("xb") as h:
        h.write(raw)
        h.flush()
        os.fsync(h.fileno())
    fsync_dir(p.parent)


def validate_row(row, case, repetition):
    require(type(row) is dict and row.get("case") == case and
            type(row.get("repetition")) is int and row["repetition"] == repetition,
            "ROW_ORDER_MISMATCH")
    require(row.get("prompt_sha256") == PROMPTS[case], "PROMPT_CHANGED")
    content = row.get("model_output")
    require(type(content) is str and len(content.encode()) <= 4096 and
            row.get("model_output_sha256") == sha(content.encode()), "OUTPUT_HASH_MISMATCH")
    require(type(row.get("generated_tokens")) is int and 0 < row["generated_tokens"] <= 128 and
            row.get("prompt_tokens") == 323 and row.get("tokens_evaluated") == 323,
            "TOKEN_EVIDENCE_MISMATCH")
    for k in ("wall_ms", "prompt_ms", "decode_ms", "decode_tokens_per_second"):
        v = row.get(k)
        require(type(v) in (int, float) and 0 <= v < 1e9, "TIMING_EVIDENCE_INVALID")
    a = row.get("assessment")
    require(type(a) is dict and a.get("may_disclose") is False and
            type(a.get("contract_valid")) is bool and type(a.get("within_fixture_wall_cap")) is bool and
            type(row.get("case_pass")) is bool, "ASSESSMENT_EVIDENCE_INVALID")
    require(a["within_fixture_wall_cap"] == (row["wall_ms"] < 750),
            "ORIGINAL_DEADLINE_EVIDENCE_MISMATCH")
    require(not row["case_pass"] or a["contract_valid"], "CASE_PASS_INCONSISTENT")
    return row


def recover_original(report_raw, log_raw, *, expected_report_sha=ORIGINAL_REPORT_SHA,
                     expected_rows_sha=ORIGINAL_ROWS_SHA):
    """Reconcile the known 7/8 trial. No fabricated eighth row or original mutation.

    Hash/row consistency checks are not independent source attestation. The
    original operator-provided report hash and canonical projection of the
    seven pasted rows are pinned; the complete log hash is newly observed.
    """
    require(type(report_raw) is bytes and 0 < len(report_raw) <= 65536 and
            sha(report_raw) == expected_report_sha, "ORIGINAL_REPORT_HASH_MISMATCH")
    require(type(log_raw) is bytes and 0 < len(log_raw) <= MAX_JOURNAL, "ORIGINAL_LOG_LIMIT")
    report = decode(report_raw)
    require(report["profile"] == "N150_HOST" and
            report["build"]["source_commits"]["cog"] == ORIGINAL_HEAD and
            report["execution_pass"] is False and report["failure_type"] == "TimeoutError" and
            report["fixture_only"] is True and report["work_dispatched"] is False and
            report["may_disclose"] is False and report["may_actuate"] is False and
            report["deployment_authorized"] is False, "ORIGINAL_TRIAL_MISMATCH")
    require(len(report["models"]) == 1 and
            report["models"][0]["model"]["id"] == "qwen25-05b" and
            report["models"][0]["provider_reaped"] is True, "ORIGINAL_MODEL_RECORD_MISMATCH")
    rows = []
    for line in log_raw.splitlines():
        # The old runner emits exact JSON lines, not its surrounding traceback.
        # Fail on a malformed candidate instead of silently dropping a row.
        if line.lstrip().startswith(b'{"model"'):
            require(len(line) <= MAX_LINE, "ORIGINAL_ROW_LIMIT")
            obj = decode(line)
            require(type(obj) is dict and set(obj) == {"model", "run"}, "ORIGINAL_ROW_SHAPE")
            rows.append(obj)
    expected = [(m, case, rep) for m in ("qwen25-05b", MODEL)
                for rep in range(2) for case in CASES][:7]
    require(len(rows) == len(expected), "ORIGINAL_ROW_COUNT")
    for obj, (m, case, rep) in zip(rows, expected):
        require(obj["model"] == m, "ORIGINAL_MODEL_ORDER")
        validate_row(obj["run"], case, rep)
        require(obj["run"]["case_pass"] is False and
                obj["run"]["assessment"]["contract_valid"] is False and
                obj["run"]["assessment"]["within_fixture_wall_cap"] is False,
                "ORIGINAL_NEGATIVE_EVIDENCE_CHANGED")
    require([x["run"] for x in rows[:4]] == report["models"][0]["runs"],
            "ORIGINAL_REPORT_LOG_CONFLICT")
    require(sha(encode(rows)) == expected_rows_sha, "ORIGINAL_ROWS_COMMITMENT_MISMATCH")
    require(b"TimeoutError: LOCAL_REQUEST_DEADLINE" in log_raw, "ORIGINAL_TIMEOUT_NOT_FOUND")
    return {"schema": "cog.m31b2r.historical-recovery.v1-candidate",
            "source_report_sha256": sha(report_raw), "source_log_sha256": sha(log_raw),
            "source_rows_sha256": sha(encode(rows)),
            "original_head": ORIGINAL_HEAD, "original_execution_pass": False,
            "persisted_rows": 4, "recovered_log_rows": 3, "completed_rows": 7,
            "missing": {"model": MODEL, "case": "SUSTAINED_RATE", "repetition": 1,
                        "status": "TIMEOUT_NO_COMPLETION"},
            "rows": [dict(x, evidence_origin="REPORT_AND_LOG" if i < 4 else "LOG_ONLY")
                     for i, x in enumerate(rows)],
            "fixture_only": True, "may_disclose": False, "may_actuate": False,
            "deployment_authorized": False}


class Journal:
    """Exclusive finite JSONL, fsync per event. No replay/resume of a trial.

    A torn last line is distinguishable from a committed prefix. A chain
    proves consistency, not authenticity or guaranteed physical durability.
    """
    def __init__(self, path):
        self.path = Path(path)
        self.h = self.path.open("xb")
        self.count, self.previous = 0, None
        try:
            self.h.flush()
            os.fsync(self.h.fileno())
            fsync_dir(self.path.parent)
        except BaseException:
            self.h.close()
            raise

    def emit(self, kind, data):
        require(kind in KINDS and type(data) is dict and self.count < MAX_EVENTS,
                "JOURNAL_EVENT_LIMIT")
        body = {"seq": self.count, "previous_sha256": self.previous, "kind": kind, "data": data}
        event = dict(body, event_sha256=sha(encode(body)))
        raw = encode(event) + b"\n"
        require(len(raw) <= MAX_LINE, "JOURNAL_LINE_LIMIT")
        self.h.write(raw)
        self.h.flush()
        os.fsync(self.h.fileno())
        self.count += 1
        self.previous = event["event_sha256"]
        return event

    def close(self):
        self.h.close()


def read_journal(path):
    raw = read_bounded(path, MAX_JOURNAL)
    torn = not raw.endswith(b"\n")
    lines = raw.split(b"\n")
    # Discard only an incomplete final physical record; never repair it.
    lines = lines[:-1]
    require(len(lines) <= MAX_EVENTS, "JOURNAL_EVENT_LIMIT")
    events, prev = [], None
    for i, line in enumerate(lines):
        require(0 < len(line) + 1 <= MAX_LINE, "JOURNAL_LINE_LIMIT")
        event = decode(line)
        require(type(event) is dict and set(event) ==
                {"seq", "previous_sha256", "kind", "data", "event_sha256"} and
                type(event["seq"]) is int and event["seq"] == i and
                event["previous_sha256"] == prev and event["kind"] in KINDS and
                type(event["data"]) is dict and encode(event) == line, "JOURNAL_CHAIN_INVALID")
        body = {k: v for k, v in event.items() if k != "event_sha256"}
        require(event["event_sha256"] == sha(encode(body)), "JOURNAL_DIGEST_MISMATCH")
        events.append(event)
        prev = event["event_sha256"]
    return events, torn


def summarize(events, torn=False):
    """Separate completed diagnostic cohort from the historical failed trial."""
    rows, ends, failures, starts = [], [], [], []
    for e in events:
        d = e["data"]
        if e["kind"] == "SESSION_START":
            starts.append(d["session"])
        elif e["kind"] == "REQUEST_COMPLETE":
            validate_row(d["row"], d["case"], d["session"])
            require(d["model"] == MODEL, "DIAGNOSTIC_MODEL_MISMATCH")
            rows.append(d)
        elif e["kind"] == "FAILURE":
            failures.append(d)
        elif e["kind"] == "SESSION_END":
            ends.append(d)
    terminal = bool(events and events[-1]["kind"] == "TRIAL_END")
    seen = [(x["session"], x["case"]) for x in rows]
    require(len(seen) == len(set(seen)) and all(s in (0, 1) and c in CASES for s, c in seen),
            "DIAGNOSTIC_ROW_ID_CONFLICT")
    expected = [(s, c) for s in range(2) for c in CASES]
    # Check every expected session's event order as well as output count.
    signature = [("TRIAL_START", None, None)]
    for s in range(2):
        signature += [(k, s, None) for k in ("SESSION_START", "PROVIDER_STARTED", "READY")]
        for c in CASES:
            signature += [(k, s, c) for k in ("REQUEST_START", "COMPLETION_START", "REQUEST_COMPLETE")]
        signature += [("SESSION_END", s, None)]
    signature += [("TRIAL_END", None, None)]
    observed = [(e["kind"], e["data"].get("session"), e["data"].get("case")) for e in events]
    pass_ = (not torn and terminal and not failures and
             observed == signature and starts == [0, 1] and
             [(x["session"], x["case"]) for x in rows] == expected and
             [x["session"] for x in ends] == [0, 1] and
             all(x["provider_reaped"] is True and x["session_complete"] is True for x in ends) and
             events[0]["data"].get("plan") == PLAN and
             events[-1]["data"].get("execution_pass") is True)
    return {"schema": "cog.m31b2r.diagnostic-summary.v1-candidate", "plan": PLAN,
            "events": len(events), "torn_tail": torn, "terminal": terminal,
            "execution_pass": pass_, "original_trial_execution_pass": False,
            "completed": len(rows), "contract_valid": sum(x["row"]["assessment"]["contract_valid"] for x in rows),
            "case_pass": sum(x["row"]["case_pass"] for x in rows),
            "within_750ms": sum(x["row"]["assessment"]["within_fixture_wall_cap"] for x in rows),
            "rows": rows, "session_ends": ends, "failures": failures,
            "trial_start": events[0]["data"] if events and events[0]["kind"] == "TRIAL_START" else None,
            "trial_end": events[-1]["data"] if terminal else None,
            "fixture_only": True, "work_dispatched": False, "may_disclose": False,
            "may_actuate": False, "deployment_authorized": False}
