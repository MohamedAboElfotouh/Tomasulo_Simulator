# femTomas: System Test Plan

> **Note:** the packaging checker (`tools/package_submission.py`), its tests (`test_packaging.py`) and the system-test script (`tools/run_system_tests.py`) were used to prepare and verify the submission and are kept out of it, so that it holds only the required folders. The checks that reference them were run before submission.

Status: **designed, not executed.** Run it once the engine, parser, GUI and the `Test/`
programs are frozen for submission. The automated suites (`python -m unittest` in
`Source Code/`) cover units and integration; this plan covers the product end to end,
the way a grader would use it at the demo.

## 1. Entry and exit criteria
Entry: every automated suite is green on the submission commit;
`python tools/package_submission.py --check` reports no errors; `Test/` holds the final
programs with hand-traced expected results from the Parser & QA Lead.
Exit: every case passes, or a known issue is listed in readme.txt release notes.
Every number in the report comes from a passed case.

## 2. Environments
| Config | Machine | How |
|---|---|---|
| E1 | Demo laptop (Windows) | double-click `Source Code/run_gui.bat` |
| E2 | Another member's PC | fresh `git clone`, follow readme.txt only, no IDE |

## 3. Cases

### A. Input
| ID | Steps | Expected |
|---|---|---|
| SYS-A1 | Type a 5-line program by hand, start 0, Load, Run to end | Results shown; matches the engine console output for the same program |
| SYS-A2 | Examples menu, each `Test/` program | Program and memory load together; runs to FINISHED |
| SYS-A3 | Open program and Open memory from files outside `Test/` | Same results as SYS-A2 for the same content |
| SYS-A4 | Start address 100 with a CALL/BEQ program | First timing row PC = 100; jumps land on correct PCs |
| SYS-A5 | Errors: offset 16, R8, undefined label, `5 = 3` in memory, start `abc` | Red message with line, line highlighted, app still usable |

### B. Results (graded outputs)
| ID | Steps | Expected |
|---|---|---|
| SYS-B1 | Each `Test/` program: Run to end | Timing table, total cycles, IPC, misprediction % equal the hand traces |
| SYS-B2 | Same program stepped to the end with F10 | Identical final table and metrics |
| SYS-B3 | Run, Reset, Run | Identical both times |
| SYS-B4 | Loop program | One row per executed instance; flushed rows grey with no commit |
| SYS-B5 | Export... then open the file | Same table and metrics as the dashboard |

### C. Educational stepping (Bonus 2)
| ID | Steps | Expected |
|---|---|---|
| SYS-C1 | Step `Test/` program 1; at 3 chosen cycles compare RS, ROB, register status, registers, memory with the hand trace | All views match |
| SYS-C2 | Step into the cycle where a mispredicted BEQ commits | Younger ROB entries and their RS clear in that cycle; status table updated |
| SYS-C3 | Step across a STORE commit | Memory view changes only when the STORE commits |
| SYS-C4 | F9 back 5 cycles, then Cycle: 0, then F5 | Each view matches what was shown originally |
| SYS-C5 | Auto-play at slowest and fastest speed | Highlights move each cycle; stops at FINISHED |

### D. Robustness and usability
| ID | Steps | Expected |
|---|---|---|
| SYS-D1 | `L: BEQ R0, R0, L` then Run to end | Warning after the cycle limit; GUI responsive |
| SYS-D2 | 150-instruction generated program, Run to end | Finishes in under 3 s; tables scroll |
| SYS-D3 | Load program A, run, edit text, press Step | Status warns of the edit; Step reloads; no state from A remains |
| SYS-D4 | Resize window to 1100x700 and maximise | All tables usable, nothing hidden |
| SYS-D5 | E2 fresh clone following readme.txt only | App launches; SYS-B1 passes for one program |

### E. Submission package (each deviation costs 5 %)
| ID | Check |
|---|---|
| SYS-E1 | `python tools/package_submission.py --out <team>.zip` succeeds with no warnings |
| SYS-E2 | Unzip into an empty folder: only readme.txt, Journals/, Source Code/, Test/ and the report at the top level |
| SYS-E3 | readme.txt: all names and IDs, release notes complete |
| SYS-E4 | Report: every section in REPORT_TEMPLATE.md filled, screenshots present, AI-usage section with each member's prompts |
| SYS-E5 | In the unzipped copy, `python -m unittest` in `Source Code/` passes and `run_gui.bat` launches |

## 4. Recording
For each case log ID, date, tester, environment, pass/fail and notes. Save a screenshot
for every C case; these double as the report's user-guide figures.
