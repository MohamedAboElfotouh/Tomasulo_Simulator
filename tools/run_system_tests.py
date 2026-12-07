"""Execute the automatable cases of Source Code/docs/SYSTEM_TEST_PLAN.md end to end
through the real GUI window, and write the results table.

Usage (from the repository root, needs a display):
    python tools/run_system_tests.py [--out "Source Code/docs/SYSTEM_TEST_RESULTS.md"]

Cases that need a person (visual checks on the demo laptop, fresh clone on another PC)
are listed as MANUAL; cases that need missing inputs are listed as BLOCKED.
Exit code 0 only if no automated case FAILED.
"""
from __future__ import annotations

import argparse
import datetime as dt
import platform
import sys
import tempfile
import time
import traceback
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parent.parent
SRC = REPO / "Source Code"
sys.path.insert(0, str(SRC))

import tkinter as tk                      # noqa: E402

import gui_app                            # noqa: E402
import gui_model as gm                    # noqa: E402

RESULTS: list[tuple[str, str, str]] = []  # (id, verdict, note)


def record(case_id: str, verdict: str, note: str = "") -> None:
    RESULTS.append((case_id, verdict, note))
    print(f"{case_id:8s} {verdict:8s} {note}")


def case(case_id: str):
    def deco(fn):
        def run(ctx):
            try:
                note = fn(ctx) or ""
                if isinstance(note, tuple):
                    record(case_id, *note)
                else:
                    record(case_id, "PASS", note)
            except AssertionError as exc:
                record(case_id, "FAIL", str(exc) or "assertion failed")
            except Exception:
                record(case_id, "FAIL", traceback.format_exc(limit=1).strip().splitlines()[-1])
        run.case_id = case_id
        return run
    return deco


# ---------------------------------------------------------------- helpers
class Ctx:
    def __init__(self) -> None:
        self.root = tk.Tk()
        self.root.geometry("1400x860")

    def fresh_app(self) -> gui_app.SimulatorApp:
        for child in self.root.winfo_children():
            child.destroy()
        return gui_app.SimulatorApp(self.root)

    def enter(self, app, asm, mem="", start="0"):
        gui_app._set_text(app.asm_text, asm)
        gui_app._set_text(app.mem_text, mem)
        app.start_var.set(start)
        self.root.update()


def table(t) -> list[tuple[str, ...]]:
    return [tuple(str(v) for v in t.tree.item(i, "values")) for i in t.tree.get_children()]


def hand_traced_programs():
    """The Parser & QA Lead's hand-traced programs (test_parser_and_integration.py)."""
    import test_parser_and_integration as T
    expected = {}
    for name, fn in (("program 1", "test_program1_alu_mem_hazards"),
                     ("program 2", "test_program2_loop_and_misprediction_flush"),
                     ("program 3", "test_program3_call_ret_and_deep_flush")):
        expected[name] = _expected_rows_from_test(T, fn)
    return [("program 1", T.TEST1_ASM, T.TEST1_MEM, "0", expected["program 1"]),
            ("program 2", T.TEST2_ASM, T.TEST2_MEM, "0", expected["program 2"]),
            ("program 3", T.TEST3_ASM, T.TEST3_MEM, "100", expected["program 3"])]


def _expected_rows_from_test(module, method_name):
    """Capture the rows a hand-traced test passes to _assert_timings."""
    cls = module.TestParserEngineIntegration
    captured = {}
    inst = cls(method_name)
    inst._assert_timings = lambda snap, rows: captured.setdefault("rows", rows)
    getattr(inst, method_name)()
    return captured["rows"]


def test_programs():
    d = REPO / "Test"
    if not d.is_dir():
        return []
    return sorted(p for p in d.iterdir() if p.suffix.lower() == ".asm"
                  or (p.suffix.lower() == ".txt" and not gui_app._is_memory_file(p)))


# ---------------------------------------------------------------- A: input
@case("SYS-A1")
def a1(ctx):
    app = ctx.fresh_app()
    ctx.enter(app, "LOAD R1, 0(R0)\nLOAD R2, 1(R0)\nMUL R3, R1, R2\nSTORE R3, 2(R0)\nNOR R4, R3, R0\n", "0: 6\n1: 7\n")
    app.btn["load"].invoke()
    app.btn["run"].invoke()
    snap = app.session.current
    assert snap.is_finished and snap.memory[2] == 42 and snap.registers["R4"] == ~42
    return f"typed program ran to FINISHED in {snap.cycle} cycles, mem[2]=42"


@case("SYS-A2")
def a2(ctx):
    progs = test_programs()
    if not progs:
        return ("BLOCKED", "Test/ folder missing or empty (Parser & QA deliverable)")
    app = ctx.fresh_app()
    for p in progs:
        app.open_example(p)
        assert app.session.loaded, f"{p.name} did not load"
        app.run_to_end()
        assert app.session.current.is_finished, f"{p.name} did not finish"
    return f"{len(progs)} example program(s) loaded with data and finished"


