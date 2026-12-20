#!/usr/bin/env python3
"""COG-AI-01B.1: isolated synthetic Qdrant lab; not a runtime or Memory ABI."""
import argparse
import hashlib
import http.client
import json
import math
import os
import re
import secrets
import subprocess
import sys
import time
import unittest

VERSION = "1.20.4"
IMAGE = "docker.io/qdrant/qdrant:v" + VERSION
COLLECTION = "cog_ai_01b1_fixture"
BASE = "/collections/" + COLLECTION
MAX_REPLY = 131072
SCOPE = dict(subject="fixture.so101", revision="fixture.r1",
             space="fixture.manual3", visibility="ADMITTED_FIXTURE")
QUERY = [1.0, 0.0, 0.0]


class LabError(RuntimeError):
    pass


def require(condition, code):
    if not condition:
        raise LabError(code)


def point(number, vector, **override):
    payload = dict(SCOPE, kind="DECLARED_FIXTURE", synthetic=True,
                   grants_authority=False, source_ref="fixture.record." + str(number))
    payload.update(override)
    payload["content_sha256"] = hashlib.sha256(
        payload["source_ref"].encode("ascii")).hexdigest()
    return dict(id=number, vector=vector, payload=payload)


FIXTURES = [
    point(1, [0.8, 0.6, 0.0]),
    point(2, QUERY, subject="fixture.paky01"),
    point(3, QUERY, revision="fixture.r0"),
    point(4, QUERY, space="fixture.other3"),
    point(5, QUERY, visibility="WITHHELD_FIXTURE"),
]
BY_ID = {p["id"]: p["payload"] for p in FIXTURES}


def query_body(scope):
    return dict(query=QUERY, limit=8, with_payload=True, with_vector=False,
                params={"exact": True},
                filter={"must": [{"key": k, "match": {"value": v}}
                                 for k, v in sorted(scope.items())]})


def check_points(points, expected):
    require(type(points) is list and len(points) == len(expected), "RESULT_COUNT")
    seen = set()
    for item in points:
        require(type(item) is dict and type(item.get("id")) is int, "RESULT_SHAPE")
        ident = item["id"]
        require(ident in expected and ident not in seen, "RESULT_SCOPE_OR_DUPLICATE")
        require(item.get("payload") == BY_ID[ident], "RESULT_PAYLOAD_CONFLICT")
        score = item.get("score")
        require(type(score) in (float, int) and math.isfinite(score)
                and -1.001 <= score <= 1.001, "RESULT_SCORE")
        seen.add(ident)
    require(seen == set(expected), "RESULT_MISSING")


class OfflineChecks(unittest.TestCase):
    def item(self, ident=1):
        return dict(id=ident, payload=dict(BY_ID[ident]), score=0.8)

    def test_correct(self):
        check_points([self.item()], {1})
        check_points([], set())

    def test_decoys(self):
        for ident in (2, 3, 4, 5):
            with self.subTest(ident=ident), self.assertRaises(LabError):
                check_points([self.item(ident)], {1})

    def test_payload_tamper(self):
        item = self.item()
        item["payload"]["grants_authority"] = True
        with self.assertRaises(LabError):
            check_points([item], {1})

    def test_invalid_score(self):
        for score in (float("nan"), float("inf"), True, 9.0):
            item = dict(self.item(), score=score)
            with self.assertRaises(LabError):
                check_points([item], {1})

    def test_missing_duplicate(self):
        for items in ([], [self.item(), self.item()]):
            with self.assertRaises(LabError):
                check_points(items, {1})

    def test_query_filter(self):
        body = query_body(SCOPE)
        self.assertEqual({x["key"]: x["match"]["value"]
                          for x in body["filter"]["must"]}, SCOPE)
        self.assertTrue(body["params"]["exact"])


