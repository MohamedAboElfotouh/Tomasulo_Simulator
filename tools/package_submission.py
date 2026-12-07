"""Build (or just check) the Project 2 submission archive.

Required layout (project description, "Deliverables"):
    readme.txt      names, IDs, release notes
    Journals/       one journal per member (text files)
    Source Code/    simulator source
    Test/           >= 3 assembly programs (+ their data)
    <report file>   taken from Report/ (pdf / docx preferred)

Usage (from the repository root):
    python tools/package_submission.py --check
    python tools/package_submission.py --out Project2_TeamName.zip
"""
from __future__ import annotations

import argparse
import sys
import zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
EXCLUDE_DIRS = {"__pycache__", ".idea", ".git", ".pytest_cache", ".vscode", ".mypy_cache"}
EXCLUDE_SUFFIXES = {".pyc", ".pyo"}
REPORT_SUFFIXES = (".pdf", ".docx", ".doc", ".md")      # preference order
MEMORY_HINTS = ("_mem", "_memory", "_data")


def is_program_file(p: Path) -> bool:
    if p.suffix.lower() == ".asm":
        return True
    return p.suffix.lower() == ".txt" and not p.stem.lower().endswith(MEMORY_HINTS)


def find_report(repo: Path) -> Path | None:
    folder = repo / "Report"
    if not folder.is_dir():
        return None
    for suffix in REPORT_SUFFIXES:
        hits = sorted(p for p in folder.iterdir() if p.is_file() and p.suffix.lower() == suffix
                      and not p.name.upper().startswith("REPORT_TEMPLATE"))
        if hits:
            return hits[0]
    return None


def check(repo: Path) -> tuple[list[str], list[str]]:
    """Return (errors, warnings). Errors would cost marks; warnings are worth a look."""
    errors, warnings = [], []
    readme = repo / "readme.txt"
    if not readme.is_file():
        errors.append("readme.txt is missing at the repository root.")
    else:
        text = readme.read_text(encoding="utf-8", errors="replace")
        if "<" in text and ">" in text and ("<ID" in text or "<NAME" in text):
            errors.append("readme.txt still contains <NAME>/<ID> placeholders.")
    journals = repo / "Journals"
    jfiles = [p for p in journals.glob("*.txt")] if journals.is_dir() else []
    if not jfiles:
        errors.append("Journals/ is missing or has no .txt journal.")
    elif len(jfiles) < 3:
        warnings.append(f"Journals/ has {len(jfiles)} journal(s); every member needs one.")
    src = repo / "Source Code"
    if not src.is_dir() or not any(src.glob("*.py")):
        errors.append("'Source Code/' is missing or has no .py files.")
    test = repo / "Test"
    programs = [p for p in test.iterdir() if p.is_file() and is_program_file(p)] if test.is_dir() else []
    if len(programs) < 3:
        errors.append(f"Test/ needs at least 3 assembly programs, found {len(programs)}.")
    report = find_report(repo)
    if report is None:
        errors.append("No report found in Report/ (expected .pdf or .docx).")
    elif report.suffix.lower() == ".md":
        warnings.append(f"Report is {report.name}; export it to PDF or Word before submitting.")
    for docx in sorted((repo / "Report").glob("*.docx")) if (repo / "Report").is_dir() else []:
        todos = docx_todo_count(docx)
        if todos:
            errors.append(f"{docx.name} still has {todos} unfinished TODO marker(s).")
        if report is not None and report.suffix.lower() == ".pdf" and report.stat().st_mtime < docx.stat().st_mtime:
            warnings.append(f"{report.name} is older than {docx.name}; export the PDF again.")
    return errors, warnings


def docx_todo_count(path: Path) -> int:
    """Count '[TODO' markers in a Word file's text (word/document.xml)."""
    import re
    try:
        with zipfile.ZipFile(path) as zf:
            xml = zf.read("word/document.xml").decode("utf-8", errors="replace")
    except (zipfile.BadZipFile, KeyError):
        return 0
    text = re.sub(r"<[^>]+>", "", xml)
    return text.count("[TODO")


def _files_under(folder: Path):
    for p in sorted(folder.rglob("*")):
        rel = p.relative_to(folder)
        if any(part in EXCLUDE_DIRS for part in rel.parts) or p.suffix.lower() in EXCLUDE_SUFFIXES:
            continue
        if p.is_file():
            yield p


def build(repo: Path, out: Path) -> list[str]:
    """Write the archive; returns the list of archive member names."""
    names = []
    report = find_report(repo)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
        def add(path: Path, arcname: str):
            zf.write(path, arcname)
            names.append(arcname)

        add(repo / "readme.txt", "readme.txt")
        for folder in ("Journals", "Source Code", "Test"):
            for f in _files_under(repo / folder):
                add(f, f"{folder}/{f.relative_to(repo / folder).as_posix()}")
        if report is not None:
            add(report, "Report" + report.suffix.lower())
    return names


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--repo", type=Path, default=REPO)
    ap.add_argument("--out", type=Path, default=None, help="archive to create (default: Project2_Submission.zip)")
    ap.add_argument("--check", action="store_true", help="only validate, do not build")
    ap.add_argument("--force", action="store_true", help="build even if checks fail")
    args = ap.parse_args(argv)

    errors, warnings = check(args.repo)
    for w in warnings:
        print(f"WARNING: {w}")
    for e in errors:
        print(f"ERROR:   {e}")
    if args.check:
        print("Structure OK." if not errors else f"{len(errors)} problem(s) found.")
        return 1 if errors else 0
    if errors and not args.force:
        print("Not building. Fix the errors above or pass --force.")
        return 1
    out = args.out or (args.repo / "Project2_Submission.zip")
    names = build(args.repo, out)
    print(f"Wrote {out} ({len(names)} files).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
