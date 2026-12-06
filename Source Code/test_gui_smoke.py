"""SMOKE tests for the GUI: it imports, opens, loads a program and steps once.
Skipped automatically when no display is available."""
import unittest

from gui_test_fixtures import STRAIGHT_ASM, tk_root_or_skip


class TestGuiSmoke(unittest.TestCase):
    def test_modules_import(self):
        import gui_model  # noqa: F401
        try:
            import gui_app  # noqa: F401
        except ImportError as exc:
            self.skipTest(f"tkinter missing: {exc}")

    def test_window_opens_empty(self):
        root = tk_root_or_skip(self)
        import gui_app
        app = gui_app.SimulatorApp(root)
        root.update_idletasks()
        self.assertIn("femTomas", root.title())
        self.assertEqual(app.cycle_label.cget("text"), "No program loaded")
        self.assertTrue(app.btn["run"].instate(["disabled"]))
        self.assertTrue(app.btn["back"].instate(["disabled"]))

    def test_load_and_one_step(self):
        root = tk_root_or_skip(self)
        import gui_app
        app = gui_app.SimulatorApp(root)
        gui_app._set_text(app.asm_text, STRAIGHT_ASM)
        self.assertTrue(app.load())
        app.btn["step"].invoke()
        root.update_idletasks()
        self.assertTrue(app.cycle_label.cget("text").startswith("Cycle 1"))
        self.assertEqual(len(app.timing_table.tree.get_children()), 1)


if __name__ == "__main__":
    unittest.main()
