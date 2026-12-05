from __future__ import annotations

import re
from pathlib import Path
from typing import Optional, TextIO

from hardware import to_signed_16
from models import Instruction, Program


# ==========================================
# CONSTANTS & VALIDATION RULES
# ==========================================

VALID_OPCODES: frozenset[str] = frozenset({
    "LOAD", "STORE", "BEQ", "CALL", "RET", "ADD", "SUB", "NOR", "MUL",
})
R_TYPE_OPCODES: frozenset[str] = frozenset({"ADD", "SUB", "NOR", "MUL"})
MEM_OPCODES: frozenset[str] = frozenset({"LOAD", "STORE"})

ALLOWED_ASM_EXTENSIONS: frozenset[str] = frozenset({".asm", ".txt"})
ALLOWED_MEM_EXTENSIONS: frozenset[str] = frozenset({".txt", ".mem", ".dat"})

LABEL_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
REG_RE = re.compile(r"^[Rr](\d+)$")
MEM_OPERAND_RE = re.compile(r"^\s*([^()\s]+)\s*\(\s*([^()\s]+)\s*\)\s*$")
COMMENT_RE = re.compile(r"(?:#|;|//).*$")

MIN_IMM5, MAX_IMM5 = -16, 15          # Signed 5-bit offset (LOAD / STORE)
MIN_IMM7, MAX_IMM7 = -64, 63          # Signed 7-bit PC-relative offset (BEQ / CALL)
MIN_ADDR16, MAX_ADDR16 = 0, 65535     # 16-bit word-addressable memory (128 KB)
MIN_S16, MAX_U16 = -32768, 65535      # Accepted 16-bit signed or unsigned literal values


class ParseError(ValueError):
    """Raised when assembly source code or initial memory data is invalid."""

    def __init__(self, line_num: int, message: str) -> None:
        self.line_num = line_num
        self.message = message
        super().__init__(f"Line {line_num}: {message}")


# ==========================================
# LOW-LEVEL PARSING HELPERS
# ==========================================

def _strip_comment(line: str) -> str:
    """Remove trailing '#', ';', or '//' comments and trim outer whitespace."""
    return COMMENT_RE.sub("", line).strip()


def _parse_int(token: str, line_num: int, min_val: int, max_val: int, kind: str) -> int:
    """Parse a decimal or 0x-hex integer literal and enforce [min_val, max_val]."""
    try:
        value = int(token, 0)
    except ValueError as exc:
        raise ParseError(line_num, f"Invalid {kind} '{token}': expected an integer.") from exc
    if not (min_val <= value <= max_val):
        raise ParseError(
            line_num,
            f"{kind.capitalize()} {value} out of range [{min_val}, {max_val}].",
        )
    return value


def _try_parse_int(token: str) -> Optional[int]:
    """Return parsed integer if token is a numeric literal, otherwise None."""
    try:
        return int(token, 0)
    except ValueError:
        return None


def _parse_register(token: str, line_num: int) -> int:
    """Parse register token 'R0'..'R7' (case-insensitive) into integer 0..7."""
    match = REG_RE.match(token.strip())
    if not match:
        raise ParseError(line_num, f"Invalid register '{token}': expected R0..R7.")
    reg_num = int(match.group(1))
    if not (0 <= reg_num <= 7):
        raise ParseError(line_num, f"Register 'R{reg_num}' out of range: valid registers are R0..R7.")
    return reg_num


def _parse_mem_operand(token: str, line_num: int) -> tuple[int, int]:
    """Parse 'offset(rB)' into (signed_5bit_offset, base_reg_num)."""
    match = MEM_OPERAND_RE.match(token)
    if not match:
        raise ParseError(
            line_num,
            f"Invalid memory operand '{token}': expected format 'offset(rB)', e.g. '4(R1)'.",
        )
    offset_tok, reg_tok = match.group(1), match.group(2)
    offset = _parse_int(offset_tok, line_num, MIN_IMM5, MAX_IMM5, "5-bit signed offset")
    base_reg = _parse_register(reg_tok, line_num)
    return offset, base_reg


def _resolve_target_offset(
        token: str,
        current_pc: int,
        symbol_table: dict[str, int],
        line_num: int,
        opcode: str,
) -> int:
    """Resolve a label or numeric literal to a signed 7-bit PC-relative offset."""
    literal = _try_parse_int(token)
    if literal is not None:
        if not (MIN_IMM7 <= literal <= MAX_IMM7):
            raise ParseError(
                line_num,
                f"{opcode} offset {literal} out of signed 7-bit range [{MIN_IMM7}, {MAX_IMM7}].",
            )
        return literal

    label_key = token.upper()
    if label_key not in symbol_table:
        raise ParseError(line_num, f"Undefined label '{token}' in {opcode} instruction.")

    target_pc = symbol_table[label_key]
    offset = target_pc - (current_pc + 1)
    if not (MIN_IMM7 <= offset <= MAX_IMM7):
        raise ParseError(
            line_num,
            f"{opcode} target label '{token}' (PC={target_pc}) is out of signed 7-bit "
            f"range from PC={current_pc} (computed offset={offset}, allowed [{MIN_IMM7}, {MAX_IMM7}]).",
        )
    return offset


