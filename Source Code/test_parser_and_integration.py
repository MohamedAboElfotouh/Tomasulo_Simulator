import io
import tempfile
import unittest
from pathlib import Path

from engine import TomasuloEngine
from parser import (
    ParseError,
    load_program_from_file,
    load_program_from_stream,
    load_program_from_text,
    parse_assembly,
    parse_memory_text,
)


# ==========================================
# SHARED TEST PROGRAMS (ALL 9 INSTRUCTIONS)
# ==========================================

TEST1_ASM = """\
; Test 1: OOO execution, WAR/WAW renaming, CDB tie-breaking, Load-after-Store stall
LOAD  R1, 0(R0)
LOAD  R2, 1(R0)
MUL   R3, R1, R2
SUB   R4, R1, R2
NOR   R1, R4, R0
ADD   R4, R2, R2
STORE R4, 2(R0)
LOAD  R5, 2(R0)
"""
TEST1_MEM = "0: 4\n1: 3\n"

TEST2_ASM = """\
# Test 2: 2-iteration loop with backward BEQ label & misprediction recovery
LOAD  R4, 10(R0)
LOAD  R5, 11(R0)
LOOP:
ADD   R3, R3, R5
ADD   R2, R2, R4
BEQ   R2, R4, LOOP
STORE R3, 12(R0)
"""
TEST2_MEM = "10: 1  # step/limit\n11: 5  // addend\n"

TEST3_ASM = """\
// Test 3: Non-zero start PC (100), CALL/RET subroutine, forward BEQ flush
LOAD  R2, 10(R0)
LOAD  R3, 11(R0)
CALL  COMPUTE
STORE R4, 12(R0)
BEQ   R0, R0, DONE
ADD   R7, R2, R3
COMPUTE:
SUB   R4, R2, R3
NOR   R5, R4, R0
RET
DONE:
ADD   R6, R4, R5
"""
TEST3_MEM = "10: 6\n11: 3\n"


