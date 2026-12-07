"""UNIT tests for gui_model.py (formatters + Session). No display needed."""
import unittest

import gui_model as gm
from gui_test_fixtures import ALL_NINE_ASM, ALL_NINE_MEM, LOOP_ASM, LOOP_MEM, STRAIGHT_ASM


def loaded(asm=ALL_NINE_ASM, mem=ALL_NINE_MEM, start="0") -> gm.Session:
    s = gm.Session()
    s.load(asm, mem, start)
    return s


class TestFormatting(unittest.TestCase):
    def test_small_formatters(self):
        self.assertEqual(gm.fmt(None), "")
        self.assertEqual(gm.fmt(0), "0")
        self.assertEqual(gm.fmt_tag(3), "#3")
        self.assertEqual(gm.fmt_tag(None), "")
        self.assertEqual(gm.fmt_hex(-1), "0xFFFF")
        self.assertEqual(gm.fmt_hex(10), "0x000A")

    def test_table_shapes_match_column_headers(self):
        s = loaded()
        for _ in range(7):
            s.step()
        snap = s.current
        checks = [(gm.rs_rows(snap), gm.RS_COLUMNS, 10), (gm.rob_rows(snap), gm.ROB_COLUMNS, 8),
                  (gm.register_rows(snap), gm.REG_COLUMNS, 8)]
        for rows, cols, n in checks:
            self.assertEqual(len(rows), n)
            self.assertTrue(all(len(r) == len(cols) for r in rows))
        self.assertTrue(all(len(r) == len(gm.TIMING_COLUMNS) for r in gm.timing_rows(snap)))
        self.assertTrue(all(len(r) == len(gm.MEM_COLUMNS) for r in gm.memory_rows(snap)))

    def test_rs_rows_show_tags_and_idle_stations(self):
        s = loaded("LOAD R1, 0(R0)\nADD R2, R1, R1\n", "0: 4")
        s.step(); s.step()                       # cycle 2: ADD waits on the LOAD's ROB entry
        rows = {r[0]: r for r in gm.rs_rows(s.current)}
        add = rows["ADD/SUB1"]
        self.assertEqual(add[1:3], ("Yes", "ADD"))
        self.assertEqual((add[5], add[6]), ("#1", "#1"))       # Qj, Qk
        self.assertEqual((add[3], add[4]), ("", ""))           # Vj, Vk unknown yet
        self.assertEqual(rows["MUL1"], ("MUL1", "No", "", "", "", "", "", "", "", ""))

    def test_rob_rows_show_instruction_text_and_head(self):
        s = loaded("MUL R1, R0, R0\nNOR R2, R0, R0\n")
        s.step(); s.step()
        rows = gm.rob_rows(s.current)
        self.assertEqual(rows[0][0], "1 (head)")
        self.assertEqual(rows[0][2], "MUL R1, R0, R0")
        self.assertEqual(rows[1][0], "2")
        self.assertEqual(rows[2][1], "No")
        self.assertIsNone(gm.rob_head_id(loaded().current))     # cycle 0: empty ROB

    def test_registers_show_value_and_pending_tag(self):
        s = loaded("LOAD R1, 0(R0)\n", "0: 9")
        s.step()
        self.assertEqual(gm.register_rows(s.current)[1], ("R1", "0", "#1"))
        s.run_to_end()
        self.assertEqual(gm.register_rows(s.current)[1], ("R1", "9", ""))
        self.assertEqual(gm.register_rows(s.current)[0], ("R0", "0", ""))

    def test_memory_rows_include_watched_initial_data(self):
        s = loaded("STORE R0, 0(R0)\nLOAD R1, 1(R0)\n", "0: 5\n1: 7")
        s.run_to_end()
        rows = gm.memory_rows(s.current, s.watched_addresses)
        # address 0 became 0 but is still shown because it was initial data
        self.assertEqual(rows, [("0", "0", "0x0000"), ("1", "7", "0x0007")])

    def test_timing_status_committed_flushed_in_flight(self):
        s = loaded()
        statuses_seen = set()
        while s.can_step_forward:
            s.step()
            statuses_seen |= {r[8] for r in gm.timing_rows(s.current)}
        self.assertEqual(statuses_seen, {gm.STATUS_COMMITTED, gm.STATUS_FLUSHED, gm.STATUS_IN_FLIGHT})
        final = {r[2].split(";")[0].strip(): r[8] for r in gm.timing_rows(s.current)}
        self.assertEqual(final["ADD   R7, R2, R3"], gm.STATUS_FLUSHED)

    def test_listing_marks_next_instruction(self):
        s = loaded(STRAIGHT_ASM, "", "40")
        self.assertEqual([r[0] for r in gm.listing_rows(s.program, s.current)], ["->", "", ""])
        self.assertEqual(gm.listing_rows(s.program, s.current)[0][1], "40")
        s.run_to_end()
        self.assertEqual({r[0] for r in gm.listing_rows(s.program, s.current)}, {""})
        self.assertEqual(gm.listing_rows(None, s.current), [])

    def test_metrics_items(self):
        s = loaded(STRAIGHT_ASM)
        s.run_to_end()
        m = dict(gm.metrics_items(s.current))
        self.assertEqual(list(m), list(gm.METRIC_NAMES))
        self.assertEqual(m["Misprediction %"], "n/a (no branches)")
        self.assertEqual(m["Instructions committed"], "3")
        s = loaded(); s.run_to_end()
        m = dict(gm.metrics_items(s.current))
        self.assertEqual(m["Misprediction %"], "100.00 %")
        self.assertNotEqual(m["Instructions flushed"], "0")

    def test_changed_row_indexes(self):
        self.assertEqual(gm.changed_row_indexes([(1,), (2,)], [(1,), (3,), (4,)]), {1, 2})
        self.assertEqual(gm.changed_row_indexes([], []), set())

    def test_results_report_text(self):
        s = loaded(); s.run_to_end()
        text = gm.results_report(s.current)
        for needle in ("Issue", "Commit", "IPC", "Total cycles", "Flushed", "MUL   R4, R2, R3"):
            self.assertIn(needle, text)
        self.assertNotIn("NOTE", text)