def request(port, key, method, path, body=None, denied=False):
    # Fixed local origin; no environment proxy, redirect or provider endpoint.
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=3)
    headers = {"Content-Type": "application/json"}
    if key is not None:
        headers["api-key"] = key
    raw = None if body is None else json.dumps(body, allow_nan=False).encode()
    try:
        conn.request(method, path, body=raw, headers=headers)
        response = conn.getresponse()
        data = response.read(MAX_REPLY + 1)
        require(len(data) <= MAX_REPLY, "REPLY_LIMIT")
        if denied:
            require(response.status in (401, 403), "AUTH_DENIAL_EXPECTED")
            return None
        require(response.status == 200, "HTTP_" + str(response.status))
        out = json.loads(data)
        require(type(out) is dict, "REPLY_OBJECT")
        if path != "/":
            require(out.get("status") == "ok" and "result" in out, "QDRANT_STATUS")
            return out["result"]
        return out
    finally:
        conn.close()


def verify(port, reader):
    start = time.monotonic()
    count = request(port, reader, "POST", BASE + "/points/count", {"exact": True})
    require(count.get("count") == len(FIXTURES), "COUNT_MISMATCH")
    for scope, expected in ((SCOPE, {1}),
                            (dict(SCOPE, subject="fixture.unknown"), set()),
                            (dict(SCOPE, revision="fixture.unknown"), set()),
                            (dict(SCOPE, space="fixture.unknown"), set())):
        result = request(port, reader, "POST", BASE + "/points/query", query_body(scope))
        check_points(result["points"], expected)
    return round((time.monotonic() - start) * 1000, 3)


