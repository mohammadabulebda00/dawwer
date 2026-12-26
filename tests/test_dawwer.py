import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
import zipfile

from dawwer import text as T
from dawwer.extract import extract
from dawwer.index import Index

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def write_docx(path, paragraphs):
    body = "".join(f"<w:p><w:r><w:t>{p}</w:t></w:r></w:p>" for p in paragraphs)
    xml = ('<?xml version="1.0" encoding="UTF-8"?><w:document xmlns:w="http://schemas.openxmlformats.org/'
           f'wordprocessingml/2006/main"><w:body>{body}</w:body></w:document>')
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("word/document.xml", xml)


def write_pptx(path, slides):
    with zipfile.ZipFile(path, "w") as z:
        for i, words in enumerate(slides, 1):
            z.writestr(f"ppt/slides/slide{i}.xml",
                       '<p:sld xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" '
                       'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">'
                       f"<a:p><a:r><a:t>{words}</a:t></a:r></a:p></p:sld>")


def write_pdf(path, pages):
    """A minimal PDF with one line of Latin text per page."""
    objects = ["<< /Type /Catalog /Pages 2 0 R >>", None,
               "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    kids = []
    for line in pages:
        stream = f"BT /F1 18 Tf 50 700 Td ({line}) Tj ET".encode()
        objects.append(f"<< /Length {len(stream)} >>\nstream\n{stream.decode()}\nendstream")
        content = len(objects)
        objects.append(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
                       f"/Resources << /Font << /F1 3 0 R >> >> /Contents {content} 0 R >>")
        kids.append(f"{len(objects)} 0 R")
    objects[1] = f"<< /Type /Pages /Kids [{' '.join(kids)}] /Count {len(kids)} >>"
    out, offsets = bytearray(b"%PDF-1.4\n"), []
    for i, obj in enumerate(objects, 1):
        offsets.append(len(out))
        out += f"{i} 0 obj\n{obj}\nendobj\n".encode()
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    out += "".join(f"{o:010d} 00000 n \n" for o in offsets).encode()
    out += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF".encode()
    with open(path, "wb") as f:
        f.write(out)


class TextTests(unittest.TestCase):
    def test_arabic_spelling_differences_are_ignored(self):
        self.assertEqual(T.normalize("أَحْمَدُ"), "احمد")
        self.assertEqual(T.normalize("مدرسة إلى آخر"), "مدرسه الي اخر")
        self.assertEqual(T.normalize("ـــكتـــاب"), "كتاب")
        self.assertEqual(T.normalize("٢٠٢٦ Report"), "2026 report")

    def test_prefixes_are_indexed_bare(self):
        indexed = T.index_text("مسك الدفاتر وبالحسابات")
        self.assertIn("دفاتر", indexed.split())
        self.assertIn("حسابات", indexed.split())

    def test_snippet_highlights_original_characters(self):
        pieces = T.snippet("هذه شهادةٌ في مسكِ الدفاترِ المحاسبية", "مسك الدفاتر")
        marked = [s for s, h in pieces if h]
        self.assertEqual(marked, ["مسكِ", "الدفاترِ"])

    def test_query_with_quotes_and_symbols_is_safe(self):
        self.assertEqual(T.fts_query('"hello" AND (world)'), '"hello" AND "and"* AND "world"*')
        self.assertEqual(T.fts_query('cat -dog -"big fish"'), '"cat"*')
        self.assertEqual(T.excluded_query('cat -dog -"big fish"'), '"dog" OR "big fish"')
        self.assertEqual(T.fts_query("  ...  "), "")


class ExtractTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.d = self.dir.name

    def tearDown(self):
        self.dir.cleanup()

    def test_every_format(self):
        import openpyxl

        write_docx(os.path.join(self.d, "a.docx"), ["عقد إيجار الشقة", "Rent contract"])
        write_pptx(os.path.join(self.d, "b.pptx"), ["first slide", "خطة التسويق"])
        write_pdf(os.path.join(self.d, "c.pdf"), ["Invoice number 1042", "Payment received"])
        book = openpyxl.Workbook()
        book.active.title = "Sales"
        book.active.append(["المنتج", "الكمية"])
        book.active.append(["قهوة", 12])
        book.save(os.path.join(self.d, "d.xlsx"))
        with open(os.path.join(self.d, "e.txt"), "w", encoding="cp1256") as f:
            f.write("ملاحظات الاجتماع")

        self.assertIn("عقد إيجار", extract(os.path.join(self.d, "a.docx"))[0][1])
        self.assertEqual(extract(os.path.join(self.d, "b.pptx"))[1], ("slide 2", "خطة التسويق"))
        self.assertEqual([p for p, _ in extract(os.path.join(self.d, "c.pdf"))], ["page 1", "page 2"])
        with open(os.path.join(self.d, "f.eml"), "w", encoding="utf-8") as f:
            f.write("Subject: Lease renewal\nFrom: a@example.com\nContent-Type: text/plain\n\nPlease sign the lease.")
        with zipfile.ZipFile(os.path.join(self.d, "g.epub"), "w") as z:
            z.writestr("OPS/ch1.xhtml", "<html><body><p>Once upon a harbour</p></body></html>")
        self.assertIn("Lease renewal", extract(os.path.join(self.d, "f.eml"))[0][1])
        self.assertIn("sign the lease", extract(os.path.join(self.d, "f.eml"))[0][1])
        self.assertEqual(extract(os.path.join(self.d, "g.epub"))[0][0], "chapter 1")

        place, body = extract(os.path.join(self.d, "d.xlsx"))[0]
        self.assertEqual(place, "sheet Sales")
        self.assertIn("قهوة  12", body)
        self.assertEqual(extract(os.path.join(self.d, "e.txt"))[0][1], "ملاحظات الاجتماع")


class IndexTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.files = os.path.join(self.dir.name, "files")
        os.makedirs(os.path.join(self.files, "node_modules"))
        write_docx(os.path.join(self.files, "certificate.docx"), ["شهادة دورة في مسك الدفاتر المحاسبية"])
        write_pdf(os.path.join(self.files, "report.pdf"), ["Quarterly report", "Regression results for sales"])
        with open(os.path.join(self.files, "notes.md"), "w", encoding="utf-8") as f:
            f.write("Meeting with أحمد about the budget")
        with open(os.path.join(self.files, "node_modules", "skip.txt"), "w") as f:
            f.write("budget")
        self.index = Index(os.path.join(self.dir.name, "index.db"))

    def tearDown(self):
        self.index.close()
        self.dir.cleanup()

    def names(self, query, kinds=None):
        return [h.name for h in self.index.search(query, kinds)]

    def test_migrate_and_scope_ocr(self):
        import sqlite3
        from dawwer.index import SCHEMA
        db = os.path.join(self.dir.name, "old.db")
        old = sqlite3.connect(db)
        old.executescript(SCHEMA.replace("mtime_ns INTEGER,", ""))
        old.execute("INSERT INTO files(path,name,kind,size,mtime,status,ocr) VALUES(?,?,?,?,?,?,0)",
                    (os.path.join(self.dir.name, "other.jpg"), "other.jpg", "image", 1, 1, "ok"))
        old.commit()
        old.close()
        migrated = Index(db)
        try:
            migrated.update([self.files])
            self.assertEqual(migrated.conn.execute("SELECT ocr FROM files WHERE name='other.jpg'").fetchone(), (0,))
            self.assertTrue(migrated.search("budget"))
        finally:
            migrated.close()

    def test_database_error_is_visible(self):
        self.index.conn.execute("DROP TABLE search")
        with self.assertRaisesRegex(RuntimeError, "Search failed"):
            self.index.search("budget")

    def test_sheet_names_and_preview(self):
        import openpyxl
        path = os.path.join(self.files, "mixed.xlsx")
        book = openpyxl.Workbook()
        book.active.title = "2026"
        book.active.append(["needle"])
        book.create_sheet("Sales").append(["needle"])
        book.save(path)
        self.index.update([self.files], use_ocr=False)
        self.assertEqual(self.index.search("needle")[0].places, ["sheet 2026", "sheet Sales"])
        self.assertEqual(len(self.index.preview(path)), 2)

    def test_retry_and_fast_update(self):
        from pathlib import Path
        from unittest.mock import patch
        path = Path(self.files, "change.txt")
        path.write_text("alpha")
        stamp = path.stat().st_mtime_ns
        with patch("dawwer.index.extract", side_effect=OSError("busy")):
            self.index.update([self.files], use_ocr=False)
        self.index.update([self.files], use_ocr=False)
        self.assertIn(path.name, self.names("alpha"))
        path.write_text("bravo")
        os.utime(path, ns=(stamp, stamp + 200_000_000))
        self.index.update([self.files], use_ocr=False)
        self.assertIn(path.name, self.names("bravo"))
        self.assertNotIn(path.name, self.names("alpha"))

    def test_search_and_update(self):
        state = self.index.update([self.files], use_ocr=False)
        self.assertEqual((state.found, state.added), (3, 3))

        self.assertEqual(self.names("دفاتر"), ["certificate.docx"])     # without «ال»
        self.assertEqual(self.names("شهاده المحاسبيه"), ["certificate.docx"])  # ة typed as ه
        self.assertEqual(self.names("احمد"), ["notes.md"])                # أ typed as ا
        self.assertEqual(self.names("regress"), ["report.pdf"])           # prefix
        self.assertEqual(self.names("budget"), ["notes.md"])              # node_modules skipped
        self.assertEqual(self.names("report"), ["report.pdf"])            # file name
        self.assertEqual(self.names("budget", {"pdf"}), [])
        hit = self.index.search("regression")[0]
        self.assertEqual(hit.place, "page 2")
        self.assertTrue(any(h for _, h in hit.snippet))

        again = self.index.update([self.files], use_ocr=False)
        self.assertEqual((again.unchanged, again.added), (3, 0))

        time.sleep(0.05)
        path = os.path.join(self.files, "notes.md")
        with open(path, "w", encoding="utf-8") as f:
            f.write("New plan for the garden")
        os.utime(path, (time.time() + 5, time.time() + 5))
        os.remove(os.path.join(self.files, "report.pdf"))
        third = self.index.update([self.files], use_ocr=False)
        self.assertEqual((third.added, third.removed), (1, 1))
        self.assertEqual(self.names("budget"), [])
        self.assertEqual(self.names("garden"), ["notes.md"])
        self.assertEqual(self.names("regression"), [])

    def test_removed_folder_leaves_the_index(self):
        self.index.update([self.files], use_ocr=False)
        other = os.path.join(self.dir.name, "other")
        os.makedirs(other)
        self.index.update([other], use_ocr=False, prune=True)
        self.assertEqual(self.index.stats()["seen"], 0)

    def test_indexing_one_folder_keeps_the_others(self):
        self.index.update([self.files], use_ocr=False)
        other = os.path.join(self.dir.name, "other")
        os.makedirs(other)
        with open(os.path.join(other, "garden.txt"), "w") as f:
            f.write("garden")
        self.index.update([other], use_ocr=False)
        self.assertEqual(self.index.stats()["seen"], 4)
        self.assertEqual(self.names("garden"), ["garden.txt"])

    def test_unplugged_folder_keeps_its_files(self):
        self.index.update([self.files], use_ocr=False)
        os.rename(self.files, self.files + "-away")
        self.index.update([self.files], use_ocr=False, prune=True)
        self.assertEqual(self.index.stats()["seen"], 3)

    def test_phrase_exclusion_and_arabic_article(self):
        self.index.update([self.files], use_ocr=False)
        self.assertEqual(self.names("الدفاتر"), ["certificate.docx"])
        self.assertEqual(self.names('"مسك الدفاتر"'), ["certificate.docx"])
        self.assertEqual(self.names('"الدفاتر مسك"'), [])
        self.assertEqual(self.names("report -regression"), [])
        self.assertEqual(self.names("report", None), ["report.pdf"])
        [hit] = self.index.search("re")          # «re» is on both pages
        self.assertEqual(hit.places, ["page 1", "page 2"])

    def test_search_is_limited_to_folders(self):
        self.index.update([self.files], use_ocr=False)
        self.assertEqual(self.index.search("budget", folders=[os.path.join(self.dir.name, "elsewhere")]), [])
        self.assertEqual(len(self.index.search("budget", folders=[self.files])), 1)

    def test_command_line(self):
        db = os.path.join(self.dir.name, "cli.db")
        env = {k: v for k, v in os.environ.items() if k not in ("PYTHONIOENCODING", "PYTHONUTF8")}
        run = lambda *a: subprocess.run([sys.executable, "-m", "dawwer", "--db", db, *a], cwd=ROOT,
                                        capture_output=True, env=env)
        done = run("index", self.files, "--no-ocr")
        self.assertEqual(done.returncode, 0, done.stderr)
        done = run("search", "مسك الدفاتر", "--json")
        self.assertEqual(done.returncode, 0, done.stderr)
        [hit] = json.loads(done.stdout.decode("utf-8"))
        self.assertEqual(hit["name"], "certificate.docx")
        self.assertIn("الدفاتر", hit["snippet"])
        self.assertEqual(run("search", "nothing-like-this").returncode, 1)


@unittest.skipUnless(sys.platform == "win32", "Windows OCR")
class OcrTests(unittest.TestCase):
    def test_reads_text_in_an_image(self):
        from dawwer import ocr

        if not any(tag.lower().startswith("en") for tag in ocr.available()):
            self.skipTest("no English OCR language installed")
        from PIL import Image, ImageDraw, ImageFont

        image = Image.new("RGB", (1200, 300), "white")
        try:
            font = ImageFont.truetype("arial.ttf", 48)
        except OSError:
            self.skipTest("no Arial")
        ImageDraw.Draw(image).text((40, 110), "Electricity bill March total 320", fill="black", font=font)
        self.assertIn("Electricity", ocr.recognize(image))


if __name__ == "__main__":
    unittest.main()
