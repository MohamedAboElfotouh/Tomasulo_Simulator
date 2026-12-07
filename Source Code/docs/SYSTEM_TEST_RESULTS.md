# femTomas: System Test Results

Run: 2026-12-07 12:13 on Linux 6.18.44-fc-v1300, Python 3.12.3, via `tools/run_system_tests.py` (drives the real GUI window).

**20 pass, 1 fail, 1 blocked, 3 manual.** Cases are defined in SYSTEM_TEST_PLAN.md.

| Case | Result | Notes |
|---|---|---|
| SYS-A1 | PASS | typed program ran to FINISHED in 24 cycles, mem[2]=42 |
| SYS-A2 | PASS | 3 example program(s) loaded with data and finished |
| SYS-A3 | PASS | program and memory opened from files outside Test/ |
| SYS-A4 | PASS | start 100: PCs of CALL/RET/BEQ flow match the hand trace |
| SYS-A5 | PASS | 5 invalid inputs rejected with pane+line; app still usable |
| SYS-B1 | PASS | timing tables equal hand traces: program 1 29 cyc, program 2 23 cyc, program 3 27 cyc |
| SYS-B2 | PASS | stepping to the end == run to end for all 3 programs |
| SYS-B3 | PASS | Run, Reset, Run identical |
| SYS-B4 | PASS | loop: 10 rows, 1 flushed (greyed, no commit) |
| SYS-B5 | PASS | exported file has the same table and metrics |
| SYS-C1 | MANUAL | compare RS/ROB/RST/regs at 3 cycles with a hand trace on the demo laptop (automated: GUI tables == engine snapshot every cycle, test_gui_integration) |
| SYS-C2 | PASS | cycle 13: ROB busy 2 -> 0 on mispredict commit |
| SYS-C3 | PASS | memory[9] appears exactly at STORE commit cycle 8 |
| SYS-C4 | PASS | back 5, go to 0, run to end: views identical to first pass |
| SYS-C5 | PASS | auto-play at fastest speed stops at FINISHED (slow speed: MANUAL visual check) |
| SYS-D1 | PASS | warning after 10000 cycles (0.8 s), GUI responsive |
| SYS-D2 | PASS | 150 instructions, 404 cycles, 0.03 s |
| SYS-D3 | PASS | edit detected, Step reloaded, no state leaked |
| SYS-D4 | PASS | 1100x700: toolbar and cycle label still shown (visual check: MANUAL) |
| SYS-D5 | MANUAL | fresh clone on a second Windows PC following readme.txt only |
| SYS-E1 | FAIL | Report.docx still has 2 unfinished TODO marker(s). |
| SYS-E2 | BLOCKED | needs SYS-E1 to pass |
| SYS-E3 | PASS | names, IDs and release notes filled |
| SYS-E4 | PASS | report: Report.docx (content review: MANUAL) |
| SYS-E5 | MANUAL | unzip the archive into an empty folder; run tests and run_gui.bat there |
