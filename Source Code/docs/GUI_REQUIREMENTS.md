# femTomas GUI and Packaging: Requirements Specification

> **Note:** the packaging checker (`tools/package_submission.py`), its tests (`test_packaging.py`) and the system-test script (`tools/run_system_tests.py`) were used to prepare and verify the submission and are kept out of it, so that it holds only the required folders. The checks that reference them were run before submission.

Owner: GUI & Docs Lead (Bonus 2 educational GUI, results dashboard, packaging).
Files: `gui_model.py` (view-model, no Tk), `gui_app.py` (Tk view), `run_gui.bat`,
`tools/package_submission.py`, root `readme.txt`, `Report/REPORT_TEMPLATE.md`.
Out of scope: engine timing (Engine Lead) and parsing (Parser & QA Lead). The GUI never
modifies `engine.py`, `parser.py`, `hardware.py` or `models.py`.

Sources: [P] Project 2 PDF, [T] team task split, [M] `models.py` contracts, [D] GUI design decision.
Test files: `GM` test_gui_model.py, `GS` test_gui_smoke.py, `GI` test_gui_integration.py,
`GR` test_gui_regression.py, `PK` test_packaging.py, `SYS` docs/SYSTEM_TEST_PLAN.md (manual).

## 1. Architecture constraints

| ID | Requirement | Source | Verified by |
|---|---|---|---|
| A-1 | GUI reads simulator state only through `SimulatorSnapshot` and drives it only through `SimulatorAPI` (`load_program`, `step`, `reset`). | T, M | code review; GI.test_every_table_matches_engine_snapshot_each_cycle |
| A-2 | Program input goes through the parser's public functions (`parse_assembly`, `parse_memory_text`). | T | GM.TestSessionInput |
| A-3 | Standard library only (tkinter), so the demo machine needs no installs. | D | GS.test_modules_import |
| A-4 | All display logic sits in `gui_model.py` with no Tk dependency, so it is unit-testable without a screen. | D | GM (23 tests, no display) |

## 2. Input (Bonus 2, simulator inputs)

| ID | Requirement | Source | Verified by |
|---|---|---|---|
| IN-1 | Enter assembly directly in an editor, or open a `.asm`/`.txt` file into it. | P, T | GI.test_open_files_examples_and_export |
| IN-2 | Enter initial memory as `address: value` lines, or open a data file. | P, T | GI.test_memory_view_and_listing |
| IN-3 | User sets the program start address (decimal or 0x hex, 0..65535). | P | GM.test_start_address_formats, GI.test_memory_and_start_errors |
| IN-4 | Invalid input shows the pane, line number and parser message, highlights the offending line, and leaves the app usable. A failed load keeps the previous program. | D | GI.test_parse_error_highlights_line_and_keeps_app_usable, GM.test_errors_point_to_pane_and_line, GM.test_failed_load_keeps_previous_program |
| IN-5 | Editing input after loading is detected; the next Step/Run re-loads first, so stale results are never shown. | D | GI.test_editing_marks_dirty_and_step_reloads |
| IN-6 | Example programs in `Test/` are listed in an Examples menu, and their data file (`name_mem.txt`, `.mem`, ...) is loaded with them. | D | GI.test_open_files_examples_and_export |

## 3. Simulation control (Bonus 2)

| ID | Requirement | Source | Verified by |
|---|---|---|---|
| C-1 | Run the whole program at once (Run to end, F5). | P | GI.test_run_to_end_then_back_restores_old_cycle |
| C-2 | Step exactly one cycle (Step, F10). | P | GI.test_every_table_matches_engine_snapshot_each_cycle |
| C-3 | Step back (F9) and jump to any cycle; replayed cycles come from history, are not re-simulated, and show exactly what that cycle showed originally. | D | GM.test_step_back_and_replay_do_not_resimulate, GM.test_history_is_frozen_per_cycle |
| C-4 | Reset returns to cycle 0 with the initial memory. | P | GM.test_reset |
| C-5 | Auto-play with adjustable speed; stops by itself at the end. | D | GI.test_autoplay_runs_to_completion_and_stops |
| C-6 | Non-terminating programs stop at a cycle limit (10,000) with a warning; the GUI never freezes. A 10,000-cycle run finishes in under 5 s (measured 0.6 s), and history memory grows linearly. | D | GM.test_cycle_limit_for_infinite_loop, GM.test_long_run_history_is_linear_in_time_and_memory, GI.test_infinite_loop_warns_instead_of_freezing, SYS-D1 |
| C-7 | Buttons are disabled when their action is impossible (no program, at cycle 0, finished). | D | GS.test_window_opens_empty, GI tests |
| C-8 | Every control is visible at the minimum window size of 1100x700 (two-row toolbar). | D | SYS-D4 |