class TestSessionInput(unittest.TestCase):
    def test_errors_point_to_pane_and_line(self):
        cases = [
            (("ADD R1, R2, R3\nLOAD R1, 99(R0)\n", "", "0"), "program", 2),
            (("FOO R1\n", "", "0"), "program", 1),
            (("ADD R1, R2, R3\n", "0: 1\nbad line\n", "0"), "memory", 2),
            (("ADD R1, R2, R3\n", "", "abc"), "start", None),
            (("ADD R1, R2, R3\n", "", "70000"), "start", None),
            (("; only a comment\n", "", "0"), "program", None),
        ]
        for (asm, mem, start), pane, line in cases:
            with self.subTest(asm=asm, mem=mem, start=start):
                with self.assertRaises(gm.InputError) as cm:
                    gm.Session().load(asm, mem, start)
                self.assertEqual((cm.exception.pane, cm.exception.line), (pane, line))
                self.assertTrue(str(cm.exception))

    def test_start_address_hint_from_header_comment(self):
        self.assertEqual(gm.start_address_hint("; Program 3\n; start: 100\nLOAD R1, 0(R0)\n"), "100")
        self.assertEqual(gm.start_address_hint("// Start address = 0x40\nRET\n"), "0x40")
        self.assertIsNone(gm.start_address_hint("LOAD R1, 0(R0)\n"))
        self.assertIsNone(gm.start_address_hint("; restart: 9\n"))

    def test_start_address_formats(self):
        self.assertEqual(gm.parse_start_address(""), 0)
        self.assertEqual(gm.parse_start_address(" 100 "), 100)
        self.assertEqual(gm.parse_start_address("0x40"), 64)

    def test_failed_load_keeps_previous_program(self):
        s = loaded(STRAIGHT_ASM)
        with self.assertRaises(gm.InputError):
            s.load("BAD", "", "0")
        self.assertEqual(len(s.program.instructions), 3)

    def test_actions_before_load_raise_input_error(self):
        s = gm.Session()
        self.assertFalse(s.can_step_forward or s.can_step_back)
        for action in (s.step, s.step_back, s.run_to_end, s.reset):
            with self.assertRaises(gm.InputError):
                action()


