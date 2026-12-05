from dataclasses import dataclass
from typing import Optional

from models import ROBEntrySnapshot, RSEntrySnapshot

MASK_16 = 0xFFFF  # 16-bit mask for registers, PC, and memory values


def to_signed_16(value: int) -> int:
    """Convert any integer to a signed 16-bit integer (-32768 .. 32767). Use for registers and memory values."""
    value &= MASK_16  # Truncate to least significant 16 bits before checking sign bit
    if value & 0x8000:
        return value - 0x10000
    return value


def to_unsigned_16(value: int) -> int:
    """Convert any integer to an unsigned 16-bit integer (0 .. 65535). Use for PC and memory addresses."""
    return value & MASK_16



to_u16 = to_unsigned_16


# ==========================================
# ALU Operations (all return signed 16-bit)
# ==========================================

def add16(a: int, b: int) -> int:
    return to_signed_16(a + b)


def sub16(a: int, b: int) -> int:
    return to_signed_16(a - b)


def mul16(a: int, b: int) -> int:
    return to_signed_16(a * b)


def nor16(a: int, b: int) -> int:
    return to_signed_16(~(to_unsigned_16(a) | to_unsigned_16(b)))


# ==========================================
# Address & Offset Helpers
# ==========================================

def compute_effective_address(base: int, offset: int) -> int:
    """Compute effective address for LOAD/STORE instructions. Returns unsigned 16-bit address."""
    if not (-16 <= offset <= 15):
        raise ValueError(f"Offset {offset} out of range for signed 5-bit value.")
    return to_unsigned_16(base + offset)


def compute_branch_target(pc: int, offset: int) -> int:
    """Compute target address for BEQ instruction. Returns unsigned 16-bit address."""
    if not (-64 <= offset <= 63):
        raise ValueError(f"Offset {offset} out of range for signed 7-bit value.")
    return to_unsigned_16(pc + 1 + offset)


def validate_call_immediate(imm: int) -> int:
    """Validate immediate value for CALL instruction. Returns signed 7-bit value."""
    if not (-64 <= imm <= 63):
        raise ValueError(f"Immediate {imm} out of range for signed 7-bit value.")
    return imm


# Alias expected by engine.py
validate_call_imm = validate_call_immediate


# ==========================================
# REGISTER FILE & REGISTER STATUS TABLE
# ==========================================

class RegisterFile:
    """Represents the 8 general-purpose registers (R0-R7) and their values."""

    def __init__(self) -> None:
        self.registers: list[int] = [0] * 8  # R0-R7 initialized to 0

    def read(self, reg_num: int) -> int:
        if not (0 <= reg_num <= 7):
            raise ValueError(f"Register number {reg_num} out of range (0-7).")
        return self.registers[reg_num]

    def write(self, reg_num: int, value: int) -> None:
        if not (0 <= reg_num <= 7):
            raise ValueError(f"Register number {reg_num} out of range (0-7).")
        if reg_num == 0:
            return  # R0 is hardwired to 0 and cannot be modified
        self.registers[reg_num] = to_signed_16(value)

    def reset(self) -> None:
        self.registers = [0] * 8

    def to_dict(self) -> dict[str, int]:
        """Return a dictionary representation of the register file for display."""
        return {f"R{i}": self.registers[i] for i in range(8)}


class RegisterStatusTable:
    """Tracks the status of each register (which ROB entry will write to it)."""

    def __init__(self) -> None:
        self.status: list[Optional[int]] = [None] * 8  # None means register is free

    def set(self, reg_num: int, rob_id: Optional[int]) -> None:
        if not (0 <= reg_num <= 7):
            raise ValueError(f"Register number {reg_num} out of range (0-7).")
        if reg_num != 0:
            self.status[reg_num] = rob_id

    def get(self, reg_num: int) -> Optional[int]:
        if not (0 <= reg_num <= 7):
            raise ValueError(f"Register number {reg_num} out of range (0-7).")
        return None if reg_num == 0 else self.status[reg_num]

    def clear_if_matches(self, reg_num: int, rob_id: int) -> None:
        """Clear register status only if it still points to the committing ROB entry."""
        if not (0 <= reg_num <= 7):
            raise ValueError(f"Register number {reg_num} out of range (0-7).")
        if reg_num != 0 and self.status[reg_num] == rob_id:
            self.status[reg_num] = None

    # Backward-compatible aliases
    set_status = set
    get_status = get

    def reset(self) -> None:
        self.status = [None] * 8

    def to_dict(self) -> dict[str, Optional[int]]:
        """Return a dictionary representation of the register status table for display."""
        return {f"R{i}": self.status[i] for i in range(8)}


# ==========================================
# MEMORY (16-bit Word-Addressable, 128 KB)
# ==========================================

