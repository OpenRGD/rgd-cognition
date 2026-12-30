"""M2.1B.3A local synthetic session fencing lab, NOT a live receiver or issuer.

Trusted fixture host supplies a current authority projection. This is not a
wire contract, token, provider, sensor adapter or authentication mechanism.
One existing CoreBAttentionHost/KernelSession owns attention/admission/Work.
Only a single, nonrenewable, stream-wide fixture lease is modeled.
"""
from __future__ import annotations

from dataclasses import dataclass
from threading import current_thread

from .attention_c1 import SourceBinding, _validate
from .ri_utc import UtcProfile
from .attention_c1_demo import fixture_binding
from .contracts import encode
from .core_b_adapter import BridgeError, Limits, digest
from .core_b_c1 import CoreBAttentionHost
from .rgd_context import RGDContextResolver

MAX_NS = (1 << 63) - 1
MAX_LEASE_NS = 60_000_000_000


class SessionFenceError(ValueError):
    """Stable lab diagnostic; never disclose callback or sample details."""


def _require(condition, reason):
    if not condition:
        raise SessionFenceError(reason)


@dataclass(frozen=True)
class FixtureScope:
    """Local fixture projection, not a new shared RGD identity or grant."""
    runtime_id: str
    attention_session: str
    binding: SourceBinding
    context_revision: str
    purpose: str = "cognition"


@dataclass(frozen=True)
class FixtureLease:
    """Already authorized synthetic projection; caller supplies it, COG never issues it.

    One immutable scope/generation/deadline covers ALL contributing samples.
    None from the current-authority callback represents denied/unavailable.
    """
    scope: FixtureScope
    generation: int
    expires_ns: int