def run_lab(engine):
    # Force local daemon/engine. No inherited provider keys or remote context flags.
    cli = ["docker", "--host", "unix:///var/run/docker.sock"] if engine == "docker" else ["podman", "--remote=false"]
    allowed_env = ("PATH", "HOME", "USER", "LOGNAME", "LANG", "LC_ALL",
                   "XDG_RUNTIME_DIR", "XDG_CONFIG_HOME", "XDG_DATA_HOME",
                   "DBUS_SESSION_BUS_ADDRESS")
    env = {k: os.environ[k] for k in allowed_env if k in os.environ}
    admin, reader = secrets.token_hex(32), secrets.token_hex(32)
    env.update(QDRANT__SERVICE__API_KEY=admin, QDRANT__SERVICE__READ_ONLY_API_KEY=reader)
    name = "cog-ai-01b1-" + secrets.token_hex(8)
    receipt = dict(experiment="COG-AI-01B.1", engine=engine, image_tag=IMAGE,
                   synthetic_only=True, real_profile_indexed=False,
                   memory_connected=False, live_integration=False,
                   container_name=name, checks=[], status="HOLD", cleanup="NOT_CREATED")
    cid = None

    def command(args, timeout=30):
        result = subprocess.run(cli + args, env=env, stdin=subprocess.DEVNULL,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                text=True, timeout=timeout, check=False)
        require(result.returncode == 0, "ENGINE_" + args[0].upper() + "_FAILED")
        return result.stdout.strip()

    def port_of():
        value = command(["port", cid, "6333/tcp"])
        match = re.fullmatch(r"127\.0\.0\.1:([0-9]{1,5})", value)
        require(match is not None, "LOOPBACK_PORT_EXPECTED")
        port = int(match.group(1))
        require(1 <= port <= 65535, "PORT_RANGE")
        return port

    def ready(port):
        for _ in range(20):
            try:
                meta = request(port, admin, "GET", "/")
            except (OSError, http.client.HTTPException, LabError, ValueError):
                time.sleep(0.5)
                continue
            require(meta.get("version") == VERSION, "SERVER_VERSION_MISMATCH")
            return meta["version"]
        raise LabError("SERVER_NOT_READY")

    try:
        command(["pull", IMAGE], timeout=180)
        image_id = command(["image", "inspect", "--format", "{{.Id}}", IMAGE])
        digests = json.loads(command(["image", "inspect", "--format", "{{json .RepoDigests}}", IMAGE]))
        require(re.fullmatch(r"(sha256:)?[0-9a-f]{64}", image_id) is not None,
                "IMAGE_ID_EXPECTED")
        require(type(digests) is list and len(digests) > 0 and
                all(type(x) is str and re.search(r"@sha256:[0-9a-f]{64}$", x)
                    for x in digests), "IMAGE_DIGEST_EXPECTED")
        receipt.update(image_id=image_id, repo_digests=digests)
        receipt["cleanup"] = "CHECK_NAME_IF_RUN_FAILS"
        cid_raw = command(["run", "-d", "--pull=never", "--name", name,
                           "--publish", "127.0.0.1::6333", "--memory=768m",
                           "--cpus=1", "--pids-limit=256", "--cap-drop=ALL",
                           "--security-opt=no-new-privileges",
                           "-e", "QDRANT__TELEMETRY_DISABLED=true",
                           "-e", "QDRANT__SERVICE__API_KEY",
                           "-e", "QDRANT__SERVICE__READ_ONLY_API_KEY", image_id])
        require(re.fullmatch(r"[0-9a-f]{64}", cid_raw) is not None, "CONTAINER_ID_EXPECTED")
        cid = cid_raw
        receipt["cleanup"] = "PENDING"
        port = port_of()
        receipt["server_version"] = ready(port)
        receipt["checks"].append("VERSION_LOOPBACK")
        request(port, None, "GET", "/collections", denied=True)
        request(port, reader, "PUT", "/collections/cog_ai_01b1_forbidden",
                {"vectors": {"size": 3, "distance": "Cosine"}}, denied=True)
        receipt["checks"].append("AUTH_AND_READ_ONLY_DENIAL")
        require(request(port, admin, "GET", "/collections").get("collections") == [],
                "FRESH_INSTANCE_REQUIRED")
        request(port, admin, "PUT", BASE, {"vectors": {"size": 3, "distance": "Cosine"}})
        for _ in range(2):
            request(port, admin, "PUT", BASE + "/points?wait=true", {"points": FIXTURES})
        receipt["pre_restart_query_batch_ms"] = verify(port, reader)
        receipt["checks"].extend(["IDEMPOTENT_UPSERT_COUNT", "SCOPE_REVISION_SPACE_VISIBILITY",
                                  "UNKNOWN_SCOPE_REVISION_SPACE_EMPTY", "PAYLOAD_MATCH"])
        command(["restart", "--time=10", cid])
        port = port_of()
        ready(port)
        receipt["post_restart_query_batch_ms"] = verify(port, reader)
        receipt["checks"].append("RESTART_PERSISTENCE")
        receipt["status"] = "PASS_SYNTHETIC"
    except (LabError, OSError, subprocess.SubprocessError, http.client.HTTPException,
            ValueError, KeyError, TypeError, AttributeError) as exc:
        # Never output headers, raw exception/request/response or engine stderr.
        receipt["error"] = str(exc) if isinstance(exc, LabError) else type(exc).__name__
    finally:
        if cid is not None:
            try:
                command(["rm", "-f", "-v", cid])
                receipt["cleanup"] = "OWN_CONTAINER_REMOVED"
            except (LabError, OSError, subprocess.SubprocessError):
                receipt["cleanup"] = "FAILED_CHECK_OWN_CONTAINER"
                receipt["status"] = "HOLD"
    print(json.dumps(receipt, indent=2, sort_keys=True))
    return 0 if receipt["status"] == "PASS_SYNTHETIC" and receipt["cleanup"] == "OWN_CONTAINER_REMOVED" else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--self-test", action="store_true")
    mode.add_argument("--engine", choices=("podman", "docker"))
    args = parser.parse_args()
    if args.self_test:
        suite = unittest.defaultTestLoader.loadTestsFromTestCase(OfflineChecks)
        return 0 if unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful() else 1
    return run_lab(args.engine)


if __name__ == "__main__":
    sys.exit(main())