class TestSessionNavigation(unittest.TestCase):
    def test_step_back_and_replay_do_not_resimulate(self):
        s = loaded()
        for _ in range(5):
            s.step()
        snap5 = s.current
        s.step_back(); s.step_back()
        self.assertEqual(s.current.cycle, 3)
        self.assertEqual(s.previous.cycle, 2)
        s.step(); s.step()
        self.assertEqual(gm.timing_rows(s.current), gm.timing_rows(snap5))   # replayed from history
        self.assertEqual(gm.rob_rows(s.current), gm.rob_rows(snap5))
        self.assertEqual(len(s.history), 6)                                # nothing re-simulated

    def test_history_is_frozen_per_cycle(self):
        # Regression: engine snapshots share timing objects across cycles; the
        # history must still show each cycle exactly as it was.
        s = loaded()
        s.step()
        rows_c1 = gm.timing_rows(s.current)
        s.run_to_end()
        s.goto_cycle(1)
        self.assertEqual(gm.timing_rows(s.current), rows_c1)
        self.assertEqual(rows_c1[0][3:8], ("1", "", "", "", ""))

    def test_run_to_end_equals_stepping(self):
        a, b = loaded(LOOP_ASM, LOOP_MEM), loaded(LOOP_ASM, LOOP_MEM)
        a.run_to_end()
        while b.can_step_forward:
            b.step()
        self.assertEqual(gm.timing_rows(a.current), gm.timing_rows(b.current))
        self.assertEqual(a.current.memory[5], 6)
        self.assertEqual([h.cycle for h in a.history], list(range(a.current.cycle + 1)))

    def test_run_to_end_from_rewound_position(self):
        s = loaded(); s.run_to_end()
        end = s.current.cycle
        s.goto_cycle(2)
        self.assertEqual(s.run_to_end().cycle, end)

    def test_goto_cycle_bounds(self):
        s = loaded()
        self.assertEqual(s.goto_cycle(4).cycle, 4)
        self.assertEqual(s.goto_cycle(-3).cycle, 0)
        last = s.goto_cycle(10_000).cycle
        self.assertTrue(s.current.is_finished)
        self.assertFalse(s.can_step_forward)
        self.assertEqual(s.step().cycle, last)           # stepping past the end is a no-op

    def test_reset(self):
        s = loaded(); s.run_to_end()
        s.reset()
        self.assertEqual((s.current.cycle, len(s.history), s.can_step_back), (0, 1, False))
        self.assertEqual(s.current.memory, {0: 6, 1: 3})

    def test_long_run_history_is_linear_in_time_and_memory(self):
        # Regression (system test SYS-D1): deep-copying the growing timing table every
        # cycle made a 10,000-cycle run take ~2 minutes. History now shares final rows.
        import time
        s = gm.Session()
        s.load("L: BEQ R0, R0, L\n")
        t0 = time.perf_counter()
        s.run_to_end()
        self.assertLess(time.perf_counter() - t0, 5.0)
        self.assertEqual(s.current.cycle, gm.DEFAULT_MAX_CYCLES)
        self.assertLess(max(len(f.tail) for f in s.history), 20)
        s.goto_cycle(37)
        self.assertEqual(len(gm.timing_rows(s.current)), len(s.current.instruction_log))
        self.assertTrue(all(int(r[3]) <= 37 for r in gm.timing_rows(s.current)))

    def test_cycle_limit_for_infinite_loop(self):
        s = gm.Session(max_cycles=150)
        s.load("L: BEQ R0, R0, L\n")
        s.run_to_end()
        self.assertTrue(s.hit_cycle_limit)
        self.assertEqual(s.current.cycle, 150)
        self.assertFalse(s.can_step_forward or s.current.is_finished)
        self.assertIn("NOTE", gm.results_report(s.current))


if __name__ == "__main__":
    unittest.main()