class AttentionSessionLab:
    """One owner thread; finite fixture-only session, no automatic restart.

    All methods except the immutable scope property are owner-thread-only.
    External authority, clock and context suppliers are trusted synchronous
    bounded fixture code. Calls cannot be preempted, and a local recheck does
    not order remote revocation. No external IO or worker runs here.
    """
    def __init__(self, schema_bytes, *, resolver, clock_ns, read_current,
                 enabled=False, utc_profile: UtcProfile | None = None):
        _require(type(enabled) is bool and enabled, "FENCE_LAB_DISABLED")
        _require(type(resolver) is RGDContextResolver and callable(clock_ns)
                 and callable(read_current), "INVALID_LAB_CONFIGURATION")
        _require(type(schema_bytes) is bytes and 0 < len(schema_bytes) <= 65536,
                 "INVALID_LAB_CONFIGURATION")
        _require(utc_profile is None or utc_profile is UtcProfile.RI_V1, "INVALID_UTC_PROFILE")
        self._utc_profile = utc_profile
        self._schema, self._resolver = schema_bytes, resolver
        self._clock, self._read_current = clock_ns, read_current
        self._thread, self._busy = current_thread(), False
        self._last_ns = -1
        self._state, self._reason = "NEW", None
        self._host, self._scope, self._lease = None, None, None
        self._deadlines = {}  # only admitted goal deadline, not a second agenda
        self._final_usage = None

    @property
    def scope(self):
        return self._scope

    def _owner(self):
        _require(current_thread() is self._thread, "WRONG_OWNER_THREAD")
        _require(not self._busy, "REENTRANT_OWNER_CALL")

    def _now(self):
        # BridgeError is deliberately used for the shared host clock. Existing
        # KernelSession.close() handles it and releases reservations without
        # inventing elapsed wall time on clock failure.
        try:
            ns = self._clock()
        except Exception:
            raise BridgeError("FENCE_CLOCK_INVALID") from None
        if type(ns) is not int or not 0 <= ns <= MAX_NS or ns < self._last_ns:
            raise BridgeError("FENCE_CLOCK_INVALID")
        self._last_ns = ns
        return ns

    def _terminal(self, reason):
        # Latch before fallible cleanup; no operation or restart after close.
        self._state, self._reason = "CLOSED", reason
        self._lease = None
        self._deadlines.clear()
        host, self._host = self._host, None
        if host is not None:
            try:
                report = host.close()
                usage = report["usage"]
                _require(all(usage[k] == 0 for k in
                    ("reserved_slots", "reserved_steps", "reserved_wall_ms")),
                    "WORK_RESERVATIONS_REMAIN")
                self._final_usage = usage
            except Exception:
                self._state, self._reason = "FAULT", "WORK_CLOSE_FAILED"
                self._final_usage = None
                # No false cleanup proof. Hold failed host for diagnosis only,
                # never route operations or reopen it.
                self._failed_host = host

    def _report(self):
        return {"state": self._state, "reason": self._reason,
                "fixture_only": True, "may_actuate": False,
                "usage": dict(self._final_usage) if self._final_usage is not None else None}

    def _gate(self, *, opening=False):
        before = self._now()
        if not opening:
            _require(before < self._lease.expires_ns, "AUTHORITY_EXPIRED")
        try:
            current = self._read_current(self._scope)
        except Exception:
            raise SessionFenceError("AUTHORITY_UNAVAILABLE") from None
        now = self._now()
        _require(type(current) is FixtureLease, "AUTHORITY_DENIED")
        _require(current.scope is self._scope, "AUTHORITY_SCOPE_CHANGED")
        _require(type(current.generation) is int and 0 <= current.generation <= 2147483647
                 and type(current.expires_ns) is int and 0 <= current.expires_ns <= MAX_NS,
                 "AUTHORITY_INVALID")
        _require(now < current.expires_ns, "AUTHORITY_EXPIRED")
        if opening:
            _require(current.expires_ns - before <= MAX_LEASE_NS, "AUTHORITY_LEASE_LIMIT")
            self._lease = current
        else:
            _require(current == self._lease, "AUTHORITY_GENERATION_OR_LEASE_CHANGED")
        # Existing Work current-context check also supervises evidence expiry
        # and charges running wall budget in the absence of any new sample.
        work = self._host.work.inspect()
        _require(self._resolver.read()["context_revision"] == self._scope.context_revision,
                 "CONTEXT_CHANGED")
        now = self._now()
        _require(now < self._lease.expires_ns, "AUTHORITY_EXPIRED")
        return now, work

    def _run(self, action, *, release=None):
        self._owner()
        _require(self._state == "ACTIVE", "SESSION_NOT_ACTIVE")
        self._busy = True
        try:
            now, work = self._gate()
            result, end = action(now, work)
            after, current_work = self._gate()
            # Do not disclose an admitted cue/ticket/result after its original
            # deadline even if a post-operation authority callback crossed it.
            if end is not None:
                _require(after < end, "EVIDENCE_EXPIRED_BEFORE_RELEASE")
            return result if release is None else release(result, current_work)
        except SessionFenceError as exc:
            self._terminal(str(exc))
            raise SessionFenceError(self._reason) from None
        except Exception:
            self._terminal("CONTEXT_CLOCK_OR_WORK_INVALID")
            raise SessionFenceError(self._reason) from None
        finally:
            self._busy = False

    def open(self):
        self._owner()
        _require(self._state == "NEW", "SESSION_NOT_NEW")
        self._busy = True
        try:
            view = self._resolver.read()
            _require(view["reference_status"] == "SOURCE_INTEGRITY_VERIFIED",
                     "CONTEXT_NOT_CURRENT")
            self._host = CoreBAttentionHost(self._schema, context_supplier=self._resolver.read,
                binding=fixture_binding(), policy=Limits(enabled=True), clock=self._now,
                utc_profile=self._utc_profile)
            self._scope = FixtureScope(self._host.runtime_id, self._host.attention.session_id,
                                       self._host.attention.binding, view["context_revision"])
            self._gate(opening=True)
            self._gate()
            self._state = "ACTIVE"
            return self._scope
        except SessionFenceError as exc:
            self._terminal(str(exc))
            raise SessionFenceError(self._reason) from None
        except Exception:
            self._terminal("CONTEXT_CLOCK_OR_WORK_INVALID")
            raise SessionFenceError(self._reason) from None
        finally:
            self._busy = False

    def set_resources(self, state):
        def apply(now, work):
            self._host.set_resources(self._host.owners.operator, state)
            return None, None
        return self._run(apply)

    def heartbeat(self):
        """Caller-pumped supervision during NO_SAMPLE; no synthetic observation."""
        def report(_, work):
            return {"state": "ACTIVE", "fixture_only": True,
                    "goals": {k: v["state"] for k, v in work["goals"].items()},
                    "usage": work["usage"]}
        return self._run(lambda now, work: (None, None), release=report)

    def gap(self):
        """Explicit owner gap notification; preserve C1 high-water and quotas."""
        def apply(now, work):
            self._host.attention.invalidate()
            return None, None
        return self._run(apply)

    def consume_fixture(self, sample, *, original_receipt_ns):
        """Only a synthetic same-domain fixture, not an RI delivery or archive.

        Full potential evidence lifetime of every accepted sample must fit
        the immutable stream-wide lease. No arrival restamping or TTL shortening.
        """
        def ingest(now, work):
            encode(sample)
            _validate("ConsoleImuRecord", sample, utc_profile=self._utc_profile)
            b = self._scope.binding
            _require(tuple(sample[k] for k in ("robot_id", "source_id", "sensor_id",
                "sensor_frame_id", "session_id")) ==
                (b.console_robot_alias, b.source_id, b.sensor_id,
                 b.sensor_frame_id, b.source_session_id), "SOURCE_SCOPE_CHANGED")
            _require(type(original_receipt_ns) is int and
                     0 <= original_receipt_ns <= now and
                     original_receipt_ns == sample["host_monotonic_ns"],
                     "ORIGINAL_RECEIPT_INVALID")
            age = self._host.attention.policy.max_age_ms * 1_000_000
            _require(original_receipt_ns <= MAX_NS - age, "EVIDENCE_DEADLINE_OVERFLOW")
            end = original_receipt_ns + age
            if now >= end or end > self._lease.expires_ns:
                self._host.attention.invalidate()
                return {"status": "WITHHELD", "reason": "EVIDENCE_EXPIRED" if now >= end
                        else "LEASE_DOES_NOT_COVER_EVIDENCE"}, None
            result = self._host.ingest(sample, received_ns=original_receipt_ns,
                                       freshness="FRESH", consent=True)
            cue = result["attention"]["cue"]
            cap = cue["expires_at_monotonic_ns"] if cue is not None else None
            if cap is not None:
                _require(cap <= self._lease.expires_ns, "CUE_OUTSIDE_LEASE")
            proposal = result["proposal"]
            if proposal is not None and proposal["admission"]["outcome"] == "ADMIT":
                goal = proposal["goal"]
                life = goal["lifetime"]
                deadline = (life["created_ms"] + life["ttl_ms"]) * 1_000_000
                _require(cap is not None and deadline <= cap, "WORK_DEADLINE_CHANGED")
                # Existing Work admission and quota already bound this set.
                self._deadlines[goal["goal_id"]] = deadline
                cap = deadline
            return result, cap
        return self._run(ingest)

    def start_work(self, goal_id):
        def start(now, work):
            _require(type(goal_id) is str and goal_id in self._deadlines
                     and work["goals"].get(goal_id, {}).get("state") == "ADMITTED",
                     "WORK_NOT_ADMITTED")
            end = self._deadlines[goal_id]
            _require(now < end, "EVIDENCE_EXPIRED")
            host = self._host
            host.work.move(host.owners.work, goal_id, "RUNNING",
                           key=digest({"fixture-start": goal_id}))
            return host.work.ticket(host.owners.work, goal_id), end
        def release(ticket, work):
            # A post-check may have consumed the remaining running budget.
            # Never hand out a ticket for a now-cancelled/changed generation.
            job = work["goals"].get(goal_id, {})
            _require(job.get("state") == "RUNNING" and
                     job.get("generation") == ticket["task_generation"],
                     "TICKET_NOT_CURRENT_BEFORE_RELEASE")
            return ticket
        return self._run(start, release=release)

    def finish_fixture(self, ticket, *, code, evidence_refs):
        """Existing Work.finish; synthetic completion only, no provider.

        Require a currently running ticket before the existing idempotency
        path; a cached completed result is not permission for re-disclosure.
        """
        def finish(now, work):
            encode(ticket)
            encode(evidence_refs)
            _require(type(ticket) is dict and type(ticket.get("goal_id")) is str,
                     "TICKET_INVALID")
            goal_id = ticket["goal_id"]
            _require(goal_id in self._deadlines and
                     work["goals"].get(goal_id, {}).get("state") == "RUNNING",
                     "TICKET_NOT_CURRENT")
            end = self._deadlines[goal_id]
            _require(now < end, "EVIDENCE_EXPIRED")
            host = self._host
            actual = host.work.ticket(host.owners.work, goal_id)
            _require(encode(ticket) == encode(actual), "TICKET_NOT_CURRENT")
            result = host.work.finish(host.owners.work, actual, code=code,
                evidence_refs=evidence_refs, key=digest({"fixture-finish": actual}))
            return result, end
        return self._run(finish)

    def stream_lost(self):
        """Trusted owner terminal loss, never an automatic reconnect."""
        self._owner()
        if self._state in ("NEW", "ACTIVE"):
            self._terminal("STREAM_LOST")
        return self._report()

    def close(self):
        self._owner()
        if self._state in ("NEW", "ACTIVE"):
            self._terminal("OPERATOR_CLOSE")
        return self._report()