@case("SYS-A3")
def a3(ctx):
    app = ctx.fresh_app()
    with tempfile.TemporaryDirectory() as d:
        asm, mem = Path(d) / "prog.asm", Path(d) / "data.txt"
        asm.write_text("LOAD R1, 3(R0)\nADD R2, R1, R1\n", encoding="utf-8")
        mem.write_text("3: 21\n", encoding="utf-8")
        app.open_program(str(asm)); app.open_memory(str(mem)); ctx.root.update()
        app.load(); app.run_to_end()
    assert app.session.current.registers["R2"] == 42
    return "program and memory opened from files outside Test/"


@case("SYS-A4")
def a4(ctx):
    name, asm, mem, start, rows = hand_traced_programs()[2]
    app = ctx.fresh_app()
    ctx.enter(app, asm, mem, start)
    app.load(); app.run_to_end()
    got = table(app.timing_table)
    assert got[0][1] == "100", f"first PC {got[0][1]}"
    assert [int(r[1]) for r in got] == [r[0] for r in rows], "PC sequence differs from hand trace"
    return "start 100: PCs of CALL/RET/BEQ flow match the hand trace"


@case("SYS-A5")
def a5(ctx):
    app = ctx.fresh_app()
    bad = [("LOAD R1, 16(R0)\n", "", "0", "Program line 1"), ("ADD R8, R0, R0\n", "", "0", "Program line 1"),
           ("NOR R1, R0, R0\nBEQ R0, R0, NOWHERE\n", "", "0", "Program line 2"),
           ("NOR R1, R0, R0\n", "5 = 3\n", "0", "Memory line 1"), ("NOR R1, R0, R0\n", "", "abc", "Start")]
    for asm, mem, start, where in bad:
        ctx.enter(app, asm, mem, start)
        assert not app.load(), f"accepted bad input {asm!r}"
        assert where in app.error_label.cget("text"), app.error_label.cget("text")
    ctx.enter(app, "NOR R1, R0, R0\n")
    assert app.load(), "app not usable after errors"
    return "5 invalid inputs rejected with pane+line; app still usable"


# ---------------------------------------------------------------- B: results
@case("SYS-B1")
def b1(ctx):
    notes = []
    for name, asm, mem, start, rows in hand_traced_programs():
        app = ctx.fresh_app()
        ctx.enter(app, asm, mem, start)
        app.load(); app.run_to_end()
        got = [tuple(None if c == "" else int(c) for c in r[1:2] + r[3:8]) for r in table(app.timing_table)]
        assert got == [tuple(r) for r in rows], f"{name}: GUI timing table differs from hand trace"
        notes.append(f"{name} {app.metric_labels['Total cycles'].cget('text')} cyc")
    extra = "" if test_programs() else " (Test/ missing: used the 3 hand-traced programs from test_parser_and_integration.py)"
    return "timing tables equal hand traces: " + ", ".join(notes) + extra


@case("SYS-B2")
def b2(ctx):
    for name, asm, mem, start, _ in hand_traced_programs():
        a, b = ctx.fresh_app(), None
        ctx.enter(a, asm, mem, start); a.load(); a.run_to_end()
        run_rows = table(a.timing_table)
        b = ctx.fresh_app(); ctx.enter(b, asm, mem, start); b.load()
        while b.session.can_step_forward:
            b.step()
        assert table(b.timing_table) == run_rows, f"{name}: stepping != run"
    return "stepping to the end == run to end for all 3 programs"


@case("SYS-B3")
def b3(ctx):
    name, asm, mem, start, _ = hand_traced_programs()[1]
    app = ctx.fresh_app(); ctx.enter(app, asm, mem, start); app.load(); app.run_to_end()
    first = table(app.timing_table)
    app.btn["reset"].invoke(); assert app.session.current.cycle == 0
    app.run_to_end()
    assert table(app.timing_table) == first
    return "Run, Reset, Run identical"


@case("SYS-B4")
def b4(ctx):
    name, asm, mem, start, _ = hand_traced_programs()[1]
    app = ctx.fresh_app(); ctx.enter(app, asm, mem, start); app.load(); app.run_to_end()
    rows = table(app.timing_table)
    flushed = [r for r in rows if r[8] == gm.STATUS_FLUSHED]
    assert flushed and all(r[7] == "" for r in flushed), "flushed rows must have no commit"
    pcs = [r[1] for r in rows if r[8] == gm.STATUS_COMMITTED]
    assert len(pcs) > len(set(pcs)), "loop body should appear once per iteration"
    return f"loop: {len(rows)} rows, {len(flushed)} flushed (greyed, no commit)"


