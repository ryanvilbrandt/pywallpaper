import sys
from contextlib import ExitStack
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import MagicMock, patch


SRC_DIR = Path(__file__).resolve().parents[2] / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

import main as main_module


class TestStaticBoxParenting(TestCase):
    def assert_static_box_children(self, method, wallpaper, widget_names, expected_count):
        panel = object()
        static_box = object()
        static_box_sizer = MagicMock()
        static_box_sizer.GetStaticBox.return_value = static_box
        created_parents = []

        def create_widget(parent, *_args, **_kwargs):
            created_parents.append(parent)
            return MagicMock()

        with ExitStack() as stack:
            static_box_sizer_class = stack.enter_context(
                patch.object(main_module.wx, "StaticBoxSizer", return_value=static_box_sizer)
            )
            for widget_name in widget_names:
                stack.enter_context(
                    patch.object(main_module.wx, widget_name, side_effect=create_widget)
                )
            for sizer_name in ("BoxSizer", "GridSizer", "FlexGridSizer"):
                stack.enter_context(
                    patch.object(main_module.wx, sizer_name, return_value=MagicMock())
                )

            result = method(wallpaper, panel)

        self.assertIs(static_box_sizer, result)
        static_box_sizer_class.assert_called_once()
        self.assertEqual(expected_count, len(created_parents))
        self.assertTrue(all(parent is static_box for parent in created_parents))

    def test_padding_widgets_are_children_of_the_padding_static_box(self):
        wallpaper = SimpleNamespace(
            settings={"selected_padding_preset": 0},
            apply_padding=MagicMock(),
            load_padding_preset=MagicMock(),
        )

        self.assert_static_box_children(
            main_module.PyWallpaper._create_padding_sizer,
            wallpaper,
            ("SpinCtrl", "RadioBox", "Button", "CheckBox", "StaticText"),
            expected_count=11,
        )

    def test_keybinding_widgets_are_children_of_the_keybinding_static_box(self):
        wallpaper = SimpleNamespace(
            settings={},
            set_keybind=MagicMock(),
            clear_keybind=MagicMock(),
        )

        self.assert_static_box_children(
            main_module.PyWallpaper._create_keybind_sizer,
            wallpaper,
            ("StaticText", "Button"),
            expected_count=12,
        )
