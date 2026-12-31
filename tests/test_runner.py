"""Exercise the public server through stdio and the actual Wasmtime worker."""
import asyncio
import os
from pathlib import Path
import shutil
import sys
import tempfile
import time
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

import sandbox
from runner import Runner

ROOT = Path(__file__).resolve().parents[1]
RUNTIME = ROOT / "data" / "python-wasi.zip"
TOOLS = {"run_command", "run_tests", "build_project", "start_app", "stop_app", "get_logs"}


def fixture(case):
    temp = tempfile.TemporaryDirectory()
    case.addCleanup(temp.cleanup)
    root = Path(temp.name)
    demo = root / "shared_files" / "counter"
    shutil.copytree(ROOT / "examples" / "counter", demo)
    return root, demo


class Guards(unittest.TestCase):
    def setUp(self):
        self.root, self.demo = fixture(self)
        self.runner = Runner(self.root)
        self.addCleanup(self.runner.close)
        self.digest, _ = sandbox.snapshot(self.root, "counter")

    @patch.dict(os.environ, {"MCP_ENABLE_RUNNER": ""})
    def test_disabled_by_default(self):
        sandbox.approve(self.root, "counter", self.digest)
        with self.assertRaisesRegex(ValueError, "disabled"):
            self.runner.launch("test")

    def test_review_cannot_approve_changed_source(self):
        (self.demo / "app.py").write_text("print(99)")
        with self.assertRaisesRegex(ValueError, "changed"):
            sandbox.approve(self.root, "counter", self.digest)

    def test_names_and_job_scope(self):
        for name in ("../x", "..", "C:/outside", "smoke.py", "a b", "x;echo", ".history"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                sandbox.checked_name(name)
        with self.assertRaises(ValueError):
            self.runner.stop("1234")
        with self.assertRaises(ValueError):
            self.runner.logs("any", 0)
        with self.assertRaises(ValueError):
            self.runner.launch("app", seconds=121)

    def test_unreviewed_files_do_not_enter_guest(self):
        (self.demo / ".env").write_text("never copy")
        (self.demo / "notes.txt").write_text("notes")
        digest, files = sandbox.snapshot(self.root, "counter")
        self.assertEqual(digest, self.digest)
        self.assertEqual(set(files), {"app.py", "tests/test_counter.py", "commands/smoke.py"})

    def test_linked_or_oversize_sources_fail_closed(self):
        bad = self.demo / "bad.py"
        bad.write_bytes(b"x" * 500_001)
        with self.assertRaises(ValueError):
            sandbox.snapshot(self.root, "counter")
        bad.unlink()
        os.link(self.demo / "app.py", bad)
        with self.assertRaisesRegex(ValueError, "unlinked"):
            sandbox.snapshot(self.root, "counter")

    def test_bad_runtime_never_installs(self):
        fake = self.root / "fake.zip"
        fake.write_bytes(b"bogus")
        with self.assertRaisesRegex(ValueError, "integrity"):
            sandbox.install_runtime(self.root, fake)
        self.assertFalse((self.root / "data/python-wasi.zip").exists())


@unittest.skipUnless(RUNTIME.is_file(), "Run python sandbox.py install for actual WASI checks")
class Integration(unittest.IsolatedAsyncioTestCase):
    async def test_mcp_roundtrip(self):
        root, demo = fixture(self)
        for name in ["server.py", "runner.py", "sandbox.py", "wasi_worker.py"]:
            shutil.copy2(ROOT / name, root / name)
        sandbox.install_runtime(root, RUNTIME)
        digest, _ = sandbox.snapshot(root, "counter")
        sandbox.approve(root, "counter", digest)
        params = StdioServerParameters(command=sys.executable, args=["-B", str(root / "server.py")],
                                      env={"MCP_ENABLE_RUNNER": "1", "MCP_TRANSPORT": "stdio"})
        async with stdio_client(params) as streams, ClientSession(*streams) as client:
            await client.initialize()
            names = {tool.name for tool in (await client.list_tools()).tools}
            self.assertEqual(len(names), 18)
            self.assertTrue(TOOLS <= names)

            async def call(tool, **kwargs):
                reply = await client.call_tool(tool, kwargs)
                self.assertFalse(reply.isError, reply.content)
                return reply.structuredContent

            self.assertTrue((await client.call_tool("run_command", {"name": "unknown"})).isError)
            smoke = await call("run_command", name="smoke")
            self.assertEqual(smoke["log"], "Smoke result 42")
            self.assertEqual(smoke["exit_code"], 0)
            tests = await call("run_tests")
            self.assertEqual(tests["status"], "succeeded", tests)
            self.assertIn("Ran 2 tests", tests["log"])
            build = await call("build_project")
            self.assertEqual(build["status"], "succeeded", build)
            with ZipFile(root / build["artifact"]) as artifact:
                self.assertIn("__main__.py", artifact.namelist())
                self.assertEqual(artifact.read("app.py"), (demo / "app.py").read_bytes())
            app = await call("start_app", seconds=60)
            jid = app["job_id"]
            self.assertTrue((await client.call_tool("run_tests", {})).isError)
            deadline = time.monotonic() + 28
            while time.monotonic() < deadline:
                logs = await call("get_logs", job_id=jid)
                if "Counter ready" in logs["log"]:
                    break
                self.assertEqual(logs["status"], "running", logs)
                await asyncio.sleep(.25)
            self.assertIn("Counter ready", logs["log"])
            self.assertEqual((await call("stop_app", job_id=jid))["status"], "stopped")
            self.assertEqual((await call("get_logs", job_id=jid))["status"], "stopped")
            self.assertTrue((await client.call_tool("stop_app", {"job_id": smoke["job_id"]})).isError)
            # Exercise an existing MCP edit. A new approved digest is required before execution.
            await call("write_project_file", path="counter/new.py", content="print(1)")
            result = await client.call_tool("run_tests", {})
            self.assertTrue(result.isError)
            self.assertIn("Source changed", result.content[0].text)

    @patch.dict(os.environ, {"MCP_ENABLE_RUNNER": "1", "PRIVATE_TEST_FLAG": "host-only"})
    def test_guest_boundary_and_limits(self):
        root, demo = fixture(self)
        sandbox.install_runtime(root, RUNTIME)
        runner = Runner(root, compact=True)
        self.addCleanup(runner.close)

        def run(code, seconds=25):
            (demo / "commands/smoke.py").write_text(code, encoding="utf-8")
            sandbox.approve(root, "counter", sandbox.snapshot(root, "counter")[0])
            return runner.launch("command", "smoke", seconds)

        boundary = run("""
import os
assert 'PRIVATE_TEST_FLAG' not in os.environ
assert not os.path.exists('/project/.env')
assert not os.path.exists('/data/runner.json')
assert not hasattr(os, 'system')
try:
    open('/project/disallowed.py', 'w')
except OSError:
    pass
else:
    raise AssertionError('Writable guest!')
try:
    import socket
    socket.socket()
except (ImportError, AttributeError, OSError):
    pass
else:
    raise AssertionError('Unexpected socket access')
print('boundary ok')
""")
        self.assertEqual(boundary["status"], "succeeded", boundary)
        self.assertIn("boundary ok", boundary["log"])
        self.assertFalse((demo / "disallowed.py").exists())
        self.assertEqual(run("raise RuntimeError('fail')")["status"], "failed")
        self.assertEqual(run("import time; time.sleep(60)", 4)["status"], "timed_out")
        output = run("print('x' * 500000); import time; time.sleep(5)")
        self.assertEqual(output["status"], "output_limit", output)
        self.assertLessEqual(len(output["log"]), 1200)
        self.assertTrue(output["truncated"])


if __name__ == "__main__":
    unittest.main()
