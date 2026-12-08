femTomas - Tomasulo Algorithm Simulator (CSCE 3301, Fall 2026, Project 2)
==========================================================================

TEAM
----
Mohamed AboElfotouh  900248219     Core engine: Tomasulo backend and metrics
Moustafa Fayed       900233780     Parser (Bonus 5) and testing
Kareem Abdellatif    900242868     Educational GUI (Bonus 2), packaging and report

BONUS FEATURES
--------------
Bonus 2  Educational GUI: run a whole program or step cycle by cycle (forward and back)
         while watching the reservation stations, ROB, register status table, register
         file and memory. Counts as two features (it includes Bonus 1).
Bonus 5  Assembly parser with labels for branch targets and CALL, typed in or loaded
         from a .asm / .txt file.

HOW TO RUN
----------
Requirements: Python 3.10 or newer. Tkinter ships with the standard Windows/macOS
installers (on Linux: sudo apt install python3-tk). No other packages are needed.

  GUI:    double-click  Source Code\run_gui.bat
          or:           cd "Source Code"  then  python gui_app.py
  Tests:  cd "Source Code"  then  python -m unittest   (53 tests)

Quick start: Examples menu > pick a program from Test/ > Step (F10), Back (F9) or Run to end (F5).
Test/ holds 3 programs (all 9 instructions, a loop, CALL/RET), each with its data file
(*_mem.txt) and hand-traced expected results (*_expected.out).
See the user guide in the report for a full walkthrough.

INPUT FORMATS
-------------
Program:        one instruction per line, labels end with ':' and comments start with
                ';', '#' or '//'. Example:  LOOP: ADD R3, R3, R1   ; accumulate
Initial memory: one "address: value" pair per line, decimal or 0x hex, e.g.  10: 5
Start address:  entered in the GUI toolbar (decimal or 0x hex).
Numbers:        decimal or 0x hex; decimal numbers must not have leading zeros
                (write 10, not 010).

ASSUMPTIONS
-----------
- Speculation: the project description asks for "the non-speculative version" of
  Tomasulo's algorithm, but also says that with the not-taken predictor instructions "can be
  issued, executed, and written (but not committed) based on a prediction". We implemented
  that second behaviour (8-entry ROB, always-not-taken predictor), because the ROB, the commit
  stage and the misprediction metric are only meaningful with it. A mispredicted branch
  flushes all younger instructions when it commits.
- STORE: 2 cycles of address computation in Execute plus 2 cycles in Commit (memory write).
- LOAD: 2 address cycles plus 2 memory-read cycles; a LOAD waits while an older STORE has
  an unknown or matching address.
- One CDB broadcast per cycle; the oldest instruction wins a conflict.
- CALL label is a 7-bit signed PC-relative offset; R1 receives PC+1.
- Misprediction % = mispredicted conditional branches / committed conditional branches.
  CALL/RET are not counted as conditional branches.
- Branch offset size was not specified by the project description PDF so, we assumed it'd be a
  signed 7-bit offset, similar to its size in the RiSC-16 (Ridiculously Simple Computer)
  ISA by Bruce Jacob.

WHAT WORKS
----------
All results below are from the system test (Source Code/docs/SYSTEM_TEST_RESULTS.md)
and 53 automated unit/integration/regression tests, all passing.
- All 9 instructions, labels, signed offsets, start addresses other than 0, and initial memory,
  typed in or loaded from files. Invalid input is reported with its line number.
- Full Tomasulo with ROB speculation: the timing tables of the three hand-traced programs match
  cycle by cycle; committed results match an in-order reference model on 1,000+ random programs.
- GUI: run to end, step forward/back, go to cycle, auto-play; live reservation stations, ROB,
  register status, registers, memory and program listing with per-cycle change highlighting;
  results dashboard with timing table, total cycles, IPC and misprediction %; export to text.
- A 10,000-cycle run (infinite-loop guard) completes in under 1 second.

KNOWN ISSUES / LIMITATIONS
--------------------------
- The GUI stops a run after 10,000 cycles to protect against infinite loops.
- After CALL or RET, issue waits until the CALL/RET commits; the target instruction can issue
  in the same cycle as that commit, while after a mispredicted BEQ issue resumes one cycle
  after the commit.
- A STORE whose data operand arrives on the CDB in the cycle it could start its address
  calculation starts one cycle later than necessary.
- No store-to-load forwarding: a LOAD to the same address as an older STORE waits until that
  STORE commits.
- Engine snapshots share timing-table objects between cycles; the GUI copies them so its
  history stays correct.

