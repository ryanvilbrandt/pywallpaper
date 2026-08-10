import sys
import unittest
from pathlib import Path
from unittest import TestCase
from unittest.mock import MagicMock, patch


SRC_DIR = Path(__file__).resolve().parents[2] / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

import keybind_listener as keybind_module


@unittest.skipIf(keybind_module.Key is None, "pynput is not installed")
class TestKeybindListenerCharacterization(TestCase):
    def make_listener(self, active_modifiers=None):
        listener = keybind_module.KeybindListener.__new__(keybind_module.KeybindListener)
        listener.name = "test"
        listener.pressed_non_mod_keys = set()
        listener.pressed_modifiers = set()
        listener.pressed_keys = set()
        listener.callbacks = {}
        listener.listener = MagicMock()
        listener.listener.canonical.side_effect = lambda key: key
        listener.get_active_modifiers = MagicMock(return_value=set(active_modifiers or []))
        return listener

    def test_parse_canonicalizes_modifier_aliases(self):
        parsed = keybind_module.KeybindListener.parse_keybind_combination("ctrl_l+shift_r+a")

        self.assertEqual(
            {
                keybind_module.Key.ctrl,
                keybind_module.Key.shift,
                keybind_module.KeyCode.from_char("a"),
            },
            parsed,
        )

    def test_format_orders_modifiers_before_regular_key(self):
        listener = self.make_listener()

        formatted = listener.format_keybind_combination(
            {
                keybind_module.KeyCode.from_char("a"),
                keybind_module.Key.shift,
                keybind_module.Key.ctrl,
            }
        )

        self.assertEqual("Ctrl+Shift+A", formatted)

    def test_matching_press_invokes_registered_callback(self):
        callback = MagicMock()
        listener = self.make_listener(active_modifiers={keybind_module.Key.ctrl})
        listener.register_callback("next_image", "ctrl+a", callback)

        listener.on_press(keybind_module.KeyCode.from_char("a"))

        callback.assert_called_once_with()

    def test_extra_modifier_prevents_callback(self):
        callback = MagicMock()
        listener = self.make_listener(
            active_modifiers={keybind_module.Key.ctrl, keybind_module.Key.shift}
        )
        listener.register_callback("next_image", "ctrl+a", callback)

        listener.on_press(keybind_module.KeyCode.from_char("a"))

        callback.assert_not_called()

    def test_auto_capture_invokes_callback_with_pressed_key_snapshot(self):
        callback = MagicMock()
        listener = self.make_listener(active_modifiers={keybind_module.Key.ctrl})
        listener.register_callback("auto_capture", "auto_capture", callback)

        listener.on_press(keybind_module.KeyCode.from_char("x"))

        callback.assert_called_once_with(
            {keybind_module.Key.ctrl, keybind_module.KeyCode.from_char("x")}
        )

    def test_release_discards_key_even_after_duplicate_or_missed_events(self):
        key = keybind_module.KeyCode.from_char("z")
        listener = self.make_listener()
        listener.pressed_non_mod_keys.add(key)

        listener.on_release(key)
        listener.on_release(key)

        self.assertNotIn(key, listener.pressed_non_mod_keys)


@unittest.skipIf(keybind_module.Key is None, "pynput is not installed")
class TestKeybindDialogDispatch(TestCase):
    @patch.object(keybind_module.wx, "CallAfter")
    def test_capture_posts_formatted_value_before_touching_dialog(self, call_after):
        dialog = MagicMock()
        dialog.listener.format_keybind_combination.return_value = "Ctrl+K"
        dialog.key_binds = None

        keybind_module.KeybindDialog.on_key(
            dialog,
            {keybind_module.Key.ctrl, keybind_module.KeyCode.from_char("k")},
        )

        call_after.assert_called_once_with(dialog.complete_keybind, "Ctrl+K")
        self.assertIsNone(dialog.key_binds)
        dialog.Close.assert_not_called()

    @patch.object(keybind_module, "require_gui_thread")
    def test_modal_completion_requires_gui_thread(self, require_gui_thread):
        dialog = MagicMock()

        keybind_module.KeybindDialog.complete_keybind(dialog, "Ctrl+K")

        require_gui_thread.assert_called_once_with("keybinding modal completion")
        self.assertEqual("Ctrl+K", dialog.key_binds)
        dialog.Close.assert_called_once_with()