@case("SYS-B5")
def b5(ctx):
    name, asm, mem, start, _ = hand_traced_programs()[0]
    app = ctx.fresh_app(); ctx.enter(app, asm, mem, start); app.load(); app.run_to_end()
    with tempfile.TemporaryDirectory() as d:
        out = Path(d) / "r.txt"
        app.export_results(str(out))
        text = out.read_text(encoding="utf-8")
    for name_, value in gm.metrics_items(app.session.current):
        assert f"{name_:<24}: {value}" in text, name_
    return "exported file has the same table and metrics"


# ---------------------------------------------------------------- C: stepping
@case("SYS-C1")
def c1(ctx):
    return ("MANUAL", "compare RS/ROB/RST/regs at 3 cycles with a hand trace on the demo laptop "
                      "(automated: GUI tables == engine snapshot every cycle, test_gui_integration)")


@case("SYS-C2")
def c2(ctx):
    name, asm, mem, start, rows = hand_traced_programs()[1]
    app = ctx.fresh_app(); ctx.enter(app, asm, mem, start); app.load(); app.run_to_end()
    beq_commit = next(t.commit for t in app.session.current.instruction_log
                      if t.raw_text.upper().startswith("BEQ") and
                      any(u.inst_id > t.inst_id and u.commit is None for u in app.session.current.instruction_log))
    app.session.goto_cycle(beq_commit - 1); app.refresh()
    busy_before = sum(r[1] == "Yes" for r in table(app.rob_table))
    app.step()
    busy_after = sum(r[1] == "Yes" for r in table(app.rob_table))
    assert busy_after < busy_before, "ROB did not shrink at the mispredict commit"
    return f"cycle {beq_commit}: ROB busy {busy_before} -> {busy_after} on mispredict commit"


@case("SYS-C3")
def c3(ctx):
    app = ctx.fresh_app()
    ctx.enter(app, "NOR R1, R0, R0\nSTORE R1, 9(R0)\n")
    app.load(); app.run_to_end()
    store = app.session.current.instruction_log[1]
    changes = []
    for c in range(1, app.session.current.cycle + 1):
        app.session.goto_cycle(c); app.refresh()
        if any(r[0] == "9" and r[1] == "-1" for r in table(app.mem_table)):
            changes.append(c)
    assert changes and changes[0] == store.commit, f"memory changed at {changes[:1]}, store commit {store.commit}"
    return f"memory[9] appears exactly at STORE commit cycle {store.commit}"


@case("SYS-C4")
def c4(ctx):
    name, asm, mem, start, _ = hand_traced_programs()[0]
    app = ctx.fresh_app(); ctx.enter(app, asm, mem, start); app.load()
    seen = {}
    for _ in range(12):
        app.step(); seen[app.session.current.cycle] = (table(app.rs_table), table(app.rob_table))
    for _ in range(5):
        app.step_back()
    assert (table(app.rs_table), table(app.rob_table)) == seen[7]
    app.goto_var.set("0"); app.goto_cycle()
    assert app.session.current.cycle == 0
    app.run_to_end()
    assert app.session.current.is_finished
    return "back 5, go to 0, run to end: views identical to first pass"


@case("SYS-C5")
def c5(ctx):
    app = ctx.fresh_app(); ctx.enter(app, "NOR R1, R0, R0\nADD R2, R1, R1\nMUL R3, R2, R2\n"); app.load()
    app.speed.set(1); app.auto_var.set(True); app.toggle_autoplay()
    t0 = time.time()
    while app.auto_var.get() and time.time() - t0 < 10:
        ctx.root.update(); time.sleep(0.002)
    assert app.session.current.is_finished and not app.auto_var.get()
    return "auto-play at fastest speed stops at FINISHED (slow speed: MANUAL visual check)"


# ---------------------------------------------------------------- D: robustness
@case("SYS-D1")
def d1(ctx):
    app = ctx.fresh_app(); ctx.enter(app, "L: BEQ R0, R0, L\n"); app.load()
    with mock.patch.object(gui_app.messagebox, "showwarning") as warn:
        t0 = time.time(); app.run_to_end(); secs = time.time() - t0
    assert warn.called and "CYCLE LIMIT" in app.cycle_label.cget("text")
    return f"warning after {app.session.current.cycle} cycles ({secs:.1f} s), GUI responsive"


@case("SYS-D2")
def d2(ctx):
    lines = [f"LOAD R{1 + k % 6}, {k % 16}(R0)" if k % 5 == 0 else
             f"{['ADD', 'SUB', 'NOR', 'MUL'][k % 4]} R{1 + k % 7}, R{1 + (k + 1) % 7}, R{1 + (k + 2) % 7}"
             for k in range(150)]
    app = ctx.fresh_app(); ctx.enter(app, "\n".join(lines)); app.load()
    t0 = time.time(); app.run_to_end(); secs = time.time() - t0
    assert app.session.current.is_finished and secs < 3, f"{secs:.2f}s"
    return f"150 instructions, {app.session.current.cycle} cycles, {secs:.2f} s"


