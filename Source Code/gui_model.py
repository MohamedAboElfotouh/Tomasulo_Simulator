"""GUI view-model for the femTomas educational simulator (Bonus 2).

Pure Python: no tkinter here, so everything the GUI shows is unit-testable.
Talks to the rest of the system ONLY through public contracts:
  * parser.parse_assembly / parser.parse_memory_text  (input)
  * engine.TomasuloEngine via the SimulatorAPI methods (control)
  * models.SimulatorSnapshot                           (output)
"""
from __future__ import annotations

import copy
from dataclasses import dataclass, field
from typing import Optional

from engine import TomasuloEngine
from models import InstructionTiming, Program, SimulatorSnapshot
from parser import ParseError, parse_assembly, parse_memory_text

DEFAULT_MAX_CYCLES = 10_000

RS_COLUMNS = ("Name", "Busy", "Op", "Vj", "Vk", "Qj", "Qk", "A", "ROB #", "Cycles left")
ROB_COLUMNS = ("Entry", "Busy", "Instruction", "State", "Dest", "Value", "Ready")
REG_COLUMNS = ("Reg", "Value", "Qi (ROB #)")
MEM_COLUMNS = ("Address", "Value", "Hex")
TIMING_COLUMNS = ("#", "PC", "Instruction", "Issue", "Exec start", "Exec end", "Write", "Commit", "Status")
LISTING_COLUMNS = ("", "PC", "Instruction")

STATUS_COMMITTED = "Committed"
STATUS_FLUSHED = "Flushed"
STATUS_IN_FLIGHT = "In flight"


class InputError(Exception):
    """User input problem, with the pane ('program' / 'memory' / 'start') and 1-based line."""

    def __init__(self, pane: str, message: str, line: Optional[int] = None) -> None:
        self.pane = pane
        self.line = line
        self.message = message
        where = f"{pane.capitalize()} line {line}: " if line else f"{pane.capitalize()}: "
        super().__init__(where + message)


# ==========================================
# Formatting helpers (snapshot -> table rows)
# ==========================================

def fmt(value) -> str:
    """Display a possibly-missing value: None -> blank cell."""
    return "" if value is None else str(value)


def fmt_tag(rob_id: Optional[int]) -> str:
    return "" if rob_id is None else f"#{rob_id}"


def fmt_hex(value: int) -> str:
    return f"0x{value & 0xFFFF:04X}"


def active_inst_ids(snap: SimulatorSnapshot) -> set[int]:
    return {e.inst_id for e in snap.rob if e.busy and e.inst_id is not None}


def instruction_status(t: InstructionTiming, snap: SimulatorSnapshot) -> str:
    """Committed / Flushed / In flight. A row with no commit cycle that is no longer
    in the ROB was squashed by a branch misprediction."""
    if t.commit is not None:
        return STATUS_COMMITTED
    if t.inst_id in active_inst_ids(snap):
        return STATUS_IN_FLIGHT
    return STATUS_FLUSHED


def rob_head_id(snap: SimulatorSnapshot) -> Optional[int]:
    """ROB head = busy entry holding the oldest instruction (smallest dynamic id)."""
    busy = [e for e in snap.rob if e.busy and e.inst_id is not None]
    return min(busy, key=lambda e: e.inst_id).entry_id if busy else None


def rs_rows(snap: SimulatorSnapshot) -> list[tuple[str, ...]]:
    rows = []
    for rs in snap.reservation_stations:
        if not rs.busy:
            rows.append((rs.name, "No", "", "", "", "", "", "", "", ""))
            continue
        rows.append((rs.name, "Yes", fmt(rs.op), fmt(rs.vj), fmt(rs.vk), fmt_tag(rs.qj),
                     fmt_tag(rs.qk), fmt(rs.address), fmt_tag(rs.rob_id), str(rs.remaining_cycles)))
    return rows


