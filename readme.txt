femTomas - Tomasulo Algorithm Simulator (CSCE 3301, Fall 2026, Project 2)
==========================================================================

TEAM
----
Mohmed AboElfotouh   <900248219>   Core engine: Tomasulo backend and metrics
<NAME 2>   <ID 2>   Parser (Bonus 5) and testing
<NAME 3>   <ID 3>   Educational GUI (Bonus 2) and packaging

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
  Tests:  cd "Source Code"  then  python -m unittest

Quick start: Examples menu > pick a program > Step (F10), Back (F9) or Run to end (F5).
See the user guide in the report for a full walkthrough.

INPUT FORMATS
-------------
Program:        one instruction per line, labels end with ':' and comments start with
                ';', '#' or '//'. Example:  LOOP: ADD R3, R3, R1   ; accumulate
Initial memory: one "address: value" pair per line, decimal or 0x hex, e.g.  10: 5
Start address:  entered in the GUI toolbar (decimal or 0x hex).

ASSUMPTIONS
-----------
- Speculative Tomasulo with an 8-entry ROB and an always-not-taken branch predictor;
  mispredicted branches flush younger instructions when they commit.
- STORE: 2 cycles of address computation in Execute plus 2 cycles in Commit (memory write).
- LOAD: 2 address cycles plus 2 memory-read cycles; a LOAD waits while an older STORE has
  an unknown or matching address.
- One CDB broadcast per cycle; the oldest instruction wins a conflict.
- CALL label is a 7-bit signed PC-relative offset; R1 receives PC+1.
- Misprediction % = mispredicted conditional branches / committed conditional branches.
  CALL/RET are not counted as conditional branches.
- Branch offset size was not specified by the project description PDF so, we assumed it'd be a
  signed 7-bit offset, similar to its size in the Ridiculously Simple Computer ISA, which is
  included in the root directory in our project.
- <ADD ANY FURTHER ENGINE / PARSER ASSUMPTIONS HERE>

WHAT WORKS
----------
<FILL IN AFTER THE SYSTEM TEST (Source Code/docs/SYSTEM_TEST_PLAN.md)>

KNOWN ISSUES / LIMITATIONS
--------------------------
<FILL IN AFTER THE SYSTEM TEST>
- The GUI stops a run after 10,000 cycles to protect against infinite loops.