class TestAssemblyParser(unittest.TestCase):
    """Unit tests for Bonus 5 (two-pass parser, offsets, labels, memory, and loaders)."""

    def test_all_nine_instructions_and_label_resolution(self) -> None:
        src = """
        START: LOAD r1, -16(r0)    # min signed 5-bit offset
               STORE R1, 15(R2)    ; max signed 5-bit offset
               BEQ r1, r2, END     // forward label
               CALL SUBR           # forward call
               ADD R3, R1, R2
               SUB R4, R3, R1
               NOR R5, R4, R0
               MUL R6, R5, R2
        SUBR:  RET
        END:
        """
        prog = parse_assembly(src, start_address=50)
        self.assertEqual(prog.start_address, 50)
        self.assertEqual(len(prog.instructions), 9)

        # Verify decoded fields & signed offsets
        self.assertEqual((prog.instructions[0].pc, prog.instructions[0].opcode, prog.instructions[0].rA, prog.instructions[0].rB, prog.instructions[0].imm), (50, "LOAD", 1, 0, -16))
        self.assertEqual((prog.instructions[1].pc, prog.instructions[1].opcode, prog.instructions[1].rA, prog.instructions[1].rB, prog.instructions[1].imm), (51, "STORE", 1, 2, 15))
        # BEQ at PC=52 -> END at PC=59 -> offset = 59 - 53 = +6
        self.assertEqual((prog.instructions[2].opcode, prog.instructions[2].imm), ("BEQ", 6))
        # CALL at PC=53 -> SUBR at PC=58 -> offset = 58 - 54 = +4
        self.assertEqual((prog.instructions[3].opcode, prog.instructions[3].imm), ("CALL", 4))
        self.assertEqual((prog.instructions[4].opcode, prog.instructions[4].rA, prog.instructions[4].rB, prog.instructions[4].rC), ("ADD", 3, 1, 2))
        self.assertEqual((prog.instructions[5].opcode, prog.instructions[5].rA, prog.instructions[5].rB, prog.instructions[5].rC), ("SUB", 4, 3, 1))
        self.assertEqual((prog.instructions[6].opcode, prog.instructions[6].rA, prog.instructions[6].rB, prog.instructions[6].rC), ("NOR", 5, 4, 0))
        self.assertEqual((prog.instructions[7].opcode, prog.instructions[7].rA, prog.instructions[7].rB, prog.instructions[7].rC), ("MUL", 6, 5, 2))
        self.assertEqual((prog.instructions[8].opcode, prog.instructions[8].rA, prog.instructions[8].imm), ("RET", None, None))

    def test_signed_offset_boundaries_and_errors(self) -> None:
        # Valid 7-bit numeric extremes
        prog = parse_assembly("BEQ R1, R2, -64\nCALL 63\n")
        self.assertEqual(prog.instructions[0].imm, -64)
        self.assertEqual(prog.instructions[1].imm, 63)

        # Out-of-range offsets & invalid syntax
        bad_cases = [
            "LOAD R1, 16(R0)",        # > +15 (5-bit)
            "STORE R1, -17(R0)",      # < -16 (5-bit)
            "BEQ R1, R2, 64",         # > +63 (7-bit)
            "CALL -65",               # < -64 (7-bit)
            "ADD R8, R1, R2",         # invalid register R8
            "BEQ R1, R2, MISSING",    # undefined label
            "L1:\nL1:\nRET",          # duplicate label
            "RET R1",                 # unexpected operand on RET
            "DIV R1, R2, R3",         # unsupported opcode
        ]
        for bad_src in bad_cases:
            with self.subTest(bad_src=bad_src):
                with self.assertRaises(ParseError):
                    parse_assembly(bad_src)

    def test_memory_parser_and_file_stream_loaders(self) -> None:
        mem = parse_memory_text("0: -10\n0x000A: 0xFFFC ; -4 in signed 16-bit\n")
        self.assertEqual(mem, {0: -10, 10: -4})

        with self.assertRaises(ParseError):
            parse_memory_text("10: 5\n10: 6\n")  # duplicate address
        with self.assertRaises(ParseError):
            parse_memory_text("65536: 1\n")      # address > 65535

        # File upload (.asm and .txt)
        with tempfile.TemporaryDirectory() as tmpdir:
            asm_path = Path(tmpdir) / "prog.asm"
            mem_path = Path(tmpdir) / "data.txt"
            bad_path = Path(tmpdir) / "prog.py"
            asm_path.write_text(TEST2_ASM, encoding="utf-8")
            mem_path.write_text(TEST2_MEM, encoding="utf-8")
            bad_path.write_text("RET\n", encoding="utf-8")

            loaded = load_program_from_file(asm_path, start_address=0, mem_path=mem_path)
            self.assertEqual(len(loaded.instructions), 6)
            self.assertEqual(loaded.initial_memory, {10: 1, 11: 5})

            with self.assertRaises(ValueError):
                load_program_from_file(bad_path)  # rejects non-.asm/.txt

        # Stream upload (GUI widget simulation)
        stream_prog = load_program_from_stream(
            io.StringIO(TEST1_ASM),
            start_address=0,
            mem_stream=io.StringIO(TEST1_MEM),
            filename="uploaded.txt",
        )
        self.assertEqual(len(stream_prog.instructions), 8)
        self.assertEqual(stream_prog.initial_memory, {0: 4, 1: 3})


