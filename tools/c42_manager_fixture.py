"""Test-only owner host. Reuse actual Manager setup and stock UnixServer.

Only disposable synthetic source metadata. Never starts a module, fetches a
producer, invokes a build, opens a robot device, or creates a real grant.
"""
import json
from pathlib import Path
import sys
from unittest.mock import patch

from rgd_registry import core as legacy
from rgd_module_manager import installation as inst, native_legacy as native
from rgd_module_manager.jobs import JobJournal
from rgd_module_manager.service import ManagerService
from rgd_module_manager.transport import UnixServer
from test_installation import inputs
from test_registry import make_fake_source


def main():
    root, sock, mode = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
    item = legacy.catalog()[0]
    key = item["id"], item["version"]
    engine = inst.InstallationEngine(root)
    if mode == "source_only":
        args = inputs(root, item)
        plan = engine.prepare(**args)
        with patch.object(native, "_fetch_pinned", side_effect=make_fake_source), \
             patch.object(native, "_run", side_effect=AssertionError("unexpected build")):
            receipt = engine.apply(**args, plan_raw=plan, confirmation=inst.approval_phrase(plan))
        if receipt["local_installation_state"] != "source_only":
            raise ValueError("FIXTURE_SOURCE_ONLY")
        if engine.receipt(*key) != receipt:
            raise ValueError("FIXTURE_RECEIPT")
    elif mode not in ("absent", "restart"):
        raise ValueError("FIXTURE_MODE")
    if mode != "restart":
        JobJournal.initialize(engine)
    journal = JobJournal(engine, read_only=True)
    service = ManagerService(engine, journal)
    with UnixServer(sock, service) as server:
        print(json.dumps({"module_id":key[0],"module_version":key[1],
                          "service_instance_id":service.instance_id}),flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