## 4. Live state views (Bonus 2: "monitor the internals of the processor")

| ID | Requirement | Source | Verified by |
|---|---|---|---|
| V-1 | Reservation stations: name, busy, op, Vj, Vk, Qj, Qk, A, ROB #, cycles left. Free stations greyed. | P, T | GM.test_rs_rows_show_tags_and_idle_stations |
| V-2 | ROB: 8 entries with instruction text, state, destination, value, ready; head marked. | P, T | GM.test_rob_rows_show_instruction_text_and_head |
| V-3 | Register file and register status table shown side by side (value + producing ROB entry). | P, T | GM.test_registers_show_value_and_pending_tag |
| V-4 | Memory shows every location holding relevant data: non-zero words plus the initial data addresses (even after they become 0). | P | GM.test_memory_rows_include_watched_initial_data |
| V-5 | Program listing marks the next instruction to issue. | D | GM.test_listing_marks_next_instruction |
| V-6 | Rows that changed since the previous cycle are highlighted, with a legend. | D | GI.test_highlighting_changed_head_flushed |
| V-7 | Every table equals the engine's snapshot on every cycle. | A-1 | GI.test_every_table_matches_engine_snapshot_each_cycle |

## 5. Results dashboard (simulator outputs)

| ID | Requirement | Source | Verified by |
|---|---|---|---|
| R-1 | Timing table: one row per dynamic instruction with issue, exec start, exec end, write, commit. | P | GM, GI |
| R-2 | Each row's status is Committed, In flight or Flushed (no commit and no longer in the ROB). Flushed rows are greyed. | D | GM.test_timing_status_committed_flushed_in_flight |
| R-3 | Metric cards: total cycles, committed instructions, IPC, conditional branches, mispredictions, misprediction % ("n/a" with no branches), flushed count. | P | GM.test_metrics_items, GI (cards equal model) |
| R-4 | Export results (timing table + metrics) as text for the report. | D | GI.test_open_files_examples_and_export, GM.test_results_report_text |
| R-5 | Displayed results for the fixture programs do not change unnoticed. | D | GR.test_displayed_output_unchanged |

## 6. Packaging and documentation

| ID | Requirement | Source | Verified by |
|---|---|---|---|
| PK-1 | The archive contains exactly `readme.txt`, `Journals/`, `Source Code/`, `Test/` and the report file. | P (-5 % if wrong) | PK.test_valid_repo_builds_required_layout |
| PK-2 | Build artefacts (`__pycache__`, `.pyc`, `.idea`, `.git`) are excluded. | D | PK.test_valid_repo_builds_required_layout |
| PK-3 | The checker blocks the build when: readme placeholders remain, there is no journal, there are fewer than 3 test programs, there is no report, or the Word report still contains [TODO] markers. It warns when journals number fewer than 3 or the report is still Markdown. | P | PK.test_check_reports_each_problem, PK.test_warnings_do_not_block |
| PK-4 | readme.txt contains names, IDs and release notes (assumptions, what works, known issues). | P | PK placeholder check, SYS-E2 |
| PK-5 | The report (Report/Report.docx) covers every required section, including a step-by-step user guide with GUI screenshots. | P | SYS-E4 |
| PK-6 | The system test plan can be re-run automatically through the real GUI and writes SYSTEM_TEST_RESULTS.md. | D | tools/run_system_tests.py |