class Memory:
    """Represents a 128 KB memory, word-addressable (16-bit words)."""

    def __init__(self) -> None:
        self.memory: dict[int, int] = {}  # Only store non-zero values for efficiency

    def load_initial(self, initial_memory: dict[int, int]) -> None:
        """Load initial memory values. Keys are addresses (0-65535), values are signed 16-bit integers."""
        for address, value in initial_memory.items():
            if not (0 <= to_unsigned_16(address) < 65536):
                raise ValueError(f"Memory address {address} out of range (0-65535).")
            self.memory[to_unsigned_16(address)] = to_signed_16(value)

    def read(self, address: int) -> int:
        if not (0 <= to_unsigned_16(address) < 65536):
            raise ValueError(f"Memory address {address} out of range (0-65535).")
        return self.memory.get(to_unsigned_16(address), 0)

    def write(self, address: int, value: int) -> None:
        if not (0 <= to_unsigned_16(address) < 65536):
            raise ValueError(f"Memory address {address} out of range (0-65535).")
        self.memory[to_unsigned_16(address)] = to_signed_16(value)

    def reset(self) -> None:
        self.memory.clear()

    def to_dict(self) -> dict[int, int]:
        """Return a dictionary representation of the memory for display."""
        return {addr: val for addr, val in self.memory.items() if val != 0}


# ==========================================
# RESERVATION STATIONS
# ==========================================

OPCODE_TO_UNIT: dict[str, str] = {
    "ADD": "ADD/SUB",
    "SUB": "ADD/SUB",
    "MUL": "MUL",
    "NOR": "NOR",
    "LOAD": "LOAD",
    "STORE": "STORE",
    "BEQ": "BEQ",
    "CALL": "CALL/RET",
    "RET": "CALL/RET",
}

# Note: STORE takes 2 cycles in Execute (address) + 2 cycles in Commit (memory write).
# That's why the latency of STORE is set to 2 cycles in UNIT_EXEC_LATENCY,
# while LOAD is set to 4.
UNIT_EXEC_LATENCY: dict[str, int] = {
    "LOAD": 4,
    "STORE": 2,
    "BEQ": 1,
    "CALL/RET": 1,
    "ADD/SUB": 2,
    "NOR": 1,
    "MUL": 12,
}


@dataclass
class ReservationStation:
    name: str                      # e.g., "LOAD1", "ADD/SUB1", "MUL1"
    unit_type: str                 # e.g., "LOAD", "STORE", "BEQ"
    busy: bool = False
    op: Optional[str] = None
    vj: Optional[int] = None
    vk: Optional[int] = None
    qj: Optional[int] = None       # ROB entry ID producing Vj
    qk: Optional[int] = None       # ROB entry ID producing Vk
    imm: Optional[int] = None      # Signed 5-bit offset or 7-bit target/offset
    pc: Optional[int] = None
    address: Optional[int] = None  # Computed effective address for LOAD/STORE
    rob_id: Optional[int] = None
    inst_id: Optional[int] = None
    remaining_cycles: int = 0
    exec_started: bool = False
    exec_finished: bool = False
    result: Optional[int] = None

    def is_ready_to_execute(self) -> bool:
        """Check if the reservation station is ready to execute (both operands available, or only qj for STORE)."""
        if not self.busy or self.exec_finished:
            return False
        if self.unit_type == "STORE":
            return self.qj is None
        return self.qj is None and self.qk is None

    # Backward-compatible alias
    is_ready = is_ready_to_execute

    def clear(self) -> None:
        """Reset the reservation station to its initial state."""
        self.busy = False
        self.op = None
        self.vj = None
        self.vk = None
        self.qj = None
        self.qk = None
        self.imm = None
        self.pc = None
        self.address = None
        self.rob_id = None
        self.inst_id = None
        self.remaining_cycles = 0
        self.exec_started = False
        self.exec_finished = False
        self.result = None

    def to_snapshot(self) -> RSEntrySnapshot:
        """Convert the current state of the reservation station to a snapshot for output."""
        return RSEntrySnapshot(
            name=self.name,
            unit_type=self.unit_type,
            busy=self.busy,
            op=self.op,
            vj=self.vj,
            vk=self.vk,
            qj=self.qj,
            qk=self.qk,
            address=self.address,
            rob_id=self.rob_id,
            remaining_cycles=self.remaining_cycles,
        )


def create_reservation_stations() -> list[ReservationStation]:
    """Create the default list of reservation stations based on the ISA unit counts."""
    stations: list[ReservationStation] = []
    unit_counts: dict[str, int] = {
        "LOAD": 2,
        "STORE": 1,
        "BEQ": 2,
        "CALL/RET": 1,
        "ADD/SUB": 2,
        "NOR": 1,
        "MUL": 1,
    }

    for unit_type, count in unit_counts.items():
        for i in range(1, count + 1):
            rs_name = f"{unit_type}{i}"
            stations.append(ReservationStation(name=rs_name, unit_type=unit_type))
    return stations


