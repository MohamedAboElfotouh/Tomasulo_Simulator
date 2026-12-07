# femTomas: Tomasulo Simulator — Project 2 Report

Template maintained by the GUI & Docs Lead. Fill in every `[TODO]`, add the screenshots,
then export to PDF as `Report/Report.pdf`. The packager ignores this template file.

## 1. Team

| Name   | ID     | Role                                       |
| ------ | ------ | ------------------------------------------ |
| [TODO] | [TODO] | Core engine (Tomasulo backend and metrics) |
| [TODO] | [TODO] | Parser (Bonus 5) and testing               |
| [TODO] | [TODO] | Educational GUI (Bonus 2) and packaging    |

## 2. Implementation overview

### 2.1 Architecture

Parser (`parser.py`) → `Program` → engine (`engine.py`, `hardware.py`) → `SimulatorSnapshot`
→ GUI (`gui_model.py` view-model, `gui_app.py` Tkinter view). The modules communicate only
through the dataclasses in `models.py`.

### 2.2 Engine [TODO: Engine Lead]

Hardware structures, the 4-stage cycle loop, speculation and flush, CALL/RET, metrics.

### 2.3 Parser (Bonus 5) [TODO: Parser Lead]

### 2.4 Educational GUI (Bonus 2)

The GUI keeps a snapshot of every simulated cycle, so the user can step forward, step
back, jump to any cycle or auto-play. Each cycle it shows the reservation stations,
the ROB (head marked), the register file with the register status table, the memory
locations in use and the program listing with the next instruction to issue. Rows
that changed since the previous cycle are highlighted. The Results tab shows the timing
table (committed / in-flight / flushed) and metric cards for total cycles, IPC and
misprediction %. Input errors are reported with their line number and the line is
highlighted. The GUI uses only the Python standard library.

### 2.5 Testing

Unit, smoke, integration and regression suites per module (`python -m unittest`),
plus the system test plan in `Source Code/docs/SYSTEM_TEST_PLAN.md`. [TODO: final counts]

## 3. AI usage (required)

For each member: tool, what it was used for, which code or text it produced, and the
exact prompts with the responses (an appendix is fine).

- GUI & Docs Lead: Claude (Anthropic), used to engineer the GUI requirements and to
  draft the GUI, the tests, the packager and the docs. Every file was reviewed and
  tested. [TODO: paste prompts and responses]