def _split_operands(operand_str: str, expected_count: int, opcode: str, line_num: int) -> list[str]:
    """Split comma-separated operands and verify exact operand count."""
    if expected_count == 0:
        if operand_str.strip():
            raise ParseError(line_num, f"{opcode} takes no operands, got '{operand_str.strip()}'.")
        return []

    parts = [p.strip() for p in operand_str.split(",")]
    if len(parts) != expected_count or any(p == "" for p in parts):
        raise ParseError(
            line_num,
            f"{opcode} expects {expected_count} comma-separated operand(s), got '{operand_str.strip()}'.",
        )
    return parts


# ==========================================
# TWO-PASS ASSEMBLY PARSER (BONUS 5)
# ==========================================

def parse_assembly(
        source_text: str,
        start_address: int = 0,
        initial_memory: Optional[dict[int, int]] = None,
) -> Program:
    """
    Two-pass assembler for the 16-bit femTomas RISC ISA.
      Pass 1: Strip comments/blanks, collect labels -> PC in symbol_table, assign PCs.
      Pass 2: Decode opcodes, validate operands/offsets, and resolve labels to 7-bit offsets.
    """
    if not (MIN_ADDR16 <= start_address <= MAX_ADDR16):
        raise ValueError(f"start_address {start_address} out of 16-bit range [0, 65535].")

    # ---------- PASS 1: Symbol Table Construction & PC Assignment ----------
    symbol_table: dict[str, int] = {}
    staged_lines: list[tuple[int, int, str]] = []  # (pc, line_num, instruction_text)
    current_pc = start_address

    for line_num, raw_line in enumerate(source_text.splitlines(), start=1):
        cleaned = _strip_comment(raw_line)
        if not cleaned:
            continue

        # Support multiple chained labels (e.g., "L1: L2: ADD R1, R2, R3") or standalone labels
        while ":" in cleaned:
            label_raw, rest = cleaned.split(":", 1)
            label_name = label_raw.strip()

            if not LABEL_RE.match(label_name):
                raise ParseError(line_num, f"Invalid label name '{label_name}'.")
            label_key = label_name.upper()
            if label_key in VALID_OPCODES or REG_RE.match(label_key):
                raise ParseError(line_num, f"Label '{label_name}' conflicts with reserved keyword/register.")
            if label_key in symbol_table:
                raise ParseError(line_num, f"Duplicate label '{label_name}'.")

            symbol_table[label_key] = current_pc
            cleaned = rest.strip()

        if not cleaned:
            continue  # Standalone label; binds to the PC of the next instruction

        if current_pc > MAX_ADDR16:
            raise ParseError(line_num, "Program exceeds 16-bit address space (max PC = 65535).")

        staged_lines.append((current_pc, line_num, cleaned))
        current_pc += 1

    # ---------- PASS 2: Instruction Decoding & Label Resolution ----------
    instructions: list[Instruction] = []

    for pc, line_num, inst_text in staged_lines:
        tokens = inst_text.split(None, 1)
        opcode = tokens[0].upper()
        operand_str = tokens[1] if len(tokens) > 1 else ""

        if opcode not in VALID_OPCODES:
            raise ParseError(line_num, f"Unknown instruction opcode '{tokens[0]}'.")

        if opcode in MEM_OPCODES:
            # LOAD rA, offset(rB)  |  STORE rA, offset(rB)
            ra_tok, mem_tok = _split_operands(operand_str, 2, opcode, line_num)
            rA = _parse_register(ra_tok, line_num)
            imm, rB = _parse_mem_operand(mem_tok, line_num)
            inst = Instruction(pc=pc, opcode=opcode, raw_text=inst_text, rA=rA, rB=rB, imm=imm)

        elif opcode == "BEQ":
            # BEQ rA, rB, offset_or_label
            ra_tok, rb_tok, target_tok = _split_operands(operand_str, 3, opcode, line_num)
            rA = _parse_register(ra_tok, line_num)
            rB = _parse_register(rb_tok, line_num)
            imm = _resolve_target_offset(target_tok, pc, symbol_table, line_num, opcode)
            inst = Instruction(pc=pc, opcode=opcode, raw_text=inst_text, rA=rA, rB=rB, imm=imm)

        elif opcode == "CALL":
            # CALL label_or_offset  (engine sets R1 = PC + 1 and jumps to PC + 1 + imm)
            (target_tok,) = _split_operands(operand_str, 1, opcode, line_num)
            imm = _resolve_target_offset(target_tok, pc, symbol_table, line_num, opcode)
            inst = Instruction(pc=pc, opcode=opcode, raw_text=inst_text, imm=imm)

        elif opcode == "RET":
            # RET  (no operands; engine jumps to value in R1)
            _split_operands(operand_str, 0, opcode, line_num)
            inst = Instruction(pc=pc, opcode=opcode, raw_text=inst_text)

        elif opcode in R_TYPE_OPCODES:
            # ADD/SUB/NOR/MUL rA, rB, rC
            ra_tok, rb_tok, rc_tok = _split_operands(operand_str, 3, opcode, line_num)
            rA = _parse_register(ra_tok, line_num)
            rB = _parse_register(rb_tok, line_num)
            rC = _parse_register(rc_tok, line_num)
            inst = Instruction(pc=pc, opcode=opcode, raw_text=inst_text, rA=rA, rB=rB, rC=rC)

        else:  # Defensive fallback
            raise ParseError(line_num, f"Unhandled opcode '{opcode}'.")

        instructions.append(inst)

    return Program(
        start_address=start_address,
        instructions=instructions,
        initial_memory=dict(initial_memory) if initial_memory else {},
    )


