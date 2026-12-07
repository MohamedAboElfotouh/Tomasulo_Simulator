"""Tests for tools/package_submission.py (submission structure checker and zip builder)."""
import importlib.util
import io
import tempfile
import unittest
import zipfile
from contextlib import redirect_stdout
from pathlib import Path

_TOOL = Path(__file__).resolve().parent.parent / "tools" / "package_submission.py"
if _TOOL.is_file():
    _spec = importlib.util.spec_from_file_location("package_submission", _TOOL)
    pkg = importlib.util.module_from_spec(_spec)
    _spec.loader.exec_module(pkg)
else:   # the submitted zip has no tools/ folder; the packager only matters in the repository
    raise unittest.SkipTest("tools/package_submission.py not present (submission copy)")


def make_repo(root: Path, *, programs=3, journals=3, report="Report.pdf", readme="Names: A 1, B 2, C 3\n"):
    (root / "Source Code" / "__pycache__").mkdir(parents=True)
    (root / "Source Code" / "engine.py").write_text("x = 1\n")
    (root / "Source Code" / "__pycache__" / "engine.cpython-312.pyc").write_bytes(b"\0")
    (root / ".idea").mkdir()
    (root / ".idea" / "misc.xml").write_text("<x/>")
    (root / "Test").mkdir()
    for k in range(programs):
        (root / "Test" / f"prog{k}.asm").write_text("RET\n")
        (root / "Test" / f"prog{k}_mem.txt").write_text("0: 1\n")
    (root / "Journals").mkdir()
    for k in range(journals):
        (root / "Journals" / f"member{k}.txt").write_text("Dec 6, 7:00AM: work\n")
    if readme is not None:
        (root / "readme.txt").write_text(readme)
    if report:
        (root / "Report").mkdir()
        (root / "Report" / report).write_bytes(b"%PDF")
        (root / "Report" / "REPORT_TEMPLATE.md").write_text("# template")


class TestPackaging(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.repo = Path(self._tmp.name)

    def run_main(self, *args) -> tuple[int, str]:
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = pkg.main(["--repo", str(self.repo), *args])
        return code, buf.getvalue()

    def test_valid_repo_builds_required_layout(self):
        make_repo(self.repo)
        out = self.repo / "sub.zip"
        code, text = self.run_main("--out", str(out))
        self.assertEqual(code, 0, text)
        names = zipfile.ZipFile(out).namelist()
        self.assertIn("readme.txt", names)
        self.assertIn("Report.pdf", names)
        self.assertIn("Source Code/engine.py", names)
        self.assertIn("Test/prog0_mem.txt", names)
        self.assertEqual(sum(n.startswith("Journals/") for n in names), 3)
        self.assertFalse(any("__pycache__" in n or ".idea" in n or n.endswith(".pyc") for n in names))
        self.assertEqual({n.split("/")[0] for n in names},
                         {"readme.txt", "Journals", "Source Code", "Test", "Report.pdf"})

    def test_check_reports_each_problem(self):
        make_repo(self.repo, programs=2, journals=0, report=None, readme="Names: <NAME 1> <ID 1>\n")
        code, text = self.run_main("--check")
        self.assertEqual(code, 1)
        for needle in ("placeholders", "Journals/", "at least 3", "No report"):
            self.assertIn(needle, text)

    def test_refuses_to_build_broken_repo_unless_forced(self):
        make_repo(self.repo, programs=1)
        out = self.repo / "sub.zip"
        code, _ = self.run_main("--out", str(out))
        self.assertEqual(code, 1)
        self.assertFalse(out.exists())
        code, _ = self.run_main("--out", str(out), "--force")
        self.assertEqual(code, 0)
        self.assertTrue(out.exists())

    def test_warnings_do_not_block(self):
        make_repo(self.repo, journals=2, report="Report.md")
        code, text = self.run_main("--check")
        self.assertEqual(code, 0)
        self.assertIn("every member needs one", text)
        self.assertIn("export it to PDF", text)

    def test_report_docx_with_todo_blocks_build(self):
        make_repo(self.repo, report="Report.docx")
        docx = self.repo / "Report" / "Report.docx"
        with zipfile.ZipFile(docx, "w") as zf:
            zf.writestr("word/document.xml", "<w:t>Intro</w:t><w:t>[TODO: engine]</w:t><w:t>[TO</w:t><w:t>DO x]</w:t>")
        code, text = self.run_main("--check")
        self.assertEqual(code, 1)
        self.assertIn("2 unfinished TODO marker(s)", text)
        with zipfile.ZipFile(docx, "w") as zf:
            zf.writestr("word/document.xml", "<w:t>Finished report</w:t>")
        self.assertEqual(self.run_main("--check")[0], 0)

    def test_program_detection_ignores_memory_files(self):
        self.assertTrue(pkg.is_program_file(Path("a.asm")))
        self.assertTrue(pkg.is_program_file(Path("loop.txt")))
        self.assertFalse(pkg.is_program_file(Path("loop_mem.txt")))
        self.assertFalse(pkg.is_program_file(Path("notes.md")))


if __name__ == "__main__":
    unittest.main()
