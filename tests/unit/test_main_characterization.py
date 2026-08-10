import sys
from configparser import ConfigParser
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import MagicMock, call, patch

SRC_DIR = Path(__file__).resolve().parents[2] / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

import main as main_module


class TestWallpaperProgression(TestCase):
    def test_history_is_bounded_to_configured_size(self):
        config = ConfigParser()
        config.read_dict({"Settings": {"History size": "2"}})
        wallpaper = SimpleNamespace(config=config, file_path_history=["one.jpg", "two.jpg"])

        main_module.PyWallpaper.add_to_history(wallpaper, "three.jpg")

        self.assertEqual(["two.jpg", "three.jpg"], wallpaper.file_path_history)

    def test_previous_image_removes_current_history_entry_and_reapplies_previous(self):
        wallpaper = SimpleNamespace(
            file_path_history=["one.jpg", "two.jpg"],
            original_file_path="two.jpg",
            set_wallpaper=MagicMock(),
        )

        main_module.PyWallpaper.show_previous_image(wallpaper)

        self.assertEqual(["one.jpg"], wallpaper.file_path_history)
        self.assertEqual("one.jpg", wallpaper.original_file_path)
        wallpaper.set_wallpaper.assert_called_once_with("one.jpg")


class TestDeleteOrdering(TestCase):
    @patch.object(main_module.os.path, "isfile", return_value=True)
    @patch.object(main_module, "require_gui_thread")
    @patch.object(main_module.wx, "MessageDialog")
    @patch.object(main_module.shutil, "move")
    @patch.object(main_module, "Db")
    def test_confirmed_delete_moves_then_updates_database_notifies_and_advances(
        self, db_class, move, message_dialog, _require, _isfile
    ):
        config = ConfigParser()
        config.read_dict({"Advanced": {"Deleted image path": "deleted/image"}})
        dialog = MagicMock()
        dialog.__enter__.return_value = dialog
        dialog.ShowModal.return_value = main_module.wx.ID_YES
        message_dialog.return_value = dialog
        db = db_class.return_value.__enter__.return_value
        wallpaper = SimpleNamespace(
            original_file_path="pictures/source.jpg",
            file_list="Default",
            config=config,
            icon=MagicMock(),
            trigger_image_loop=MagicMock(),
        )
        operations = MagicMock()
        operations.attach_mock(move, "move")
        operations.attach_mock(db.delete_image, "delete")
        operations.attach_mock(wallpaper.icon.notify, "notify")
        operations.attach_mock(wallpaper.trigger_image_loop, "advance")

        main_module.PyWallpaper.delete_image(wallpaper)

        self.assertEqual(
            [
                call.move("pictures/source.jpg", "deleted/image.jpg"),
                call.delete("pictures/source.jpg"),
                call.notify("Deleted wallpaper", "source.jpg has been deleted."),
                call.advance(None),
            ],
            operations.mock_calls,
        )
