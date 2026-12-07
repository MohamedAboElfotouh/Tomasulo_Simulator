"""INTEGRATION tests: GUI widgets -> gui_model -> parser -> engine -> snapshot -> tables.

These drive the real Tk window (typing into the editors, invoking buttons) and check
that every table shows exactly what the engine's SimulatorSnapshot contains.
Skipped automatically when no display is available.
"""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import gui_model as gm
from engine import TomasuloEngine
from gui_test_fixtures import ALL_NINE_ASM, ALL_NINE_MEM, LOOP_ASM, LOOP_MEM, tk_root_or_skip
from parser import load_program_from_text


def tree_rows(table) -> list[tuple[str, ...]]:
    tv = table.tree
    return [tuple(str(v) for v in tv.item(i, "values")) for i in tv.get_children()]


def tree_tags(table) -> list[tuple[str, ...]]:
    return [tuple(table.tree.item(i, "tags")) for i in table.tree.get_children()]


class GuiTestCase(unittest.TestCase):
    def setUp(self):
        self.root = tk_root_or_skip(self)
        import gui_app
        self.gui_app = gui_app
        self.app = gui_app.SimulatorApp(self.root)

    def enter(self, asm, mem="", start="0"):
        self.gui_app._set_text(self.app.asm_text, asm)
        self.gui_app._set_text(self.app.mem_text, mem)
        self.app.start_var.set(start)
        self.root.update()                       # deliver <<Modified>> events like a real user


class TestWidgetsShowEngineState(GuiTestCase):
    def test_every_table_matches_engine_snapshot_each_cycle(self):
        self.enter(ALL_NINE_ASM, ALL_NINE_MEM, "0")
        self.app.btn["load"].invoke()
        ref = TomasuloEngine()
        ref.load_program(load_program_from_text(ALL_NINE_ASM, 0, ALL_NINE_MEM))
        while self.app.session.can_step_forward:
            self.app.btn["step"].invoke()
            snap = ref.step()
            with self.subTest(cycle=snap.cycle):
                self.assertEqual(tree_rows(self.app.rs_table), gm.rs_rows(snap))
                self.assertEqual(tree_rows(self.app.rob_table), gm.rob_rows(snap))
                self.assertEqual(tree_rows(self.app.reg_table), gm.register_rows(snap))
                self.assertEqual(tree_rows(self.app.timing_table), gm.timing_rows(snap))
                self.assertIn(f"Cycle {snap.cycle} ", self.app.cycle_label.cget("text"))
        final = self.app.session.current
        for name, value in gm.metrics_items(final):
            self.assertEqual(self.app.metric_labels[name].cget("text"), value)
        self.assertIn("FINISHED", self.app.cycle_label.cget("text"))
        self.assertTrue(self.app.btn["step"].instate(["disabled"]))

    def test_run_to_end_then_back_restores_old_cycle(self):
        self.enter(LOOP_ASM, LOOP_MEM)
        self.app.load()
        self.app.btn["step"].invoke(); self.app.btn["step"].invoke()
        cycle2 = tree_rows(self.app.rob_table)
        self.app.btn["run"].invoke()
        self.assertTrue(self.app.session.current.is_finished)
        self.assertEqual(self.app.notebook.index("current"), 1)       # jumps to Results tab
        self.app.goto_var.set("2")
        self.app.goto_cycle()
        self.assertEqual(tree_rows(self.app.rob_table), cycle2)
        self.app.btn["back"].invoke()
        self.assertTrue(self.app.cycle_label.cget("text").startswith("Cycle 1 "))

    def test_highlighting_changed_head_flushed(self):
        self.enter(ALL_NINE_ASM, ALL_NINE_MEM)
        self.app.load()
        self.app.step()
        self.assertIn("changed", tree_tags(self.app.rob_table)[0])
        self.assertIn("head", tree_tags(self.app.rob_table)[0])
        self.assertIn("idle", tree_tags(self.app.rs_table)[-1])       # MUL1 free at cycle 1
        self.app.run_to_end()
        statuses = [r[8] for r in tree_rows(self.app.timing_table)]
        tags = tree_tags(self.app.timing_table)
        for status, tag in zip(statuses, tags):
            self.assertEqual(status == gm.STATUS_FLUSHED, "flushed" in tag)
        self.assertIn(gm.STATUS_FLUSHED, statuses)

    def test_memory_view_and_listing(self):
        self.enter("STORE R0, 0(R0)\nLOAD R1, 1(R0)\n", "0: 5\n1: 7\n", "20")
        self.app.load()
        self.assertEqual(tree_rows(self.app.listing_table)[0], ("->", "20", "STORE R0, 0(R0)"))
        self.app.run_to_end()
        self.assertEqual(tree_rows(self.app.mem_table), [("0", "0", "0x0000"), ("1", "7", "0x0007")])


