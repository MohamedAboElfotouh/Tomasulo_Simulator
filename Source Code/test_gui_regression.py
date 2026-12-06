"""REGRESSION tests for what the GUI displays.

Frozen in golden/gui_golden.json: for each fixture program, the exported results report
and every table at selected cycles. A change in the engine, the parser or the GUI
formatting that alters what a user would see fails here.

If a teammate INTENTIONALLY changes engine timing, re-check the new numbers by hand,
then regenerate:   python test_gui_regression.py --regen
"""
import json
import sys
import unittest
from pathlib import Path

import gui_model as gm
from gui_test_fixtures import PROGRAMS

GOLDEN = Path(__file__).with_name("golden") / "gui_golden.json"
SAMPLE_CYCLES = (1, 5, 10)


def capture(name: str) -> dict:
    asm, mem, start = PROGRAMS[name]
    s = gm.Session()
    s.load(asm, mem, start)
    s.run_to_end()
    out = {"report": gm.results_report(s.current), "cycles": {}}
    for c in SAMPLE_CYCLES:
        snap = s.goto_cycle(c)
        out["cycles"][str(snap.cycle)] = {
            "rs": gm.rs_rows(snap), "rob": gm.rob_rows(snap), "reg": gm.register_rows(snap),
            "mem": gm.memory_rows(snap, s.watched_addresses), "listing": gm.listing_rows(s.program, snap),
        }
    return json.loads(json.dumps(out))      # tuples -> lists, same as the stored file


def regenerate() -> None:
    GOLDEN.parent.mkdir(exist_ok=True)
    GOLDEN.write_text(json.dumps({n: capture(n) for n in PROGRAMS}, indent=1), encoding="utf-8")
    print(f"wrote {GOLDEN}")


class TestGuiGolden(unittest.TestCase):
    def test_displayed_output_unchanged(self):
        golden = json.loads(GOLDEN.read_text(encoding="utf-8"))
        self.assertEqual(set(golden), set(PROGRAMS))
        for name in PROGRAMS:
            with self.subTest(program=name):
                current = capture(name)
                self.assertEqual(current["report"], golden[name]["report"],
                                 "results changed; see module docstring")
                self.assertEqual(current["cycles"], golden[name]["cycles"])


if __name__ == "__main__":
    if "--regen" in sys.argv:
        regenerate()
    else:
        unittest.main()
