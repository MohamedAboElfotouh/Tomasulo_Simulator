# femTomas: Tomasulo Simulator — Project 2 Report

Template maintained by the GUI & Docs Lead. Fill in every `[TODO]`, add the screenshots,
then export to PDF as `Report/Report.pdf`. The packager ignores this template file.

## 1. Team
| Name | ID | Role |
|---|---|---|
| [TODO] | [TODO] | Core engine (Tomasulo backend and metrics) |
| [TODO] | [TODO] | Parser (Bonus 5) and testing |
| [TODO] | [TODO] | Educational GUI (Bonus 2) and packaging |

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
- [TODO: other members]

## 4. User guide (full example, step by step)
Example: [TODO: name of the Test/ program used]
1. **Start the program.** Double-click `Source Code\run_gui.bat`.
   ![Main window](screenshots/01_main.png)
2. **Enter the program.** Type assembly in *Assembly program*, use **Open program**, or
   pick one from **Examples**. Put data in *Initial memory* as `address: value`.
3. **Set the start address** in the toolbar and press **Load** (Ctrl+Enter). Errors
   appear in red under the editors and the faulty line is highlighted.
   ![Input error](screenshots/02_error.png)
4. **Step one cycle** with **Step >** (F10). Yellow rows changed in this cycle; the blue
   ROB row is the head; `#n` in Qj/Qk/Qi means "waiting for ROB entry n".
   ![Cycle N](screenshots/03_cycle.png)
5. **Watch a misprediction.** Step to the cycle where the BEQ commits: younger ROB
   entries and their reservation stations clear.
   ![Flush](screenshots/04_flush.png)
6. **Go back** with **< Back** (F9), or type a cycle number in *Cycle:* and press Enter.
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
