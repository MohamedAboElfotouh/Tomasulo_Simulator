import unittest

from engine import TomasuloEngine
from models import Instruction, Program


class TestTomasuloEngineEdgeCases(unittest.TestCase):
    """Standalone unit tests for core TomasuloEngine edge cases."""

    def test_back_to_back_branches_flush_younger_branch(self) -> None:
        """An older mispredicted BEQ must flush a younger BEQ without counting it in branch metrics."""
        prog = Program(
            start_address=0,
            instructions=[
                Instruction(pc=0, opcode="BEQ", raw_text="BEQ R0, R0, 2", rA=0, rB=0, imm=2),
                Instruction(pc=1, opcode="BEQ", raw_text="BEQ R0, R0, 5", rA=0, rB=0, imm=5),
                Instruction(pc=2, opcode="ADD", raw_text="ADD R1, R0, R0", rA=1, rB=0, rC=0),
                Instruction(pc=3, opcode="LOAD", raw_text="LOAD R2, 0(R0)", rA=2, rB=0, imm=0),
            ],
            initial_memory={0: 42},
        )
        engine = TomasuloEngine()
        engine.load_program(prog)
        snap = engine.run_all()

        self.assertTrue(snap.is_finished)
        self.assertEqual(snap.registers["R2"], 42)
        self.assertEqual(snap.metrics.total_branches, 1)
        self.assertEqual(snap.metrics.mispredictions, 1)
        self.assertAlmostEqual(snap.metrics.misprediction_pct, 100.0, places=2)
        self.assertEqual(snap.metrics.completed_instructions, 2)

    def test_speculative_call_flushed_by_older_beq_clears_jump_stall(self) -> None:
        """A speculative CALL flushed by an older BEQ must reset _stall_issue_for_jump and R1 status."""
        prog = Program(
            start_address=0,
            instructions=[
                Instruction(pc=0, opcode="BEQ", raw_text="BEQ R0, R0, 2", rA=0, rB=0, imm=2),
                Instruction(pc=1, opcode="CALL", raw_text="CALL 10", imm=10),
                Instruction(pc=2, opcode="ADD", raw_text="ADD R3, R0, R0", rA=3, rB=0, rC=0),
                Instruction(pc=3, opcode="LOAD", raw_text="LOAD R4, 0(R0)", rA=4, rB=0, imm=0),
            ],
            initial_memory={0: 99},
        )
        engine = TomasuloEngine()
        engine.load_program(prog)
        snap = engine.run_all()

        self.assertTrue(snap.is_finished)
        self.assertEqual(snap.registers["R1"], 0)
        self.assertEqual(snap.registers["R4"], 99)
        self.assertIsNone(snap.register_status["R1"])
        self.assertEqual(snap.metrics.completed_instructions, 2)

    def test_rs_structural_stall_on_single_mul_unit(self) -> None:
        """A second MUL must stall at Issue until the first MUL frees MUL1 in its Write cycle."""
        prog = Program(
            start_address=0,
            instructions=[
                Instruction(pc=0, opcode="LOAD", raw_text="LOAD R1, 0(R0)", rA=1, rB=0, imm=0),
                Instruction(pc=1, opcode="MUL", raw_text="MUL R2, R1, R1", rA=2, rB=1, rC=1),
                Instruction(pc=2, opcode="MUL", raw_text="MUL R3, R1, R1", rA=3, rB=1, rC=1),
            ],
            initial_memory={0: 5},
        )
        engine = TomasuloEngine()
        engine.load_program(prog)
        snap = engine.run_all()

        self.assertTrue(snap.is_finished)
        self.assertEqual(snap.registers["R2"], 25)
        self.assertEqual(snap.registers["R3"], 25)

        mul1, mul2 = snap.instruction_log[1], snap.instruction_log[2]
        assert mul1.write is not None and mul2.issue is not None
        self.assertGreaterEqual(mul2.issue, mul1.write)

    def test_rob_full_stall_with_more_than_8_instructions(self) -> None:
        """The 9th instruction must stall at Issue until the 12-cycle MUL at ROB head commits."""
        prog = Program(
            start_address=0,
            instructions=[
                Instruction(pc=0, opcode="MUL", raw_text="MUL R1, R0, R0", rA=1, rB=0, rC=0),
                Instruction(pc=1, opcode="ADD", raw_text="ADD R2, R0, R0", rA=2, rB=0, rC=0),
                Instruction(pc=2, opcode="SUB", raw_text="SUB R3, R0, R0", rA=3, rB=0, rC=0),
                Instruction(pc=3, opcode="NOR", raw_text="NOR R4, R0, R0", rA=4, rB=0, rC=0),
                Instruction(pc=4, opcode="LOAD", raw_text="LOAD R5, 0(R0)", rA=5, rB=0, imm=0),
                Instruction(pc=5, opcode="LOAD", raw_text="LOAD R6, 0(R0)", rA=6, rB=0, imm=0),
                Instruction(pc=6, opcode="ADD", raw_text="ADD R2, R0, R0", rA=2, rB=0, rC=0),
                Instruction(pc=7, opcode="SUB", raw_text="SUB R3, R0, R0", rA=3, rB=0, rC=0),
                Instruction(pc=8, opcode="NOR", raw_text="NOR R4, R0, R0", rA=4, rB=0, rC=0),
                Instruction(pc=9, opcode="ADD", raw_text="ADD R7, R0, R0", rA=7, rB=0, rC=0),
            ],
            initial_memory={0: 7},
        )
        engine = TomasuloEngine()
        engine.load_program(prog)
        snap = engine.run_all()

        self.assertTrue(snap.is_finished)
        self.assertEqual(snap.metrics.completed_instructions, 10)

        mul_row = snap.instruction_log[0]
        ninth_row = snap.instruction_log[8]
        assert mul_row.commit is not None and ninth_row.issue is not None
        self.assertEqual(ninth_row.issue, mul_row.commit)

    def test_non_conflicting_load_bypasses_older_store_waiting_on_data(self) -> None:
        """A younger LOAD to address 5 must proceed once an older STORE resolves its address to 2."""
        prog = Program(
            start_address=0,
            instructions=[
                Instruction(pc=0, opcode="MUL", raw_text="MUL R1, R0, R0", rA=1, rB=0, rC=0),
                Instruction(pc=1, opcode="STORE", raw_text="STORE R1, 2(R0)", rA=1, rB=0, imm=2),
                Instruction(pc=2, opcode="LOAD", raw_text="LOAD R2, 5(R0)", rA=2, rB=0, imm=5),
            ],
            initial_memory={5: 77},
        )
        engine = TomasuloEngine()
        engine.load_program(prog)
        snap = engine.run_all()

        self.assertTrue(snap.is_finished)
        self.assertEqual(snap.registers["R2"], 77)

        store_row = snap.instruction_log[1]
        load_row = snap.instruction_log[2]
        assert load_row.write is not None and store_row.write is not None
        self.assertLess(load_row.write, store_row.write)

    def test_signed_16bit_wraparound_nor_and_negative_beq(self) -> None:
        """Verify 16-bit ADD overflow, SUB underflow, NOR bitwise inversion, and negative BEQ."""
        prog = Program(
            start_address=0,
            instructions=[
                Instruction(pc=0, opcode="LOAD", raw_text="LOAD R1, 0(R0)", rA=1, rB=0, imm=0),
                Instruction(pc=1, opcode="LOAD", raw_text="LOAD R2, 1(R0)", rA=2, rB=0, imm=1),
                Instruction(pc=2, opcode="LOAD", raw_text="LOAD R3, 2(R0)", rA=3, rB=0, imm=2),
                Instruction(pc=3, opcode="ADD", raw_text="ADD R4, R1, R2", rA=4, rB=1, rC=2),
                Instruction(pc=4, opcode="SUB", raw_text="SUB R5, R3, R2", rA=5, rB=3, rC=2),
                Instruction(pc=5, opcode="NOR", raw_text="NOR R6, R0, R0", rA=6, rB=0, rC=0),
                Instruction(pc=6, opcode="BEQ", raw_text="BEQ R4, R3, 1", rA=4, rB=3, imm=1),
                Instruction(pc=7, opcode="ADD", raw_text="ADD R7, R2, R2", rA=7, rB=2, rC=2),
                Instruction(pc=8, opcode="ADD", raw_text="ADD R7, R2, R0", rA=7, rB=2, rC=0),
            ],
            initial_memory={0: 32767, 1: 1, 2: -32768},
        )
        engine = TomasuloEngine()
        engine.load_program(prog)
        snap = engine.run_all()

        self.assertTrue(snap.is_finished)
        self.assertEqual(snap.registers["R4"], -32768)
        self.assertEqual(snap.registers["R5"], 32767)
        self.assertEqual(snap.registers["R6"], -1)
        self.assertEqual(snap.registers["R7"], 1)
        self.assertEqual(snap.metrics.mispredictions, 1)

    def test_infinite_loop_guard_and_reset(self) -> None:
        """run_all(max_cycles=50) must stop cleanly on infinite loops, and reset() must restore Cycle 0."""
        prog = Program(
            start_address=0,
            instructions=[
                Instruction(pc=0, opcode="BEQ", raw_text="BEQ R0, R0, -1", rA=0, rB=0, imm=-1),
            ],
        )
        engine = TomasuloEngine()
        engine.load_program(prog)
        snap = engine.run_all(max_cycles=50)

        self.assertFalse(snap.is_finished)
        self.assertEqual(snap.cycle, 50)

        reset_snap = engine.reset()
        self.assertEqual(reset_snap.cycle, 0)
        self.assertEqual(reset_snap.pc, 0)
        self.assertEqual(reset_snap.metrics.total_cycles, 0)
        self.assertEqual(reset_snap.metrics.completed_instructions, 0)
        self.assertTrue(all(not entry.busy for entry in reset_snap.rob))


if __name__ == "__main__":
    unittest.main()