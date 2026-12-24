import asyncio
import os
import sys
import tempfile
import time
import unittest

from tests.test_dawwer import ROOT, write_docx, write_pdf

try:
    import mcp  # noqa: F401
except ImportError:  # pragma: no cover
    mcp = None


class ServiceTests(unittest.TestCase):
    def setUp(self):
        from dawwer.mcp_server import Service

        self.dir = tempfile.TemporaryDirectory()
        self.files = os.path.join(self.dir.name, "files")
        os.makedirs(self.files)
        write_docx(os.path.join(self.files, "lease.docx"), ["عقد إيجار الشقة لمدة سنة", "Rent is due monthly"])
        write_pdf(os.path.join(self.files, "invoice.pdf"), ["Invoice number 1042", "Termination clause applies"])
        self.outside = os.path.join(self.dir.name, "secret.txt")
        with open(self.outside, "w") as f:
            f.write("not for agents")
        self.service = Service(os.path.join(self.dir.name, "index.db"), use_settings=False)

    def tearDown(self):
        self.service.stop.set()
        if self.service.thread:
            self.service.thread.join(10)
        self.service.index.close()
        self.dir.cleanup()

    def index(self):
        started = self.service.start_index([self.files], ocr=False)
        self.assertTrue(started["started"])
        self.service.thread.join(30)
        self.assertFalse(self.service.status()["running"])

    def test_empty_index_tells_the_agent_what_to_do(self):
        out = self.service.search("invoice")
        self.assertEqual(out["results"], [])
        self.assertIn("index_folders", out["note"])

    def test_search_then_read_a_page(self):
        self.index()
        status = self.service.status()
        self.assertEqual(status["files_searchable"], 2)
        self.assertTrue(status["progress"]["finished"])

        [hit] = self.service.search("termination")["results"]
        self.assertEqual((hit["name"], hit["place"]), ("invoice.pdf", "page 2"))
        self.assertIn("Termination", hit["snippet"])
        [hit] = self.service.search("ايجار", kinds=["word"])["results"]   # إ typed as ا
        self.assertEqual(hit["name"], "lease.docx")

        whole = self.service.read(os.path.join(self.files, "invoice.pdf"))
        self.assertEqual(whole["places"], ["page 1", "page 2"])
        self.assertIn("--- page 2 ---", whole["text"])
        page = self.service.read(os.path.join(self.files, "invoice.pdf"), place="2")
        self.assertNotIn("1042", page["text"])
        self.assertIn("Termination", page["text"])
        with self.assertRaises(ValueError):
            self.service.read(os.path.join(self.files, "invoice.pdf"), place="page 9")

    def test_long_text_comes_in_pieces(self):
        self.index()
        path = os.path.join(self.files, "lease.docx")
        first = self.service.read(path, max_chars=500)
        self.assertNotIn("next_offset", first)
        with open(os.path.join(self.files, "long.txt"), "w") as f:
            f.write("word " * 400)
        first = self.service.read(os.path.join(self.files, "long.txt"), max_chars=500)
        self.assertEqual((len(first["text"]), first["next_offset"]), (500, 500))
        rest = self.service.read(os.path.join(self.files, "long.txt"), offset=first["next_offset"], max_chars=5000)
        self.assertNotIn("next_offset", rest)

    def test_reads_only_allowed_folders(self):
        with self.assertRaises(ValueError):
            self.service.read(self.outside)
        self.index()
        with self.assertRaises(ValueError):
            self.service.read(self.outside)
        with self.assertRaises(ValueError):
            self.service.read(os.path.join(self.files, "..", "secret.txt"))
        sibling = self.files + "-copy"
        os.makedirs(sibling)
        with open(os.path.join(sibling, "x.txt"), "w") as f:
            f.write("prefix trick")
        with self.assertRaises(ValueError):
            self.service.read(os.path.join(sibling, "x.txt"))

    def test_read_uses_the_index_when_the_file_is_unchanged(self):
        self.index()
        path = os.path.join(self.files, "lease.docx")
        self.assertIsNotNone(self.service._cached(path))
        write_docx(path, ["new text"])
        os.utime(path, (time.time() + 5, time.time() + 5))
        self.assertIsNone(self.service._cached(path))
        self.assertIn("new text", self.service.read(path)["text"])


@unittest.skipIf(mcp is None, "mcp is not installed")
class StdioTests(unittest.TestCase):
    """Start `dawwer mcp` as a real subprocess and talk to it like an agent does."""

    def test_round_trip(self):
        from mcp import Client, StdioServerParameters

        with tempfile.TemporaryDirectory() as d:
            files = os.path.join(d, "files")
            os.makedirs(files)
            write_pdf(os.path.join(files, "invoice.pdf"), ["Invoice number 1042"])
            env = dict(os.environ, LOCALAPPDATA=d, PYTHONPATH=ROOT)
            params = StdioServerParameters(command=sys.executable,
                                           args=["-m", "dawwer", "--db", os.path.join(d, "i.db"), "mcp"],
                                           cwd=ROOT, env=env)

            async def talk():
                async with Client(params) as client:
                    names = sorted(t.name for t in (await client.list_tools()).tools)
                    self.assertEqual(names, ["index_folders", "index_status", "read_file", "search_files"])
                    out = await client.call_tool("index_folders", {"folders": [files], "ocr": False})
                    self.assertFalse(out.is_error, out)
                    for _ in range(100):
                        status = (await client.call_tool("index_status", {})).structured_content
                        if not status["running"]:
                            break
                        await asyncio.sleep(0.1)
                    found = (await client.call_tool("search_files", {"query": "invoice 1042"})).structured_content
                    [hit] = found["results"]
                    read = (await client.call_tool("read_file", {"path": hit["path"]})).structured_content
                    self.assertIn("1042", read["text"])
                    denied = await client.call_tool("read_file", {"path": os.path.join(d, "i.db")})
                    self.assertTrue(denied.is_error)
                    self.assertIn("outside the folders", denied.content[0].text)

            asyncio.run(talk())


if __name__ == "__main__":
    unittest.main()