# ==========================================
# REORDER BUFFER (8-Entry Circular Buffer)
# ==========================================

@dataclass
class ROBEntry:
    entry_id: int  # 1..8
    busy: bool = False
    inst_id: Optional[int] = None
    pc: Optional[int] = None
    opcode: Optional[str] = None
    dest_reg: Optional[int] = None        # Register index (0..7) for register-writing ops
    dest_addr: Optional[int] = None       # Memory address for STORE
    value: Optional[int] = None           # Result to write to reg or memory
    branch_taken: bool = False            # For BEQ
    branch_target: Optional[int] = None   # Target PC for BEQ/CALL/RET
    ready: bool = False
    state: str = ""
    commit_cycles_left: int = 1           # 2 for STORE, 1 for all other instructions

    def clear(self) -> None:
        self.busy = False
        self.inst_id = None
        self.pc = None
        self.opcode = None
        self.dest_reg = None
        self.dest_addr = None
        self.value = None
        self.branch_taken = False
        self.branch_target = None
        self.ready = False
        self.state = ""
        self.commit_cycles_left = 1

    def to_snapshot(self) -> ROBEntrySnapshot:
        dest_str: Optional[str] = None
        if self.dest_reg is not None:
            dest_str = f"R{self.dest_reg}"
        elif self.dest_addr is not None:
            dest_str = f"MEM[{self.dest_addr}]"

        return ROBEntrySnapshot(
            entry_id=self.entry_id,
            busy=self.busy,
            inst_id=self.inst_id,
            opcode=self.opcode,
            dest=dest_str,
            value=self.value,
            ready=self.ready,
            state=self.state,
        )


class ReorderBuffer:
    """8-entry circular Reorder Buffer (ROB)."""

    def __init__(self, size: int = 8) -> None:
        self.size = size
        self.entries: list[ROBEntry] = [ROBEntry(entry_id=i + 1) for i in range(size)]
        self.head: int = 0
        self.tail: int = 0
        self.count: int = 0

    def is_full(self) -> bool:
        return self.count == self.size

    def is_empty(self) -> bool:
        return self.count == 0

    def get(self, rob_id: int) -> ROBEntry:
        return self.entries[rob_id - 1]

    def head_entry(self) -> Optional[ROBEntry]:
        return None if self.is_empty() else self.entries[self.head]

    def allocate(self, inst_id: int, pc: int, opcode: str, dest_reg: Optional[int] = None) -> ROBEntry:
        if self.is_full():
            raise RuntimeError("ROB is full")

        # Enforce architectural destination rules regardless of parser fields
        if opcode == "CALL":
            resolved_dest: Optional[int] = 1  # CALL stores PC + 1 in R1
        elif opcode in {"STORE", "BEQ", "RET"}:
            resolved_dest = None
        else:
            resolved_dest = dest_reg

        entry = self.entries[self.tail]
        entry.clear()
        entry.busy = True
        entry.inst_id = inst_id
        entry.pc = pc
        entry.opcode = opcode
        entry.dest_reg = resolved_dest
        entry.state = "Issue"
        entry.commit_cycles_left = 2 if opcode == "STORE" else 1
        self.tail = (self.tail + 1) % self.size
        self.count += 1
        return entry

    def pop_head(self) -> ROBEntry:
        if self.is_empty():
            raise RuntimeError("ROB is empty")
        entry = self.entries[self.head]
        entry.clear()
        self.head = (self.head + 1) % self.size
        self.count -= 1
        return entry

    def active_entries_in_order(self) -> list[ROBEntry]:
        """Return busy ROB entries from oldest (head) to youngest."""
        return [self.entries[(self.head + i) % self.size] for i in range(self.count)]

    def flush_after(self, rob_id: int) -> set[int]:
        """Flush all entries younger than rob_id (used on branch misprediction).
        Returns the set of flushed ROB IDs so the engine can clear matching RS entries."""
        flushed_ids: set[int] = set()
        target_idx = rob_id - 1
        curr = (target_idx + 1) % self.size
        while curr != self.tail:
            flushed_ids.add(self.entries[curr].entry_id)
            self.entries[curr].clear()
            self.count -= 1
            curr = (curr + 1) % self.size
        self.tail = (target_idx + 1) % self.size
        return flushed_ids

    def reset(self) -> None:
        for entry in self.entries:
            entry.clear()
        self.head = 0
        self.tail = 0
        self.count = 0

    def to_snapshots(self) -> list[ROBEntrySnapshot]:
        return [entry.to_snapshot() for entry in self.entries]