- Mohamed AboElfotouh (Gemini 4 Neon):
  Q: As an expert project manager, create a work distribution plan to organize the work needed to complete this project on 3 team members. Make sure to minimize the overlap between the work of different members as much as possible.
  The bonuses that will be implemented are bonus 2 and bonus 5.
  (Note: I realize that bonus 2 counts as two bonuses and the description states to only implement 2 bonuses but we'll do 3 anyways.)

A: With a Tuesday, December 8 (11:59 PM) deadline, your team has roughly 5.5 days to deliver the core simulator, Bonus 2, Bonus 5, test suites, and documentation. To minimize overlap and allow all three members to code in parallel from Day 1, divide the project along strict architectural boundaries: Input/Parser, Core Engine, and UI/Visualization.

1. The Zero-Overlap Strategy:
   Interface Contract (Day 1, Hours 1–2)
   Before anyone writes code, spend the first two hours together agreeing on the programming language and two shared data contracts:
   Parser $\rightarrow$ Engine Contract:
   A standardized Program object containing a list of parsed Instruction objects (opcode, rA, rB, rC/immediate/resolved target address, original assembly string), the starting address, and a map of initial memory {address: value}.
   Engine $\rightarrow$ GUI Contract:
   A read-only SimulatorSnapshot object returned after every step() call, exposing the current cycle number, all Reservation Stations, the 8-entry ROB, Register Status Table, Register File (R0–R7), relevant Memory locations, and the Instruction Timing Table.

Once these two structures are defined, Member 2 and Member 3 can build and test against mock data while Member 1 builds the engine. 2. Work Distribution by Team Member
Member Primary Ownership Specific Deliverables
Member 1: Core Engine Lead Tomasulo Backend & Metrics • Hardware data structures: 8-entry ROB, Reservation Stations (2 LOAD, 1 STORE, 2 BEQ, 1 CALL/RET, 2 ADD/SUB, 1 NOR, 1 MUL), Register File (R0 hardcoded to 0), Register Status Table, and 128 KB word-addressable memory.• 4-stage cycle-by-cycle simulation loop: step() (1 cycle) and runAll() covering Issue, Execute (with exact unit latencies), Write, and Commit.• Speculative execution logic: always-not-taken branch predictor, ROB flushing on misprediction, and CALL/RET handling via R1.• Performance metrics calculation: per-instruction timing table, total cycles, IPC, and branch misprediction %.
Member 2: Parser & QA Lead Bonus 5 (Assembly Parser) & Testing • Bonus 5: Two-pass assembly parser supporting all 9 instructions (LOAD, STORE, BEQ, CALL, RET, ADD, SUB, NOR, MUL), signed 5-bit/7-bit offsets, and label resolution for jumps/calls.• Input loaders for both direct text entry and .txt/.asm file upload, plus initial memory data parsing (address: value).• Test Suite: Write at least 3 assembly test programs (covering every instruction, with at least one loop) and hand-trace expected cycle outputs to verify Member 1's engine.• Integration testing between Parser and Engine.
Member 3: GUI & Docs Lead Bonus 2 (Educational GUI) & Packaging • Bonus 2: Educational GUI allowing users to enter/load assembly code and initial memory, then either run the full simulation or step cycle-by-cycle.• Live state views bound to SimulatorSnapshot: Reservation Stations, ROB, Register Status Table, Register File, and active Memory locations.• Results dashboard displaying the instruction timing table, total cycles, IPC, and branch misprediction %.• Packaging the final submission zip/rar (readme.txt, Journals/, Source Code/, Test/, and Report assembly with GUI snapshots).

Q: Attached is the engine.py code. Is this implementation correct?

A: Your engine.py is in great shape but there's two small fixes you need to make.
You need to add this method:
def \_has_older_conflicting_store(self, load_rob_id: int, target_addr: int) -> bool:
for entry in self.rob.active_entries_in_order():
if entry.entry_id == load_rob_id:
break
if entry.opcode == "STORE":
if entry.dest_addr is None or entry.dest_addr == target_addr:
return True
return False
You also need to insert this before if not rs.exec_started:

# LOAD memory ordering: stall before memory read (last 2 cycles) if an older STORE conflicts

            if rs.op == "LOAD" and rs.remaining_cycles == 2:
                assert rs.rob_id is not None and rs.address is not None
                if self._has_older_conflicting_store(rs.rob_id, rs.address):
                    continue

Unlike register dependencies, memory dependencies cannot be detected at the Issue stage because the processor does not know which memory address a LOAD or STORE will access until its effective address (rB + offset) is computed.Splitting LOAD into 2 cycles (address calculation) + 2 cycles (memory read) lets the LOAD calculate its address out of order as soon as rB is ready, and then pause right before touching memory to avoid a Read-After-Write (RAW) memory hazard. At that exact midpoint, the LOAD must stall if any older STORE in the ROB falls into either of two cases:Unresolved STORE address (dest_addr is None): The older STORE hasn't finished calculating its own address yet, so the processor doesn't know whether it will overwrite the exact address the LOAD wants to read.Matching STORE address (dest_addr == target_addr): Because speculative Tomasulo only writes STORE data to main memory during the Commit stage, memory still holds the old (stale) value until that STORE commits.Once every older STORE has either committed or resolved to a different address, the LOAD is guaranteed to read the correct value from memory and proceeds with its final 2 cycles.
Quick Coordination Note for Member 2
Check line rs.address = to_u16(rs.pc + 1 + offset) inside \_finish_execution for CALL:This assumes Member 2's parser encodes CALL label as a PC-relative 7-bit signed offset (label_addr - (pc + 1)), matching BEQ.
If Member 2 prefers to pass the absolute target address in inst.imm, just change that single line to rs.address = to_u16(offset).

## 4. User guide (full example, step by step)

Example: [TODO: name of the Test/ program used]

1. **Start the program.** Double-click `Source Code\run_gui.bat`.
   ![Main window](screenshots/01_main.png)
2. **Enter the program.** Type assembly in _Assembly program_, use **Open program**, or
   pick one from **Examples**. Put data in _Initial memory_ as `address: value`.
3. **Set the start address** in the toolbar and press **Load** (Ctrl+Enter). Errors
   appear in red under the editors and the faulty line is highlighted.
   ![Input error](screenshots/02_error.png)
4. **Step one cycle** with **Step >** (F10). Yellow rows changed in this cycle; the blue
   ROB row is the head; `#n` in Qj/Qk/Qi means "waiting for ROB entry n".
   ![Cycle N](screenshots/03_cycle.png)
5. **Watch a misprediction.** Step to the cycle where the BEQ commits: younger ROB
   entries and their reservation stations clear.
   ![Flush](screenshots/04_flush.png)
6. **Go back** with **< Back** (F9), or type a cycle number in _Cycle:_ and press Enter.
7. **Run to the end** with **Run to end >>** (F5). The Results tab opens.
   ![Results](screenshots/05_results.png)
8. **Export** the timing table and metrics with **Export...**.

## 5. Results

For each `Test/` program: purpose, timing table (export from the GUI), total cycles,
IPC, misprediction %. [TODO]

## 6. Discussion

[TODO: what limits IPC in each program (MUL latency, the not-taken predictor on loops,
load/store ordering, the single CDB), and what would improve it.]

## 7. Experience (optional, not graded)