class TestInputHandling(GuiTestCase):
    def test_parse_error_highlights_line_and_keeps_app_usable(self):
        self.enter("ADD R1, R0, R0\nLOAD R2, 40(R0)\n")
        self.assertFalse(self.app.load())
        self.assertIn("line 2", self.app.error_label.cget("text"))
        self.assertEqual(self.app.asm_text.tag_ranges("error")[0].string, "2.0")
        self.enter("ADD R1, R0, R0\n")
        self.assertTrue(self.app.load())
        self.assertEqual(self.app.error_label.cget("text"), "")

    def test_memory_and_start_errors(self):
        self.enter("ADD R1, R0, R0\n", "5 = 3\n")
        self.assertFalse(self.app.load())
        self.assertIn("Memory line 1", self.app.error_label.cget("text"))
        self.enter("ADD R1, R0, R0\n", "", "x1")
        self.assertFalse(self.app.load())
        self.assertIn("Start", self.app.error_label.cget("text"))

    def test_editing_marks_dirty_and_step_reloads(self):
        self.enter("NOR R1, R0, R0\n")
        self.app.load()
        self.assertFalse(self.app.dirty)                 # programmatic load is not an edit
        self.app.asm_text.insert("end", "ADD R2, R1, R1\n")
        self.root.update()
        self.assertTrue(self.app.dirty)
        self.assertIn("edited", self.app.status.cget("text"))
        self.app.step()                                  # applies the edit first
        self.assertFalse(self.app.dirty)
        self.assertEqual(len(self.app.session.program.instructions), 2)
        self.app.start_var.set("5")
        self.assertTrue(self.app.dirty)
        self.app.start_var.set("0")                      # back to the loaded value
        self.assertFalse(self.app.dirty)

    def test_open_files_examples_and_export(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "loop.asm").write_text(LOOP_ASM, encoding="utf-8")
            (d / "loop_mem.txt").write_text(LOOP_MEM, encoding="utf-8")
            self.app.open_example(d / "loop.asm")
            self.assertTrue(self.app.session.loaded)
            self.assertEqual(self.app.mem_text.get("1.0", "end-1c"), LOOP_MEM)
            self.app.run_to_end()
            out = d / "results.txt"
            self.app.export_results(str(out))
            self.assertEqual(out.read_text(encoding="utf-8"), gm.results_report(self.app.session.current))
            self.assertEqual(self.gui_app._companion_memory_file(d / "loop.asm"), d / "loop_mem.txt")
            (d / "sub.asm").write_text("; start: 100\nNOR R1, R0, R0\n", encoding="utf-8")
            self.app.open_example(d / "sub.asm")
            self.assertEqual(self.app.start_var.get(), "100")
            self.assertEqual(self.app.session.program.instructions[0].pc, 100)
            self.assertTrue(self.gui_app._is_memory_file(d / "loop_mem.txt"))

    def test_infinite_loop_warns_instead_of_freezing(self):
        self.app.session.max_cycles = 120
        self.enter("L: BEQ R0, R0, L\n")
        with mock.patch.object(self.gui_app.messagebox, "showwarning") as warn:
            self.app.run_to_end()
        warn.assert_called_once()
        self.assertIn("CYCLE LIMIT", self.app.cycle_label.cget("text"))
        self.assertTrue(self.app.btn["step"].instate(["disabled"]))

    def test_autoplay_runs_to_completion_and_stops(self):
        self.enter("NOR R1, R0, R0\nADD R2, R1, R1\n")
        self.app.load()
        self.app.speed.set(1)
        self.app.auto_var.set(True)
        self.app.toggle_autoplay()
        for _ in range(200):
            if not self.app.auto_var.get():
                break
            self.root.after(5)
            self.root.update()
        self.assertTrue(self.app.session.current.is_finished)
        self.assertFalse(self.app.auto_var.get())

    def test_keyboard_shortcuts(self):
        self.enter("MUL R1, R0, R0\n")
        self.app.load()
        self.root.deiconify()                    # key events need a focused, visible window
        self.root.focus_force()
        self.root.update()
        self.root.event_generate("<F10>", when="now")
        self.assertEqual(self.app.session.current.cycle, 1)
        self.root.event_generate("<F9>", when="now")
        self.assertEqual(self.app.session.current.cycle, 0)
        self.root.event_generate("<F5>", when="now")
        self.assertTrue(self.app.session.current.is_finished)


if __name__ == "__main__":
    unittest.main()
