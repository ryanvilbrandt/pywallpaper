import sys
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch


SRC_DIR = Path(__file__).resolve().parents[2] / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

import gui_thread


class TestRequireGuiThread(TestCase):
    @patch.object(gui_thread.wx, "IsMainThread", return_value=True)
    def test_accepts_gui_thread(self, _is_main_thread):
        self.assertIsNone(gui_thread.require_gui_thread("deleting an image"))

    @patch.object(gui_thread.wx, "IsMainThread", return_value=False)
    def test_rejects_foreign_thread_with_operation_name(self, _is_main_thread):
        with self.assertRaisesRegex(
            RuntimeError,
            "deleting an image must run on the wx main thread",
        ):
            gui_thread.require_gui_thread("deleting an image")