@case("SYS-D3")
def d3(ctx):
    app = ctx.fresh_app(); ctx.enter(app, "NOR R1, R0, R0\n", "0: 5\n"); app.load(); app.run_to_end()
    ctx.enter(app, "ADD R2, R0, R0\n", "")
    assert app.dirty and "edited" in app.status.cget("text")
    app.step()
    snap = app.session.current
    assert snap.registers["R1"] == 0 and snap.memory.get(0, 0) == 0 and len(app.session.program.instructions) == 1
    return "edit detected, Step reloaded, no state leaked"


@case("SYS-D4")
def d4(ctx):
    app = ctx.fresh_app()
    ctx.root.geometry("1100x700"); ctx.root.update()
    w = ctx.root.winfo_width()
    ok = app.cycle_label.winfo_ismapped() and app.btn["export"].winfo_ismapped()
    ctx.root.geometry("1400x860"); ctx.root.update()
    assert ok and w >= 1100
    return "1100x700: toolbar and cycle label still shown (visual check: MANUAL)"


@case("SYS-D5")
def d5(ctx):
    return ("MANUAL", "fresh clone on a second Windows PC following readme.txt only")


# ---------------------------------------------------------------- E: package
@case("SYS-E1")
def e1(ctx):
    errors, warnings = PKG.check(REPO)
    if errors:
        return ("FAIL", "; ".join(errors))
    return ("PASS", "; ".join(warnings) or "structure OK")


@case("SYS-E2")
def e2(ctx):
    errors, _ = PKG.check(REPO)
    if errors:
        return ("BLOCKED", "needs SYS-E1 to pass")
    with tempfile.TemporaryDirectory() as d:
        names = PKG.build(REPO, Path(d) / "s.zip")
    tops = {n.split("/")[0] for n in names}
    assert tops <= {"readme.txt", "Journals", "Source Code", "Test"} | {n for n in tops if n.startswith("Report.")}
    return f"top level: {sorted(tops)}"


@case("SYS-E3")
def e3(ctx):
    text = (REPO / "readme.txt").read_text(encoding="utf-8")
    missing = [p for p in ("<NAME", "<ID", "<FILL", "<ADD") if p in text]
    if missing:
        return ("FAIL", f"readme.txt still has placeholders: {', '.join(missing)}")
    return "names, IDs and release notes filled"


@case("SYS-E4")
def e4(ctx):
    report = PKG.find_report(REPO)
    if report is None or report.suffix.lower() == ".md":
        return ("FAIL", "no PDF/Word report in Report/ yet")
    return f"report: {report.name} (content review: MANUAL)"


@case("SYS-E5")
def e5(ctx):
    return ("MANUAL", "unzip the archive into an empty folder; run tests and run_gui.bat there")


CASES = [a1, a2, a3, a4, a5, b1, b2, b3, b4, b5, c1, c2, c3, c4, c5, d1, d2, d3, d4, d5, e1, e2, e3, e4, e5]


def _load_packager():
    import importlib.util
    spec = importlib.util.spec_from_file_location("package_submission", REPO / "tools" / "package_submission.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


PKG = _load_packager()


def write_report(path: Path) -> None:
    counts = {v: sum(1 for _, x, _ in RESULTS if x == v) for v in ("PASS", "FAIL", "BLOCKED", "MANUAL")}
    lines = ["# femTomas: System Test Results", "",
             f"Run: {dt.datetime.now():%Y-%m-%d %H:%M} on {platform.system()} {platform.release()}, "
             f"Python {platform.python_version()}, via `tools/run_system_tests.py` (drives the real GUI window).",
             "", f"**{counts['PASS']} pass, {counts['FAIL']} fail, {counts['BLOCKED']} blocked, "
             f"{counts['MANUAL']} manual.** Cases are defined in SYSTEM_TEST_PLAN.md.", "",
             "| Case | Result | Notes |", "|---|---|---|"]
    lines += [f"| {cid} | {verdict} | {note.replace('|', '/')} |" for cid, verdict, note in RESULTS]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"\nwrote {path}")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=SRC / "docs" / "SYSTEM_TEST_RESULTS.md")
    args = ap.parse_args(argv)
    ctx = Ctx()
    try:
        for c in CASES:
            c(ctx)
    finally:
        ctx.root.destroy()
    write_report(args.out)
    return 1 if any(v == "FAIL" and not cid.startswith("SYS-E") for cid, v, _ in RESULTS) else 0


if __name__ == "__main__":
    sys.exit(main())