class TestParserEngineIntegration(unittest.TestCase):
    """End-to-end integration tests verifying Parser -> TomasuloEngine against hand traces."""

    def _assert_timings(self, snapshot, expected_rows: list[tuple]) -> None:
        """Compare every dynamic instruction's (pc, issue, exec_start, exec_end, write, commit)."""
        actual_rows = [
            (t.pc, t.issue, t.exec_start, t.exec_end, t.write, t.commit)
            for t in snapshot.instruction_log
        ]
        self.assertEqual(actual_rows, expected_rows)

    def test_program1_alu_mem_hazards(self) -> None:
        prog = load_program_from_text(TEST1_ASM, start_address=0, mem_text=TEST1_MEM)
        engine = TomasuloEngine()
        engine.load_program(prog)
        snap = engine.run_all()

        self.assertTrue(snap.is_finished)
        self._assert_timings(snap, [
            (0, 1, 2, 5, 6, 7),
            (1, 2, 3, 6, 7, 8),
            (2, 3, 8, 19, 20, 21),
            (3, 4, 8, 9, 10, 22),
            (4, 5, 11, 11, 12, 23),
            (5, 6, 8, 9, 11, 24),
            (6, 7, 8, 9, 12, 26),
            (7, 8, 9, 27, 28, 29),
        ])
        self.assertEqual(snap.metrics.total_cycles, 29)
        self.assertEqual(snap.metrics.completed_instructions, 8)
        self.assertAlmostEqual(snap.metrics.ipc, 0.2759, places=4)
        self.assertEqual(snap.metrics.total_branches, 0)
        self.assertEqual(snap.registers["R1"], -2)
        self.assertEqual(snap.registers["R2"], 3)
        self.assertEqual(snap.registers["R3"], 12)
        self.assertEqual(snap.registers["R4"], 6)
        self.assertEqual(snap.registers["R5"], 6)
        self.assertEqual(snap.memory, {0: 4, 1: 3, 2: 6})

    def test_program2_loop_and_misprediction_flush(self) -> None:
        prog = load_program_from_text(TEST2_ASM, start_address=0, mem_text=TEST2_MEM)
        engine = TomasuloEngine()
        engine.load_program(prog)
        snap = engine.run_all()

        self.assertTrue(snap.is_finished)
        self._assert_timings(snap, [
            (0, 1, 2, 5, 6, 7),
            (1, 2, 3, 6, 7, 8),
            (2, 3, 8, 9, 10, 11),
            (3, 4, 7, 8, 9, 12),
            (4, 5, 10, 10, 11, 13),
            (5, 6, 7, 8, 11, None),       # Flushed speculative STORE
            (2, 14, 15, 16, 17, 18),
            (3, 15, 16, 17, 18, 19),
            (4, 16, 19, 19, 20, 21),
            (5, 17, 18, 19, 20, 23),
        ])
        self.assertEqual(snap.metrics.total_cycles, 23)
        self.assertEqual(snap.metrics.completed_instructions, 9)
        self.assertAlmostEqual(snap.metrics.ipc, 0.3913, places=4)
        self.assertEqual(snap.metrics.total_branches, 2)
        self.assertEqual(snap.metrics.mispredictions, 1)
        self.assertAlmostEqual(snap.metrics.misprediction_pct, 50.0, places=2)
        self.assertEqual(snap.registers["R2"], 2)
        self.assertEqual(snap.registers["R3"], 10)
        self.assertEqual(snap.memory[12], 10)

    def test_program3_call_ret_and_deep_flush(self) -> None:
        prog = load_program_from_text(TEST3_ASM, start_address=100, mem_text=TEST3_MEM)
        engine = TomasuloEngine()
        engine.load_program(prog)
        snap = engine.run_all()

        self.assertTrue(snap.is_finished)
        self._assert_timings(snap, [
            (100, 1, 2, 5, 6, 7),
            (101, 2, 3, 6, 7, 8),
            (102, 3, 4, 4, 5, 9),
            (106, 9, 10, 11, 12, 13),
            (107, 10, 13, 13, 14, 15),
            (108, 11, 12, 12, 13, 16),
            (103, 16, 17, 18, 19, 21),
            (104, 17, 18, 18, 19, 22),
            (105, 18, 19, 20, 21, None),   # Flushed ADD
            (106, 19, 20, 21, None, None), # Flushed SUB
            (107, 20, None, None, None, None),
            (108, 21, None, None, None, None),
            (109, 23, 24, 25, 26, 27),
        ])
        self.assertEqual(snap.metrics.total_cycles, 27)
        self.assertEqual(snap.metrics.completed_instructions, 9)
        self.assertAlmostEqual(snap.metrics.ipc, 0.3333, places=4)
        self.assertEqual(snap.metrics.total_branches, 1)
        self.assertEqual(snap.metrics.mispredictions, 1)
        self.assertAlmostEqual(snap.metrics.misprediction_pct, 100.0, places=2)
        self.assertEqual(snap.registers["R1"], 103)
        self.assertEqual(snap.registers["R4"], 3)
        self.assertEqual(snap.registers["R5"], -4)
        self.assertEqual(snap.registers["R6"], -1)
        self.assertEqual(snap.registers["R7"], 0)  # Flushed ADD never committed
        self.assertEqual(snap.memory[12], 3)

    def test_r0_immutability_and_16bit_mul_truncation(self) -> None:
        """Verify R0 stays 0 on writes and MUL keeps only least significant 16 bits."""
        src = """
        LOAD R1, 0(R0)
        LOAD R0, 0(R0)      ; must NOT overwrite R0
        MUL  R2, R1, R1     ; 300 * 300 = 90000 -> low 16 bits = 24464
        """
        prog = load_program_from_text(src, start_address=0, mem_text="0: 300\n")
        engine = TomasuloEngine()
        engine.load_program(prog)
        snap = engine.run_all()

        self.assertEqual(snap.registers["R0"], 0)
        self.assertEqual(snap.registers["R2"], 24464)


if __name__ == "__main__":
    unittest.main()