def rob_rows(snap: SimulatorSnapshot) -> list[tuple[str, ...]]:
    text_by_id = {t.inst_id: t.raw_text for t in snap.instruction_log}
    head = rob_head_id(snap)
    rows = []
    for e in snap.rob:
        label = f"{e.entry_id} (head)" if e.entry_id == head else str(e.entry_id)
        if not e.busy:
            rows.append((label, "No", "", "", "", "", ""))
            continue
        rows.append((label, "Yes", text_by_id.get(e.inst_id, fmt(e.opcode)), e.state,
                     fmt(e.dest), fmt(e.value), "Yes" if e.ready else "No"))
    return rows


def register_rows(snap: SimulatorSnapshot) -> list[tuple[str, ...]]:
    return [(reg, str(val), fmt_tag(snap.register_status.get(reg)))
            for reg, val in snap.registers.items()]


def memory_rows(snap: SimulatorSnapshot, watched: set[int] = frozenset()) -> list[tuple[str, ...]]:
    """Non-zero memory (from the snapshot) plus watched addresses (e.g. the initial data,
    even after it becomes 0), sorted by address."""
    addrs = sorted(set(snap.memory) | set(watched))
    return [(str(a), str(snap.memory.get(a, 0)), fmt_hex(snap.memory.get(a, 0))) for a in addrs]


def timing_rows(snap: SimulatorSnapshot) -> list[tuple[str, ...]]:
    return [(str(k), str(t.pc), t.raw_text, fmt(t.issue), fmt(t.exec_start), fmt(t.exec_end),
             fmt(t.write), fmt(t.commit), instruction_status(t, snap))
            for k, t in enumerate(snap.instruction_log, start=1)]


def listing_rows(program: Optional[Program], snap: SimulatorSnapshot) -> list[tuple[str, ...]]:
    """Static program listing with a marker on the next instruction to issue."""
    if program is None:
        return []
    return [("->" if (ins.pc == snap.pc and not snap.is_finished) else "", str(ins.pc), ins.raw_text)
            for ins in program.instructions]


METRIC_NAMES = ("Total cycles", "Instructions committed", "IPC", "Conditional branches",
                "Mispredictions", "Misprediction %", "Instructions flushed")


def metrics_items(snap: SimulatorSnapshot) -> list[tuple[str, str]]:
    m = snap.metrics
    pct = f"{m.misprediction_pct:.2f} %" if m.total_branches else "n/a (no branches)"
    flushed = sum(1 for t in snap.instruction_log if instruction_status(t, snap) == STATUS_FLUSHED)
    values = (str(m.total_cycles), str(m.completed_instructions), f"{m.ipc:.4f}",
              str(m.total_branches), str(m.mispredictions), pct, str(flushed))
    return list(zip(METRIC_NAMES, values))


def changed_row_indexes(prev: list[tuple], cur: list[tuple]) -> set[int]:
    """Rows whose contents differ from the previous cycle (for highlighting)."""
    return {i for i, row in enumerate(cur) if i >= len(prev) or prev[i] != row}


def results_report(snap: SimulatorSnapshot, title: str = "femTomas simulation results") -> str:
    """Plain-text results (timing table + metrics) for export / the report."""
    widths = [4, 6, 26, 6, 11, 9, 6, 7, 10]
    line = lambda cells: "".join(str(c).ljust(w) for c, w in zip(cells, widths)).rstrip()
    out = [title, "=" * len(title), "", line(TIMING_COLUMNS), line(["-" * (w - 1) for w in widths])]
    out += [line(r) for r in timing_rows(snap)]
    out.append("")
    out += [f"{k:<24}: {v}" for k, v in metrics_items(snap)]
    if not snap.is_finished:
        out += ["", "NOTE: simulation stopped before the program finished."]
    return "\n".join(out) + "\n"


# ==========================================
# Session: engine control + cycle history
# ==========================================