# ==========================================
# INITIAL MEMORY DATA PARSER (address: value)
# ==========================================

def parse_memory_text(mem_text: str, allow_overwrite: bool = False) -> dict[int, int]:
    """
    Parse initial memory entries formatted as 'address: value' (one per line).
    Supports decimal and 0x-hex literals plus '#', ';', or '//' comments.
    """
    memory: dict[int, int] = {}

    for line_num, raw_line in enumerate(mem_text.splitlines(), start=1):
        cleaned = _strip_comment(raw_line)
        if not cleaned:
            continue

        if ":" not in cleaned:
            raise ParseError(
                line_num,
                f"Invalid memory entry '{cleaned}': expected format 'address: value'.",
            )

        parts = cleaned.split(":")
        if len(parts) != 2 or not parts[0].strip() or not parts[1].strip():
            raise ParseError(
                line_num,
                f"Malformed memory entry '{cleaned}': expected exactly one 'address: value' pair.",
            )

        addr = _parse_int(parts[0].strip(), line_num, MIN_ADDR16, MAX_ADDR16, "memory address")
        raw_val = _parse_int(parts[1].strip(), line_num, MIN_S16, MAX_U16, "16-bit memory value")

        if addr in memory and not allow_overwrite:
            raise ParseError(line_num, f"Duplicate memory address {addr}.")

        memory[addr] = to_signed_16(raw_val)

    return memory


# ==========================================
# INPUT LOADERS (Direct Text, File Upload, Stream)
# ==========================================

def load_program_from_text(
        asm_text: str,
        start_address: int = 0,
        mem_text: str = "",
) -> Program:
    """Direct text-entry loader for GUI editors or CLI input."""
    initial_memory = parse_memory_text(mem_text) if mem_text.strip() else {}
    return parse_assembly(asm_text, start_address=start_address, initial_memory=initial_memory)


def load_program_from_file(
        asm_path: str | Path,
        start_address: int = 0,
        mem_path: Optional[str | Path] = None,
) -> Program:
    """File-upload loader supporting .asm and .txt assembly files plus optional memory file."""
    asm_file = Path(asm_path)
    if asm_file.suffix.lower() not in ALLOWED_ASM_EXTENSIONS:
        raise ValueError(
            f"Unsupported assembly file type '{asm_file.suffix}': expected .asm or .txt."
        )
    if not asm_file.is_file():
        raise FileNotFoundError(f"Assembly file not found: {asm_file}")

    asm_text = asm_file.read_text(encoding="utf-8")

    mem_text = ""
    if mem_path is not None:
        mem_file = Path(mem_path)
        if mem_file.suffix.lower() not in ALLOWED_MEM_EXTENSIONS:
            raise ValueError(
                f"Unsupported memory file type '{mem_file.suffix}': expected .txt, .mem, or .dat."
            )
        if not mem_file.is_file():
            raise FileNotFoundError(f"Memory file not found: {mem_file}")
        mem_text = mem_file.read_text(encoding="utf-8")

    return load_program_from_text(asm_text, start_address=start_address, mem_text=mem_text)


def load_program_from_stream(
        asm_stream: TextIO,
        start_address: int = 0,
        mem_stream: Optional[TextIO] = None,
        filename: Optional[str] = None,
) -> Program:
    """Stream loader for web/desktop GUI file-upload widgets (e.g., Flask/Streamlit/io.StringIO)."""
    if filename is not None:
        ext = Path(filename).suffix.lower()
        if ext not in ALLOWED_ASM_EXTENSIONS:
            raise ValueError(f"Unsupported uploaded file type '{ext}': expected .asm or .txt.")

    asm_text = asm_stream.read()
    mem_text = mem_stream.read() if mem_stream is not None else ""
    return load_program_from_text(asm_text, start_address=start_address, mem_text=mem_text)