from dataclasses import dataclass, field
from typing import Optional, Protocol


# ==========================================
# 1. INPUT CONTRACT (Member 2 -> Member 1)
# ==========================================

@dataclass
class Instruction:
    pc: int
    opcode: str                    # e.g., "LOAD", "STORE", "BEQ", "CALL", "RET", "ADD", "SUB", "NOR", "MUL"
    raw_text: str                  # Original assembly string for display
    rA: Optional[int] = None       # 0..7
    rB: Optional[int] = None       # 0..7
    rC: Optional[int] = None       # 0..7
    imm: Optional[int] = None      # Signed 5-bit offset or 7-bit target/offset


@dataclass
class Program:
    start_address: int
    instructions: list[Instruction]
    initial_memory: dict[int, int] = field(default_factory=dict)  # {address: 16-bit value}


# ==========================================
# 2. OUTPUT CONTRACT (Member 1 -> Member 3)
# ==========================================

@dataclass
class RSEntrySnapshot:
    name: str                      # e.g., "LOAD1", "ADD1", "MUL1"
    unit_type: str                 # e.g., "LOAD", "STORE", "BEQ", "CALL/RET", "ADD/SUB", "NOR", "MUL"
    busy: bool
    op: Optional[str] = None
    vj: Optional[int] = None
    vk: Optional[int] = None
    qj: Optional[int] = None       # ROB entry ID producing Vj
    qk: Optional[int] = None       # ROB entry ID producing Vk
    address: Optional[int] = None  # Computed effective address for LOAD/STORE
    rob_id: Optional[int] = None
    remaining_cycles: int = 0


@dataclass
class ROBEntrySnapshot:
    entry_id: int                  # 1..8
    busy: bool
    inst_id: Optional[int] = None
    opcode: Optional[str] = None
    dest: Optional[str] = None     # e.g., "R2", "MEM[10]", or None
    value: Optional[int] = None
    ready: bool = False
    state: str = ""                # e.g., "Issue", "Execute", "Write", "Commit"


@dataclass
class InstructionTiming:
    inst_id: int                   # Unique per dynamic execution (handles loops)
    pc: int
    raw_text: str
    issue: Optional[int] = None
    exec_start: Optional[int] = None
    exec_end: Optional[int] = None
    write: Optional[int] = None
    commit: Optional[int] = None


@dataclass
class MetricsSnapshot:
    total_cycles: int = 0
    completed_instructions: int = 0
    ipc: float = 0.0
    total_branches: int = 0
    mispredictions: int = 0
    misprediction_pct: float = 0.0


@dataclass
class SimulatorSnapshot:
    cycle: int
    pc: int
    is_finished: bool
    reservation_stations: list[RSEntrySnapshot]
    rob: list[ROBEntrySnapshot]
    register_status: dict[str, Optional[int]]  # {"R0": None, "R1": 3, ...}
    registers: dict[str, int]                  # {"R0": 0, "R1": 42, ...}
    memory: dict[int, int]                     # Relevant/non-zero {address: value}
    instruction_log: list[InstructionTiming]
    metrics: MetricsSnapshot


# ==========================================
# 3. CONTROL API (Member 3 -> Member 1)
# ==========================================

class SimulatorAPI(Protocol):
    def load_program(self, program: Program) -> SimulatorSnapshot:
        """Load a parsed program and initial memory, then return Cycle 0 state."""
        ...

    def step(self) -> SimulatorSnapshot:
        """Advance the simulation by exactly 1 clock cycle."""
        ...

    def run_all(self, max_cycles: int = 10000) -> SimulatorSnapshot:
        """Run until program completion (or max_cycles safety limit)."""
        ...

    def reset(self) -> SimulatorSnapshot:
        """Reset the currently loaded program back to Cycle 0."""
        ...

    def get_snapshot(self) -> SimulatorSnapshot:
        """Return the current state without advancing the clock."""
        ...