@dataclass
class Session:
    """Owns one engine run and its full per-cycle history (so the user can step back)."""
    engine: TomasuloEngine = field(default_factory=TomasuloEngine)
    program: Optional[Program] = None
    history: list[SimulatorSnapshot] = field(default_factory=list)
    index: int = 0
    max_cycles: int = DEFAULT_MAX_CYCLES

    # ----- input -----
    def load(self, asm_text: str, mem_text: str = "", start_text: str = "0") -> SimulatorSnapshot:
        start = parse_start_address(start_text)
        try:
            memory = parse_memory_text(mem_text) if mem_text.strip() else {}
        except ParseError as exc:
            raise InputError("memory", exc.message, exc.line_num) from exc
        try:
            program = parse_assembly(asm_text, start_address=start, initial_memory=memory)
        except ParseError as exc:
            raise InputError("program", exc.message, exc.line_num) from exc
        except ValueError as exc:
            raise InputError("program", str(exc)) from exc
        if not program.instructions:
            raise InputError("program", "no instructions found.")
        self.program = program
        self._start_history(self.engine.load_program(program))
        return self.current

    @property
    def loaded(self) -> bool:
        return self.program is not None

    @property
    def watched_addresses(self) -> set[int]:
        return set(self.program.initial_memory) if self.program else set()

    # ----- navigation -----
    @property
    def current(self) -> SimulatorSnapshot:
        return self.history[self.index]

    @property
    def previous(self) -> Optional[SimulatorSnapshot]:
        return self.history[self.index - 1] if self.index > 0 else None

    @property
    def can_step_back(self) -> bool:
        return self.loaded and self.index > 0

    @property
    def can_step_forward(self) -> bool:
        if not self.loaded:
            return False
        last = self.history[-1]
        return self.index < len(self.history) - 1 or (not last.is_finished and last.cycle < self.max_cycles)

    @property
    def hit_cycle_limit(self) -> bool:
        return self.loaded and not self.current.is_finished and self.current.cycle >= self.max_cycles

    def step(self) -> SimulatorSnapshot:
        self._require_loaded()
        if self.index < len(self.history) - 1:          # replay already-simulated cycle
            self.index += 1
        elif not self.current.is_finished and self.current.cycle < self.max_cycles:
            self.history.append(copy.deepcopy(self.engine.step()))
            self.index += 1
        return self.current

    def step_back(self) -> SimulatorSnapshot:
        self._require_loaded()
        if self.index > 0:
            self.index -= 1
        return self.current

    def run_to_end(self) -> SimulatorSnapshot:
        self._require_loaded()
        self.index = len(self.history) - 1
        while not self.current.is_finished and self.current.cycle < self.max_cycles:
            self.step()
        return self.current

    def goto_cycle(self, cycle: int) -> SimulatorSnapshot:
        self._require_loaded()
        cycle = max(0, cycle)
        while len(self.history) - 1 < cycle and self.can_step_forward:
            self.index = len(self.history) - 1
            self.step()
        self.index = min(cycle, len(self.history) - 1)
        return self.current

    def reset(self) -> SimulatorSnapshot:
        self._require_loaded()
        self._start_history(self.engine.reset())
        return self.current

    # ----- internals -----
    def _start_history(self, snap: SimulatorSnapshot) -> None:
        # Deep copies: the engine reuses timing objects between cycles, and a history
        # entry must keep showing exactly what that cycle looked like.
        self.history = [copy.deepcopy(snap)]
        self.index = 0

    def _require_loaded(self) -> None:
        if not self.loaded:
            raise InputError("program", "load a program first.")


def parse_start_address(text: str) -> int:
    text = (text or "").strip() or "0"
    try:
        value = int(text, 0)
    except ValueError as exc:
        raise InputError("start", f"'{text}' is not a number (use e.g. 0, 100 or 0x40).") from exc
    if not 0 <= value <= 0xFFFF:
        raise InputError("start", f"{value} is outside 0..65535.")
    return value
