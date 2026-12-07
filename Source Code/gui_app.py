"""femTomas educational GUI (Bonus 2): edit/load a program, then run it or step it
cycle by cycle while watching the reservation stations, ROB, register status,
register file and memory.  Run:  python gui_app.py

Only uses the standard library (tkinter), so it runs on any normal Python install.
All logic lives in gui_model.py; this file only draws widgets and wires buttons.
"""
from __future__ import annotations

import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from typing import Callable, Optional

import gui_model as gm

APP_TITLE = "femTomas: Tomasulo Simulator"
TEST_DIR = Path(__file__).resolve().parent.parent / "Test"
ASM_TYPES = [("Assembly", "*.asm *.txt"), ("All files", "*.*")]
MEM_TYPES = [("Memory data", "*.txt *.mem *.dat"), ("All files", "*.*")]

CHANGED_BG = "#FFF3B0"   # row changed in the last cycle
HEAD_BG = "#DCEBFF"      # ROB head
FLUSHED_FG = "#9AA0A6"   # squashed instruction
IDLE_FG = "#8A8F98"      # free RS / ROB entry


class Table(ttk.Frame):
    """Treeview with a header, scrollbar and row highlighting."""

    def __init__(self, master, title: str, columns: tuple[str, ...], widths: dict[str, int] | None = None,
                 height: int = 8) -> None:
        super().__init__(master)
        ttk.Label(self, text=title, style="Section.TLabel").pack(anchor="w")
        body = ttk.Frame(self)
        body.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(body, columns=columns, show="headings", height=height, selectmode="none")
        for c in columns:
            w = (widths or {}).get(c, 52)
            self.tree.heading(c, text=c)
            self.tree.column(c, width=w, minwidth=28, anchor="w" if w > 90 else "center", stretch=True)
        sb = ttk.Scrollbar(body, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.tree.tag_configure("changed", background=CHANGED_BG)
        self.tree.tag_configure("head", background=HEAD_BG)   # configured last: wins over "changed"
        self.tree.tag_configure("flushed", foreground=FLUSHED_FG)
        self.tree.tag_configure("idle", foreground=IDLE_FG)
        self.rows: list[tuple] = []

    def show(self, rows: list[tuple], tags_for: Callable[[int, tuple], tuple] = lambda i, r: ()) -> None:
        self.tree.delete(*self.tree.get_children())
        for i, row in enumerate(rows):
            self.tree.insert("", "end", values=row, tags=tags_for(i, row))
        self.rows = rows


class SimulatorApp:
    def __init__(self, root: tk.Tk, session: Optional[gm.Session] = None) -> None:
        self.root = root
        self.session = session or gm.Session()
        self.dirty = False
        self._loaded_inputs: Optional[tuple[str, str, str]] = None
        self._autoplay_job: Optional[str] = None

        root.title(APP_TITLE)
        root.geometry("1400x860")
        root.minsize(1100, 700)
        style = ttk.Style(root)
        style.configure("Section.TLabel", font=("Segoe UI", 10, "bold"))
        style.configure("Metric.TLabel", font=("Segoe UI", 18, "bold"))
        style.configure("Status.TLabel", padding=(6, 2))

        self._build_toolbar()
        paned = ttk.PanedWindow(root, orient="horizontal")
        paned.pack(fill="both", expand=True, padx=6, pady=(0, 4))
        paned.add(self._build_input_pane(paned), weight=1)
        paned.add(self._build_output_pane(paned), weight=4)
        self.status = ttk.Label(root, text="Load a program to begin.", style="Status.TLabel",
                                relief="sunken", anchor="w")
        self.status.pack(fill="x", side="bottom")
        self._bind_keys()
        self.refresh()

    # ---------------- layout ----------------
    def _build_toolbar(self) -> None:
        # Two rows so everything fits the 1100 px minimum width:
        # row 1 = input and files, row 2 = simulation control.
        top = ttk.Frame(self.root, padding=(6, 6, 6, 2))
        top.pack(fill="x")
        ctl = ttk.Frame(self.root, padding=(6, 0, 6, 6))
        ctl.pack(fill="x")
        bar = top
        self.btn = {}

        def button(key, text, cmd):
            b = ttk.Button(bar, text=text, command=cmd)
            b.pack(side="left", padx=2)
            self.btn[key] = b

        button("open", "Open program...", self.open_program)
        button("openmem", "Open memory...", self.open_memory)
        if TEST_DIR.is_dir():
            mb = ttk.Menubutton(bar, text="Examples")
            menu = tk.Menu(mb, tearoff=False)
            for f in sorted(TEST_DIR.glob("*.asm")) + sorted(p for p in TEST_DIR.glob("*.txt")
                                                             if not _is_memory_file(p)):
                menu.add_command(label=f.name, command=lambda p=f: self.open_example(p))
            mb["menu"] = menu
            mb.pack(side="left", padx=2)
        ttk.Separator(bar, orient="vertical").pack(side="left", fill="y", padx=6)
        ttk.Label(bar, text="Start address:").pack(side="left")
        self.start_var = tk.StringVar(value="0")
        ttk.Entry(bar, textvariable=self.start_var, width=7).pack(side="left", padx=(2, 4))
        button("load", "Load", self.load)
        ttk.Separator(bar, orient="vertical").pack(side="left", fill="y", padx=6)
        button("export", "Export results...", self.export_results)
        bar = ctl
        button("reset", "Reset", self.reset)
        button("back", "< Back", self.step_back)
        button("step", "Step >", self.step)
        button("run", "Run to end >>", self.run_to_end)
        self.auto_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(bar, text="Auto-play", variable=self.auto_var, command=self.toggle_autoplay).pack(side="left", padx=(8, 2))
        self.speed = tk.IntVar(value=400)
        ttk.Scale(bar, from_=1000, to=50, variable=self.speed, length=90).pack(side="left")
        ttk.Separator(bar, orient="vertical").pack(side="left", fill="y", padx=6)
        ttk.Label(bar, text="Go to cycle:").pack(side="left")
        self.goto_var = tk.StringVar()
        goto = ttk.Entry(bar, textvariable=self.goto_var, width=6)
        goto.pack(side="left", padx=2)
        goto.bind("<Return>", lambda e: self.goto_cycle())
        ttk.Label(bar, text="   F10 step   F9 back   F5 run   Ctrl+Enter load",
                  foreground="#5F6368").pack(side="left", padx=8)

    def _build_input_pane(self, master) -> ttk.Frame:
        frame = ttk.Frame(master, padding=(0, 0, 4, 0))
        ttk.Label(frame, text="Assembly program", style="Section.TLabel").pack(anchor="w")
        self.asm_text = _text_with_scroll(frame, height=22)
        ttk.Label(frame, text="Initial memory  (address: value)",
                  style="Section.TLabel").pack(anchor="w", pady=(6, 0))
        self.mem_text = _text_with_scroll(frame, height=7)
        self.error_label = ttk.Label(frame, text="", foreground="#B00020", wraplength=330, justify="left")
        self.error_label.pack(anchor="w", fill="x", pady=(4, 0))
        for w in (self.asm_text, self.mem_text):
            w.tag_configure("error", background="#FFD6D6")
            w.bind("<<Modified>>", self._on_edit)
        self.start_var.trace_add("write", lambda *a: self._mark_dirty())
        return frame

    def _build_output_pane(self, master) -> ttk.Frame:
        outer = ttk.Frame(master)
        self.cycle_label = ttk.Label(outer, text="", font=("Segoe UI", 13, "bold"))
        self.cycle_label.pack(anchor="w", pady=(0, 2))
        nb = ttk.Notebook(outer)
        nb.pack(fill="both", expand=True)
        self.notebook = nb

        # --- Processor state tab ---
        state = ttk.Frame(nb, padding=4)
        nb.add(state, text="Processor state")
        state.columnconfigure(0, weight=1)
        state.columnconfigure(1, weight=1)
        state.rowconfigure(0, weight=1)
        state.rowconfigure(1, weight=1)
        self.rs_table = Table(state, "Reservation stations", gm.RS_COLUMNS, height=10,
                              widths={"Name": 80, "Busy": 40, "Op": 50, "ROB #": 48, "Cycles left": 72})
        self.rs_table.grid(row=0, column=0, sticky="nsew", padx=(0, 4), pady=(0, 4))
        self.rob_table = Table(state, "Reorder buffer (8 entries)", gm.ROB_COLUMNS, height=8,
                               widths={"Entry": 70, "Busy": 40, "Instruction": 140, "State": 62, "Dest": 64, "Ready": 46})
        self.rob_table.grid(row=0, column=1, sticky="nsew", pady=(0, 4))
        bottom = ttk.Frame(state)
        bottom.grid(row=1, column=0, columnspan=2, sticky="nsew")
        for c, w in enumerate((2, 2, 3)):
            bottom.columnconfigure(c, weight=w)
        bottom.rowconfigure(0, weight=1)
        self.reg_table = Table(bottom, "Register file + register status", gm.REG_COLUMNS, height=8)
        self.reg_table.grid(row=0, column=0, sticky="nsew", padx=(0, 4))
        self.mem_table = Table(bottom, "Memory (data in use)", gm.MEM_COLUMNS, height=8)
        self.mem_table.grid(row=0, column=1, sticky="nsew", padx=(0, 4))
        self.listing_table = Table(bottom, "Program  (-> = next to issue)", gm.LISTING_COLUMNS, height=8,
                                   widths={"": 30, "PC": 50, "Instruction": 220})
        self.listing_table.grid(row=0, column=2, sticky="nsew")
        legend = ttk.Frame(state)
        legend.grid(row=2, column=0, columnspan=2, sticky="w", pady=(4, 0))
        for color, text in ((CHANGED_BG, "changed this cycle"), (HEAD_BG, "ROB head")):
            tk.Label(legend, text="   ", background=color, relief="solid", borderwidth=1).pack(side="left")
            ttk.Label(legend, text=f" {text}    ").pack(side="left")
        ttk.Label(legend, text="#n = waiting on ROB entry n").pack(side="left")

        # --- Results tab ---
        results = ttk.Frame(nb, padding=6)
        nb.add(results, text="Results")
        cards = ttk.Frame(results)
        cards.pack(fill="x", pady=(0, 8))
        self.metric_labels: dict[str, ttk.Label] = {}
        for name in gm.METRIC_NAMES:
            card = ttk.Frame(cards, padding=8, relief="groove")
            card.pack(side="left", padx=4, fill="x", expand=True)
            ttk.Label(card, text=name).pack(anchor="w")
            lab = ttk.Label(card, text="-", style="Metric.TLabel")
            lab.pack(anchor="w")
            self.metric_labels[name] = lab
        self.timing_table = Table(results, "Instruction timing (one row per executed instance)",
                                  gm.TIMING_COLUMNS, height=22,
                                  widths={"#": 40, "PC": 50, "Instruction": 220, "Status": 90})
        self.timing_table.pack(fill="both", expand=True)
        return outer

    def _bind_keys(self) -> None:
        self.root.bind("<F10>", lambda e: self.step())
        self.root.bind("<F9>", lambda e: self.step_back())
        self.root.bind("<F5>", lambda e: self.run_to_end())
        self.root.bind("<Control-r>", lambda e: self.reset())
        self.root.bind("<Control-o>", lambda e: self.open_program())
        self.root.bind("<Control-Return>", lambda e: self.load())

    # ---------------- actions ----------------
    def load(self) -> bool:
        self._stop_autoplay()
        self._clear_error()
        try:
            self.session.load(self.asm_text.get("1.0", "end-1c"), self.mem_text.get("1.0", "end-1c"),
                              self.start_var.get())
        except gm.InputError as exc:
            self._show_error(exc)
            return False
        self._loaded_inputs = self._inputs()
        self.dirty = False
        self.refresh(f"Loaded {len(self.session.program.instructions)} instructions. "
                     "Step (F10) or Run to end (F5).")
        return True

    def _ensure_loaded(self) -> bool:
        if self.dirty or not self.session.loaded:
            return self.load()
        return True

    def step(self) -> None:
        if self._ensure_loaded() and self.session.can_step_forward:
            self.session.step()
            self.refresh()
        elif self.session.loaded:
            self._stop_autoplay()

    def step_back(self) -> None:
        if self.session.can_step_back:
            self._stop_autoplay()
            self.session.step_back()
            self.refresh()

    def run_to_end(self) -> None:
        if not self._ensure_loaded():
            return
        self._stop_autoplay()
        self.root.config(cursor="watch")
        self.root.update_idletasks()
        try:
            self.session.run_to_end()
        finally:
            self.root.config(cursor="")
        self.refresh()
        self.notebook.select(1)
        if self.session.hit_cycle_limit:
            messagebox.showwarning(APP_TITLE, f"Stopped after {self.session.max_cycles} cycles: "
                                              "the program does not seem to terminate (infinite loop?).")

    def reset(self) -> None:
        if self.session.loaded:
            self._stop_autoplay()
            if self.dirty:
                self.load()
                return
            self.session.reset()
            self.refresh("Reset to cycle 0.")

    def goto_cycle(self) -> None:
        try:
            cycle = int(self.goto_var.get())
        except ValueError:
            return
        if self._ensure_loaded():
            self.session.goto_cycle(cycle)
            self.refresh()

    def toggle_autoplay(self) -> None:
        if self.auto_var.get():
            if not self._ensure_loaded():
                self.auto_var.set(False)
                return
            self._autoplay_tick()
        else:
            self._stop_autoplay()

    def _autoplay_tick(self) -> None:
        if not self.session.can_step_forward:
            self._stop_autoplay()
            return
        self.session.step()
        self.refresh()
        self._autoplay_job = self.root.after(int(self.speed.get()), self._autoplay_tick)

    def _stop_autoplay(self) -> None:
        if self._autoplay_job is not None:
            self.root.after_cancel(self._autoplay_job)
            self._autoplay_job = None
        self.auto_var.set(False)

    # ---------------- files ----------------
    def open_program(self, path: Optional[str] = None) -> None:
        path = path or filedialog.askopenfilename(title="Open assembly program", filetypes=ASM_TYPES,
                                                  initialdir=TEST_DIR if TEST_DIR.is_dir() else None)
        if path:
            text = Path(path).read_text(encoding="utf-8")
            _set_text(self.asm_text, text)
            hint = gm.start_address_hint(text)
            if hint is not None:
                self.start_var.set(hint)
            self.status.config(text=f"Opened {Path(path).name}. Press Load.")

    def open_memory(self, path: Optional[str] = None) -> None:
        path = path or filedialog.askopenfilename(title="Open initial memory", filetypes=MEM_TYPES,
                                                  initialdir=TEST_DIR if TEST_DIR.is_dir() else None)
        if path:
            _set_text(self.mem_text, Path(path).read_text(encoding="utf-8"))

    def open_example(self, path: Path) -> None:
        self.open_program(str(path))
        mem = _companion_memory_file(path)
        _set_text(self.mem_text, mem.read_text(encoding="utf-8") if mem else "")
        self.load()

    def export_results(self, path: Optional[str] = None) -> None:
        if not self.session.loaded:
            return
        path = path or filedialog.asksaveasfilename(title="Export results", defaultextension=".txt",
                                                    filetypes=[("Text", "*.txt")])
        if path:
            Path(path).write_text(gm.results_report(self.session.current), encoding="utf-8")
            self.status.config(text=f"Results written to {path}")

    # ---------------- rendering ----------------
    def refresh(self, message: Optional[str] = None) -> None:
        s = self.session
        loaded = s.loaded
        for key in ("reset", "run", "export"):
            self.btn[key].state(["!disabled"] if loaded else ["disabled"])
        self.btn["back"].state(["!disabled"] if s.can_step_back else ["disabled"])
        self.btn["step"].state(["!disabled"] if (not loaded or s.can_step_forward or self.dirty) else ["disabled"])
        if not loaded:
            self.cycle_label.config(text="No program loaded")
            return
        snap = s.current
        done = " | FINISHED" if snap.is_finished else (" | CYCLE LIMIT" if s.hit_cycle_limit else "")
        self.cycle_label.config(text=f"Cycle {snap.cycle}   PC {snap.pc}{done}")

        self._render(self.rs_table, "rs", gm.rs_rows(snap), idle_col=1)
        self._render(self.rob_table, "rob", gm.rob_rows(snap), idle_col=1, head_marker=True)
        self._render(self.reg_table, "reg", gm.register_rows(snap))
        self._render(self.mem_table, "mem", gm.memory_rows(snap, s.watched_addresses))
        self.listing_table.show(gm.listing_rows(s.program, snap),
                                lambda i, r: ("head",) if r[0] == "->" else ())
        self._render(self.timing_table, "timing", gm.timing_rows(snap), flushed_col=8)
        for name, value in gm.metrics_items(snap):
            self.metric_labels[name].config(text=value)

        if message is None:
            if snap.is_finished:
                m = snap.metrics
                message = (f"Finished in {m.total_cycles} cycles: IPC {m.ipc:.4f}, "
                           f"{m.mispredictions}/{m.total_branches} branches mispredicted.")
            else:
                message = f"Cycle {snap.cycle}. F10 = step, F9 = back, F5 = run to end."
            if self.dirty:
                message = "Program edited: press Load (Ctrl+Enter) to apply your changes."
        self.status.config(text=message)

    def _render(self, table: Table, key: str, rows: list[tuple], idle_col: Optional[int] = None,
                head_marker: bool = False, flushed_col: Optional[int] = None) -> None:
        prev = self._previous_rows(key)
        changed = gm.changed_row_indexes(prev, rows) if prev is not None else set()

        def tags(i, row):
            t = []
            if head_marker and "head" in str(row[0]):
                t.append("head")
            if i in changed:
                t.append("changed")
            if idle_col is not None and row[idle_col] == "No":
                t.append("idle")
            if flushed_col is not None and row[flushed_col] == gm.STATUS_FLUSHED:
                t.append("flushed")
            return tuple(t)

        table.show(rows, tags)

    def _previous_rows(self, key: str) -> Optional[list[tuple]]:
        prev = self.session.previous
        if prev is None:
            return None
        return {"rs": gm.rs_rows, "rob": gm.rob_rows, "reg": gm.register_rows, "timing": gm.timing_rows,
                "mem": lambda p: gm.memory_rows(p, self.session.watched_addresses)}[key](prev)

    # ---------------- input feedback ----------------
    def _on_edit(self, event) -> None:
        w = event.widget
        if w.edit_modified():
            w.edit_modified(False)
            w.tag_remove("error", "1.0", "end")
            self._mark_dirty()

    def _inputs(self) -> tuple[str, str, str]:
        return (self.asm_text.get("1.0", "end-1c"), self.mem_text.get("1.0", "end-1c"),
                self.start_var.get().strip())

    def _mark_dirty(self) -> None:
        dirty = self.session.loaded and self._inputs() != self._loaded_inputs
        if dirty != self.dirty:
            self.dirty = dirty
            self.refresh()

    def _show_error(self, exc: gm.InputError) -> None:
        self.error_label.config(text=str(exc))
        self.status.config(text=f"Input error: {exc}")
        widget = {"program": self.asm_text, "memory": self.mem_text}.get(exc.pane)
        if widget is not None and exc.line:
            widget.tag_add("error", f"{exc.line}.0", f"{exc.line}.end")
            widget.see(f"{exc.line}.0")

    def _clear_error(self) -> None:
        self.error_label.config(text="")
        for w in (self.asm_text, self.mem_text):
            w.tag_remove("error", "1.0", "end")


# ---------------- small helpers ----------------
def _text_with_scroll(master, height: int) -> tk.Text:
    frame = ttk.Frame(master)
    frame.pack(fill="both", expand=True)
    text = tk.Text(frame, height=height, width=40, font=("Consolas", 11), undo=True, wrap="none")
    sb = ttk.Scrollbar(frame, orient="vertical", command=text.yview)
    text.configure(yscrollcommand=sb.set)
    text.pack(side="left", fill="both", expand=True)
    sb.pack(side="right", fill="y")
    return text


def _set_text(widget: tk.Text, content: str) -> None:
    widget.delete("1.0", "end")
    widget.insert("1.0", content)


def _is_memory_file(path: Path) -> bool:
    stem = path.stem.lower()
    return stem.endswith(("_mem", "_memory", "_data")) or path.suffix.lower() in (".mem", ".dat")


def _companion_memory_file(asm: Path) -> Optional[Path]:
    """Find the data file shipped next to an example program (prog.asm -> prog_mem.txt, prog.mem, ...)."""
    for suffix in ("_mem.txt", "_memory.txt", "_data.txt", ".mem", ".dat"):
        cand = asm.with_name(asm.stem + suffix)
        if cand.is_file():
            return cand
    return None


def main() -> None:
    root = tk.Tk()
    SimulatorApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
