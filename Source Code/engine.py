from typing import Optional
from models import (
    Instruction,
    InstructionTiming,
    MetricsSnapshot,
    Program,
    SimulatorSnapshot,
)
from hardware import (
    OPCODE_TO_UNIT,
    UNIT_EXEC_LATENCY,
    Memory,
    RegisterFile,
    RegisterStatusTable,
    ReorderBuffer,
    ReservationStation,
    add16,
    compute_branch_target,
    compute_effective_address,
    create_reservation_stations,
    mul16,
    nor16,
    sub16,
    to_u16,
    validate_call_imm
)


class TomasuloEngine:
    """Single-issue speculative Tomasulo simulator implementing SimulatorAPI."""

    def __init__(self) -> None:
        self.reg_file = RegisterFile()
        self.reg_status = RegisterStatusTable()
        self.memory = Memory()
        self.rob = ReorderBuffer(size=8)
        self.reservation_stations: list[ReservationStation] = create_reservation_stations()

        self.program: Optional[Program] = None
        self.inst_map: dict[int, Instruction] = {}
        self.cycle: int = 0
        self.pc: int = 0
        self.next_inst_id: int = 1

        self.instruction_log: list[InstructionTiming] = []
        self._timing_by_id: dict[int, InstructionTiming] = {}

        # Metrics & control flags
        self.completed_instructions: int = 0
        self.total_branches: int = 0
        self.mispredictions: int = 0
        self._stall_issue_for_jump: bool = False
        self._flushed_this_cycle: bool = False

    # ==========================================
    # CONTROL API (SimulatorAPI)
    # ==========================================

    def load_program(self, program: Program) -> SimulatorSnapshot:
        self.program = program
        self.inst_map = {to_u16(inst.pc): inst for inst in program.instructions}
        return self.reset()

    def reset(self) -> SimulatorSnapshot:
        self.reg_file.reset()
        self.reg_status.reset()
        self.memory.reset()
        self.rob.reset()
        for rs in self.reservation_stations:
            rs.clear()

        self.cycle = 0
        self.next_inst_id = 1
        self.instruction_log.clear()
        self._timing_by_id.clear()
        self.completed_instructions = 0
        self.total_branches = 0
        self.mispredictions = 0
        self._stall_issue_for_jump = False
        self._flushed_this_cycle = False

        if self.program is not None:
            self.pc = to_u16(self.program.start_address)
            self.memory.load_initial(self.program.initial_memory)
        else:
            self.pc = 0

        return self.get_snapshot()

    def is_finished(self) -> bool:
        if self.program is None:
            return True
        return (self.pc not in self.inst_map) and self.rob.is_empty()

    def step(self) -> SimulatorSnapshot:
        if self.is_finished():
            return self.get_snapshot()

        self.cycle += 1
        self._flushed_this_cycle = False

        # Run in reverse pipeline order to prevent multi-stage advancement in 1 cycle
        self._stage_commit()
        woken_rs = self._stage_write()
        self._stage_execute(woken_rs)
        self._stage_issue()

        return self.get_snapshot()

    def run_all(self, max_cycles: int = 10000) -> SimulatorSnapshot:
        steps = 0
        while not self.is_finished() and steps < max_cycles:
            self.step()
            steps += 1
        return self.get_snapshot()

    def get_snapshot(self) -> SimulatorSnapshot:
        ipc = (self.completed_instructions / self.cycle) if self.cycle > 0 else 0.0
        mispred_pct = (
            (self.mispredictions / self.total_branches) * 100.0
            if self.total_branches > 0
            else 0.0
        )

        metrics = MetricsSnapshot(
            total_cycles=self.cycle,
            completed_instructions=self.completed_instructions,
            ipc=round(ipc, 4),
            total_branches=self.total_branches,
            mispredictions=self.mispredictions,
            misprediction_pct=round(mispred_pct, 2),
        )

        return SimulatorSnapshot(
            cycle=self.cycle,
            pc=self.pc,
            is_finished=self.is_finished(),
            reservation_stations=[rs.to_snapshot() for rs in self.reservation_stations],
            rob=self.rob.to_snapshots(),
            register_status=self.reg_status.to_dict(),
            registers=self.reg_file.to_dict(),
            memory=self.memory.to_dict(),
            instruction_log=list(self.instruction_log),
            metrics=metrics,
        )

    # ==========================================
    # STAGE 4: COMMIT (Head of ROB)
    # ==========================================

    def _stage_commit(self) -> None:
        head = self.rob.head_entry()
        if head is None or not head.ready:
            return

        head.state = "Commit"
        head.commit_cycles_left -= 1
        if head.commit_cycles_left > 0:
            return  # STORE takes 2 cycles to write to memory

        # Perform architectural state update
        if head.opcode == "STORE":
            assert head.dest_addr is not None and head.value is not None
            self.memory.write(head.dest_addr, head.value)

        elif head.opcode == "BEQ":
            self.total_branches += 1
            if head.branch_taken:
                self.mispredictions += 1
                self._flush_after_rob(head.entry_id)
                assert head.branch_target is not None
                self.pc = head.branch_target
                self._stall_issue_for_jump = False
                self._flushed_this_cycle = True

        elif head.opcode == "CALL":
            assert head.value is not None and head.branch_target is not None
            self.reg_file.write(1, head.value)  # R1 <- PC + 1
            self.reg_status.clear_if_matches(1, head.entry_id)
            self.pc = head.branch_target
            self._stall_issue_for_jump = False

        elif head.opcode == "RET":
            assert head.branch_target is not None
            self.pc = head.branch_target
            self._stall_issue_for_jump = False

        else:
            # LOAD, ADD, SUB, NOR, MUL
            if head.dest_reg is not None and head.value is not None:
                self.reg_file.write(head.dest_reg, head.value)
                self.reg_status.clear_if_matches(head.dest_reg, head.entry_id)

        if head.inst_id is not None:
            self._timing_by_id[head.inst_id].commit = self.cycle
        self.completed_instructions += 1
        self.rob.pop_head()

    def _flush_after_rob(self, rob_id: int) -> None:
        flushed_ids = self.rob.flush_after(rob_id)
        for rs in self.reservation_stations:
            if rs.busy and rs.rob_id in flushed_ids:
                rs.clear()

        # Rebuild Register Status Table from remaining ROB entries
        self.reg_status.reset()
        for entry in self.rob.active_entries_in_order():
            if entry.entry_id != rob_id and entry.dest_reg is not None:
                self.reg_status.set(entry.dest_reg, entry.entry_id)

    # ==========================================
    # STAGE 3: WRITE (Common Data Bus)
    # ==========================================

    def _stage_write(self) -> set[str]:
        """Handle STORE write-to-ROB (no CDB needed) and broadcast 1 non-STORE result on the CDB."""
        # 1. STORE writes Vk to ROB once address calc is done AND Vk is ready (qk is None)
        for rs in self.reservation_stations:
            if rs.busy and rs.op == "STORE" and rs.exec_finished and rs.qk is None:
                assert rs.rob_id is not None
                rob_entry = self.rob.get(rs.rob_id)
                rob_entry.dest_addr = rs.address
                rob_entry.value = rs.vk
                rob_entry.state = "Write"
                rob_entry.ready = True
                if rs.inst_id is not None:
                    self._timing_by_id[rs.inst_id].write = self.cycle
                rs.clear()

        # 2. Pick 1 finished non-STORE RS to broadcast on the CDB (oldest ROB entry wins ties)
        woken_rs: set[str] = set()
        rs = self._pick_oldest_finished_rs()
        if rs is None:
            return woken_rs

        assert rs.rob_id is not None
        rob_entry = self.rob.get(rs.rob_id)
        rob_entry.state = "Write"
        rob_entry.ready = True

        if rs.op == "BEQ":
            rob_entry.branch_taken = bool(rs.result)
            rob_entry.branch_target = rs.address
        elif rs.op == "CALL":
            rob_entry.value = rs.result
            rob_entry.branch_target = rs.address
            woken_rs = self._broadcast_cdb(rs.rob_id, rs.result)
        elif rs.op == "RET":
            rob_entry.branch_target = rs.address
        else:
            rob_entry.value = rs.result
            woken_rs = self._broadcast_cdb(rs.rob_id, rs.result)

        if rs.inst_id is not None:
            self._timing_by_id[rs.inst_id].write = self.cycle
        rs.clear()
        return woken_rs

    def _pick_oldest_finished_rs(self) -> Optional[ReservationStation]:
        rob_order = {
            entry.entry_id: idx
            for idx, entry in enumerate(self.rob.active_entries_in_order())
        }
        finished = [
            rs for rs in self.reservation_stations
            if rs.busy and rs.exec_finished and rs.op != "STORE"
        ]
        if not finished:
            return None
        return min(finished, key=lambda rs: rob_order.get(rs.rob_id or 0, 999))
    
    def _broadcast_cdb(self, rob_id: int, value: Optional[int]) -> set[str]:
        woken: set[str] = set()
        for rs in self.reservation_stations:
            if not rs.busy:
                continue
            updated = False
            if rs.qj == rob_id:
                rs.vj = value
                rs.qj = None
                updated = True
            if rs.qk == rob_id:
                rs.vk = value
                rs.qk = None
                updated = True
            if updated:
                woken.add(rs.name)
        return woken

    # ==========================================
    # STAGE 2: EXECUTE
    # ==========================================

    def _stage_execute(self, woken_this_cycle: set[str]) -> None:
        for rs in self.reservation_stations:
            if not rs.is_ready_to_execute() or rs.name in woken_this_cycle:
                continue

            # LOAD memory ordering: stall before memory read (last 2 cycles) if an older STORE conflicts
            if rs.op == "LOAD" and rs.remaining_cycles == 2:
                assert rs.rob_id is not None and rs.address is not None
                if self._has_older_conflicting_store(rs.rob_id, rs.address):
                    continue

            if not rs.exec_started:
                rs.exec_started = True
                if rs.inst_id is not None:
                    self._timing_by_id[rs.inst_id].exec_start = self.cycle
                if rs.rob_id is not None:
                    self.rob.get(rs.rob_id).state = "Execute"

            rs.remaining_cycles -= 1

            # LOAD finishes address calculation after its first 2 cycles
            if rs.op == "LOAD" and rs.remaining_cycles == 2:
                assert rs.vj is not None and rs.imm is not None
                rs.address = compute_effective_address(rs.vj, rs.imm)

            if rs.remaining_cycles == 0:
                self._finish_execution(rs)

    def _has_older_conflicting_store(self, load_rob_id: int, target_addr: int) -> bool:
        for entry in self.rob.active_entries_in_order():
            if entry.entry_id == load_rob_id:
                break
            if entry.opcode == "STORE":
                if entry.dest_addr is None or entry.dest_addr == target_addr:
                    return True
        return False

    def _finish_execution(self, rs: ReservationStation) -> None:
        if rs.op == "LOAD":
            assert rs.address is not None
            rs.result = self.memory.read(rs.address)
        elif rs.op == "STORE":
            assert rs.vj is not None and rs.imm is not None and rs.rob_id is not None
            rs.address = compute_effective_address(rs.vj, rs.imm)
            self.rob.get(rs.rob_id).dest_addr = rs.address  # Immediately visible to younger LOADs
        elif rs.op == "BEQ":
            assert rs.vj is not None and rs.vk is not None and rs.pc is not None and rs.imm is not None
            rs.result = 1 if rs.vj == rs.vk else 0
            rs.address = compute_branch_target(rs.pc, rs.imm)
        elif rs.op == "CALL":
            assert rs.pc is not None and rs.imm is not None
            offset = validate_call_imm(rs.imm)
            rs.result = to_u16(rs.pc + 1)             # Value stored in R1
            rs.address = to_u16(rs.pc + 1 + offset)   # PC-relative jump target
        elif rs.op == "RET":
            assert rs.vj is not None
            rs.address = to_u16(rs.vj)                # Jump target from R1
        elif rs.op == "ADD":
            assert rs.vj is not None and rs.vk is not None
            rs.result = add16(rs.vj, rs.vk)
        elif rs.op == "SUB":
            assert rs.vj is not None and rs.vk is not None
            rs.result = sub16(rs.vj, rs.vk)
        elif rs.op == "NOR":
            assert rs.vj is not None and rs.vk is not None
            rs.result = nor16(rs.vj, rs.vk)
        elif rs.op == "MUL":
            assert rs.vj is not None and rs.vk is not None
            rs.result = mul16(rs.vj, rs.vk)

        rs.exec_finished = True
        if rs.inst_id is not None:
            self._timing_by_id[rs.inst_id].exec_end = self.cycle

    # ==========================================
    # STAGE 1: ISSUE (Single-Issue)
    # ==========================================

    def _stage_issue(self) -> None:
        if self._flushed_this_cycle or self._stall_issue_for_jump:
            return

        inst = self.inst_map.get(self.pc)
        if inst is None or self.rob.is_full():
            return

        unit_type = OPCODE_TO_UNIT[inst.opcode]
        rs = self._find_free_rs(unit_type)
        if rs is None:
            return

        inst_id = self.next_inst_id
        self.next_inst_id += 1

        rob_entry = self.rob.allocate(
            inst_id=inst_id,
            pc=inst.pc,
            opcode=inst.opcode,
            dest_reg=inst.rA,
        )

        # Populate RS fields
        rs.busy = True
        rs.op = inst.opcode
        rs.pc = inst.pc
        rs.imm = inst.imm
        rs.rob_id = rob_entry.entry_id
        rs.inst_id = inst_id
        rs.remaining_cycles = UNIT_EXEC_LATENCY[unit_type]

        # Read source operands BEFORE updating Register Status Table (avoids self-dependency)
        if inst.opcode == "LOAD":
            assert inst.rB is not None
            rs.vj, rs.qj = self._read_operand(inst.rB)
        elif inst.opcode == "STORE":
            assert inst.rB is not None and inst.rA is not None
            rs.vj, rs.qj = self._read_operand(inst.rB)  # Base register
            rs.vk, rs.qk = self._read_operand(inst.rA)  # Value to store
        elif inst.opcode == "BEQ":
            assert inst.rA is not None and inst.rB is not None
            rs.vj, rs.qj = self._read_operand(inst.rA)
            rs.vk, rs.qk = self._read_operand(inst.rB)
        elif inst.opcode == "RET":
            rs.vj, rs.qj = self._read_operand(1)        # Return address in R1
        elif inst.opcode in {"ADD", "SUB", "NOR", "MUL"}:
            assert inst.rB is not None and inst.rC is not None
            rs.vj, rs.qj = self._read_operand(inst.rB)
            rs.vk, rs.qk = self._read_operand(inst.rC)

        # Update Register Status Table for destination register
        if rob_entry.dest_reg is not None:
            self.reg_status.set(rob_entry.dest_reg, rob_entry.entry_id)

        # Log timing entry
        timing = InstructionTiming(
            inst_id=inst_id,
            pc=inst.pc,
            raw_text=inst.raw_text,
            issue=self.cycle,
        )
        self.instruction_log.append(timing)
        self._timing_by_id[inst_id] = timing

        # Advance PC (always-not-taken); stall if unconditional jump
        if inst.opcode in {"CALL", "RET"}:
            self._stall_issue_for_jump = True
        else:
            self.pc = to_u16(self.pc + 1)

    def _find_free_rs(self, unit_type: str) -> Optional[ReservationStation]:
        for rs in self.reservation_stations:
            if rs.unit_type == unit_type and not rs.busy:
                return rs
        return None

    def _read_operand(self, reg: int) -> tuple[Optional[int], Optional[int]]:
        """Return (value, None) if ready, or (None, producer_rob_id) if pending."""
        if reg == 0:
            return 0, None
        rob_id = self.reg_status.get(reg)
        if rob_id is None:
            return self.reg_file.read(reg), None
        rob_entry = self.rob.get(rob_id)
        if rob_entry.ready:
            return rob_entry.value, None
        return None, rob_id