"""Native-build metadata and guard checks; no subprocess model launch."""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tools/provider_lab"))
import native_host as n

class NativeGuardTests(unittest.TestCase):
    def cache(self, changes=None, omit=None, extra=""):
        d=dict(n.CACHE_FLAGS); d.update(changes or {})
        if omit is not None: del d[omit]
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        p=Path(tmp.name)/"CMakeCache.txt"
        p.write_text("\n".join(k+":BOOL="+v for k,v in d.items())+"\n"+extra)
        return p

    def test_exact_native_flags(self):
        self.assertEqual(n.cache_flags(self.cache()), n.CACHE_FLAGS)

    def test_cpu_and_server_flags_not_relaxed(self):
        for key,value in (("GGML_NATIVE","OFF"),("GGML_CUDA","ON"),("LLAMA_BUILD_SERVER","OFF"),
                          ("BUILD_SHARED_LIBS","ON"),("GGML_BACKEND_DL","ON")):
            with self.subTest(key=key),self.assertRaisesRegex(RuntimeError,"NATIVE_BUILD_FLAG_MISMATCH"):
                n.cache_flags(self.cache({key:value}))

    def test_missing_duplicate_flag_rejected(self):
        with self.assertRaises(RuntimeError):n.cache_flags(self.cache(omit="GGML_CPU"))
        with self.assertRaisesRegex(RuntimeError,"DUPLICATE_CMAKE_FLAG"):
            n.cache_flags(self.cache(extra="GGML_CPU:BOOL=ON\n"))

    def test_service_resource_cap_constant(self):
        self.assertEqual(n.CGROUP_LIMITS["cpu.max"],"200000 100000")
        self.assertEqual(n.CGROUP_LIMITS["memory.max"],str(4*1024**3))
        self.assertEqual(n.CGROUP_LIMITS["memory.swap.max"],"0")
        self.assertEqual(n.baseline.THREADS,2)
        self.assertEqual(n.baseline.CONTEXT,2048)
        self.assertEqual(n.baseline.TOKENS,128)

    def test_non_n150_host_profile_refuses(self):
        with patch.object(n.platform,"system",return_value="Linux"), \
             patch.object(n.platform,"machine",return_value="x86_64"), \
             patch.object(n.platform,"freedesktop_os_release",return_value={
                 "ID":"ubuntu","VERSION_ID":"22.04","PRETTY_NAME":"Ubuntu 22.04"}), \
             patch.object(n,"cpu_model",return_value="CI CPU"):
            with self.assertRaisesRegex(RuntimeError,"N150_REQUIRED"):
                n.host_facts("N150_HOST")

    def test_stage_rejects_noncanonical_path(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaisesRegex(RuntimeError,"PRIVATE_STAGE_REQUIRED"):
                n.stage_path(d)

if __name__=="__main__":
    unittest.main()
