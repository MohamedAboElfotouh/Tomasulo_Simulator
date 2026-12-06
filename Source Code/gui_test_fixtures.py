"""Programs and helpers shared by the GUI test suites (gui_model / gui_app / packaging)."""
import os
import unittest

# All 9 instructions, a CALL/RET, a mispredicted BEQ (flush) and a STORE.
ALL_NINE_ASM = """\
        LOAD  R2, 0(R0)
        LOAD  R3, 1(R0)
        CALL  F
        STORE R6, 2(R0)
        BEQ   R0, R0, END      ; taken -> misprediction
        ADD   R7, R2, R3       ; squashed
F:      MUL   R4, R2, R3
        SUB   R5, R2, R3
        NOR   R6, R4, R5
        RET
END:    ADD   R1, R0, R0
"""
ALL_NINE_MEM = "0: 6\n1: 3\n"

# Counted loop with a backward branch (3 iterations); mem[5] receives the sum 3+2+1.
LOOP_ASM = """\
        LOAD R1, 0(R0)      ; R1 = 3 (counter)
        LOAD R2, 1(R0)      ; R2 = 1 (step)
LOOP:   ADD  R3, R3, R1
        SUB  R1, R1, R2
        BEQ  R1, R0, DONE
        BEQ  R0, R0, LOOP
DONE:   STORE R3, 5(R0)
"""
LOOP_MEM = "0: 3\n1: 1\n"

STRAIGHT_ASM = "NOR R1, R0, R0\nADD R2, R1, R1\nSTORE R2, 4(R0)\n"

PROGRAMS = {
    "all_nine": (ALL_NINE_ASM, ALL_NINE_MEM, "0"),
    "loop": (LOOP_ASM, LOOP_MEM, "0"),
    "straight_start_40": (STRAIGHT_ASM, "", "40"),
}


def tk_root_or_skip(testcase: unittest.TestCase):
    """Create a Tk root, or skip the test when there is no display / no tkinter."""
    try:
        import tkinter as tk
        root = tk.Tk()
        root.withdraw()
    except Exception as exc:   # ImportError, TclError (no $DISPLAY)
        testcase.skipTest(f"no GUI available: {exc}")
    testcase.addCleanup(root.destroy)
    return root
