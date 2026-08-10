import sys
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import MagicMock, call, patch


SRC_DIR = Path(__file__).resolve().parents[2] / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

import main as main_module


class TestTrayDispatch(TestCase):
    def test_every_tray_action_posts_a_zero_argument_semantic_command(self):
        wallpaper = SimpleNamespace(
            post_command=MagicMock(),
            advance_image=MagicMock(),
            open_image_file=MagicMock(),
            copy_image_to_clipboard=MagicMock(),
            go_to_image_file=MagicMock(),
            show_previous_image=MagicMock(),
            remove_image_from_file_list=MagicMock(),
            delete_image=MagicMock(),
            restore_from_tray=MagicMock(),
            show_logs_folder=MagicMock(),
            on_exit=MagicMock(),
        )

        def menu_item(text, action, **_kwargs):
            return SimpleNamespace(text=text, action=action)

        with patch.object(main_module.pystray, "MenuItem", side_effect=menu_item):
            menu_items = main_module.PyWallpaper.create_tray_menu(wallpaper)
        actions = [item.action for item in menu_items if item.action is not None]
        for action in actions:
            action()

        self.assertEqual(
            [
                call(wallpaper.advance_image),
                call(wallpaper.open_image_file),
                call(wallpaper.copy_image_to_clipboard),
                call(wallpaper.go_to_image_file),
                call(wallpaper.show_previous_image),
                call(wallpaper.remove_image_from_file_list),
                call(wallpaper.delete_image),
                call(wallpaper.restore_from_tray),
                call(wallpaper.show_logs_folder),
                call(wallpaper.on_exit),
            ],
            wallpaper.post_command.call_args_list,
        )
        for command in (
            wallpaper.advance_image,
            wallpaper.open_image_file,
            wallpaper.copy_image_to_clipboard,
            wallpaper.go_to_image_file,
            wallpaper.show_previous_image,
            wallpaper.remove_image_from_file_list,
            wallpaper.delete_image,
            wallpaper.restore_from_tray,
            wallpaper.show_logs_folder,
            wallpaper.on_exit,
        ):
            command.assert_not_called()


class TestKeybindDispatch(TestCase):
    @patch.object(main_module, "KeybindListener")
    def test_application_keybindings_post_semantic_commands(self, listener_class):
        listener = listener_class.return_value
        wallpaper = SimpleNamespace(
            post_command=MagicMock(),
            settings={
                "previous_image_keybind": "ctrl+p",
                "next_image_keybind": "ctrl+n",
                "delete_image_keybind": "ctrl+d",
            },
            show_previous_image=MagicMock(),
            pick_and_set_wallpaper=MagicMock(),
            delete_image=MagicMock(),
        )

        main_module.PyWallpaper.start_keybind_listener(wallpaper)

        callbacks = [entry.args[2] for entry in listener.register_callback.call_args_list]
        for callback in callbacks:
            callback()

        self.assertEqual(
            [
                call(wallpaper.show_previous_image),
                call(wallpaper.pick_and_set_wallpaper),
                call(wallpaper.delete_image),
            ],
            wallpaper.post_command.call_args_list,
        )
        listener.start.assert_called_once_with()

    @patch.object(main_module, "KeybindListener", side_effect=ImportError("missing"))
    def test_missing_pynput_posts_error_dialog(self, _listener_class):
        wallpaper = SimpleNamespace(post_command=MagicMock())

        main_module.PyWallpaper.start_keybind_listener(wallpaper)

        wallpaper.post_command.assert_called_once()
        callback, parent, message, title = wallpaper.post_command.call_args.args
        self.assertIs(callback, main_module.utils.error_dialog)
        self.assertIs(parent, wallpaper)
        self.assertIn("pynput", message)
        self.assertEqual("pynput not installed", title)


class TestWallpaperCoordinator(TestCase):
    def make_wallpaper(self):
        return SimpleNamespace(
            shutting_down=False,
            loading_wallpaper=False,
            wallpaper_request_id=0,
            active_wallpaper_request=None,
            file_list="Default",
            original_file_path="current.jpg",
            next_file_path="next.jpg",
            temp_file_path="next-rendered.png",
            settings={
                "delete_missing_images": True,
                "use_common_color_cache": False,
            },
            add_filepath_checkbox=SimpleNamespace(IsChecked=lambda: True),
            left_padding=SimpleNamespace(GetValue=lambda: 1),
            right_padding=SimpleNamespace(GetValue=lambda: 2),
            top_padding=SimpleNamespace(GetValue=lambda: 3),
            bottom_padding=SimpleNamespace(GetValue=lambda: 4),
            cycle_timer=MagicMock(),
            delay=100,
            error_delay=900,
            is_screensaver_running=MagicMock(return_value=False),
            wallpaper_worker=MagicMock(),
            run_wallpaper_job=MagicMock(),
            add_to_history=MagicMock(),
            refresh_ephemeral_images=MagicMock(),
        )

    @patch.object(main_module, "require_gui_thread")
    @patch.object(main_module.threading, "Thread")
    def test_admission_snapshots_controls_and_starts_one_daemon_worker(self, thread_class, _require):
        wallpaper = self.make_wallpaper()

        main_module.PyWallpaper.request_wallpaper_change(
            wallpaper,
            requested_file_path="chosen.jpg",
            redo_colors=True,
            add_to_history=False,
            preload_next=False,
        )

        request = wallpaper.active_wallpaper_request
        self.assertTrue(wallpaper.loading_wallpaper)
        self.assertEqual(1, request.request_id)
        self.assertEqual("chosen.jpg", request.requested_file_path)
        self.assertEqual("next.jpg", request.preloaded_file_path)
        self.assertEqual("next-rendered.png", request.preloaded_temp_file_path)
        self.assertEqual((1, 2, 3, 4), (
            request.render_options.left_padding,
            request.render_options.right_padding,
            request.render_options.top_padding,
            request.render_options.bottom_padding,
        ))
        wallpaper.cycle_timer.Stop.assert_called_once_with()
        thread_class.assert_called_once_with(
            name="wallpaper_worker_1",
            target=wallpaper.run_wallpaper_job,
            args=(request,),
            daemon=True,
        )
        thread_class.return_value.start.assert_called_once_with()

    @patch.object(main_module, "require_gui_thread")
    @patch.object(main_module.threading, "Thread")
    def test_busy_admission_is_skipped_without_check_set_race(self, thread_class, _require):
        wallpaper = self.make_wallpaper()
        wallpaper.loading_wallpaper = True

        main_module.PyWallpaper.request_wallpaper_change(wallpaper)

        thread_class.assert_not_called()
        wallpaper.cycle_timer.Stop.assert_not_called()

    @patch.object(main_module.wx, "CallAfter")
    def test_worker_posts_immutable_result_to_completion(self, call_after):
        wallpaper = self.make_wallpaper()
        wallpaper.complete_wallpaper_change = MagicMock()
        request = main_module.WallpaperJobRequest(
            1,
            "Default",
            None,
            None,
            None,
            False,
            True,
            True,
            False,
            True,
            main_module.RenderOptions(False, 0, 0, 0, 0),
        )
        result = main_module.WallpaperJobResult(
            1,
            main_module.WallpaperJobStatus.SUCCESS,
            applied_file_path="applied.jpg",
        )
        wallpaper.wallpaper_worker.run.return_value = result

        main_module.PyWallpaper.run_wallpaper_job(wallpaper, request)

        call_after.assert_called_once_with(wallpaper.complete_wallpaper_change, result)

    @patch.object(main_module, "require_gui_thread")
    def test_successful_completion_commits_state_history_and_success_timer(self, _require):
        wallpaper = self.make_wallpaper()
        request = main_module.WallpaperJobRequest(
            7,
            "Default",
            None,
            "old-next.jpg",
            "old-next.png",
            False,
            True,
            True,
            False,
            True,
            main_module.RenderOptions(False, 0, 0, 0, 0),
        )
        wallpaper.active_wallpaper_request = request
        wallpaper.wallpaper_request_id = 7
        wallpaper.loading_wallpaper = True
        result = main_module.WallpaperJobResult(
            7,
            main_module.WallpaperJobStatus.SUCCESS,
            applied_file_path="applied.jpg",
            next_file_path="future.jpg",
            next_temp_file_path="future.png",
        )

        main_module.PyWallpaper.complete_wallpaper_change(wallpaper, result)

        self.assertEqual("applied.jpg", wallpaper.original_file_path)
        self.assertEqual("future.jpg", wallpaper.next_file_path)
        self.assertEqual("future.png", wallpaper.temp_file_path)
        wallpaper.add_to_history.assert_called_once_with("applied.jpg")
        wallpaper.cycle_timer.StartOnce.assert_called_once_with(100)
        wallpaper.refresh_ephemeral_images.assert_called_once_with()
        self.assertFalse(wallpaper.loading_wallpaper)
        self.assertIsNone(wallpaper.active_wallpaper_request)

    @patch.object(main_module.utils, "error_dialog")
    @patch.object(main_module, "require_gui_thread")
    def test_error_completion_uses_error_timer_and_gui_dialog(self, _require, error_dialog):
        wallpaper = self.make_wallpaper()
        request = main_module.WallpaperJobRequest(
            3,
            "Default",
            None,
            None,
            None,
            False,
            True,
            True,
            False,
            True,
            main_module.RenderOptions(False, 0, 0, 0, 0),
        )
        wallpaper.active_wallpaper_request = request
        wallpaper.wallpaper_request_id = 3
        wallpaper.loading_wallpaper = True
        result = main_module.WallpaperJobResult(
            3,
            main_module.WallpaperJobStatus.ERROR,
            user_message="could not render",
        )

        main_module.PyWallpaper.complete_wallpaper_change(wallpaper, result)

        error_dialog.assert_called_once_with(wallpaper, "could not render")
        wallpaper.cycle_timer.StartOnce.assert_called_once_with(900)
        wallpaper.add_to_history.assert_not_called()

    @patch.object(main_module, "require_gui_thread")
    def test_requested_image_completion_preserves_existing_refresh_behavior(self, _require):
        wallpaper = self.make_wallpaper()
        request = main_module.WallpaperJobRequest(
            4,
            "Default",
            "chosen.jpg",
            "next.jpg",
            "next.png",
            False,
            False,
            False,
            False,
            True,
            main_module.RenderOptions(False, 0, 0, 0, 0),
        )
        wallpaper.active_wallpaper_request = request
        wallpaper.loading_wallpaper = True
        result = main_module.WallpaperJobResult(
            4,
            main_module.WallpaperJobStatus.SUCCESS,
            applied_file_path="chosen.jpg",
            next_file_path="next.jpg",
            next_temp_file_path="next.png",
        )

        main_module.PyWallpaper.complete_wallpaper_change(wallpaper, result)

        wallpaper.refresh_ephemeral_images.assert_not_called()

    @patch.object(main_module, "require_gui_thread")
    def test_stale_completion_is_ignored(self, _require):
        wallpaper = self.make_wallpaper()
        wallpaper.wallpaper_request_id = 8
        wallpaper.active_wallpaper_request = MagicMock(request_id=8)
        result = main_module.WallpaperJobResult(
            7,
            main_module.WallpaperJobStatus.SUCCESS,
            applied_file_path="stale.jpg",
        )

        main_module.PyWallpaper.complete_wallpaper_change(wallpaper, result)

        self.assertEqual("current.jpg", wallpaper.original_file_path)
        wallpaper.cycle_timer.StartOnce.assert_not_called()

    def test_normal_and_requested_entry_points_preserve_job_semantics(self):
        wallpaper = SimpleNamespace(request_wallpaper_change=MagicMock())

        main_module.PyWallpaper.pick_and_set_wallpaper(wallpaper, redo_colors=True)
        main_module.PyWallpaper.set_wallpaper(wallpaper, "chosen.jpg", redo_colors=True)

        self.assertEqual(
            [
                call(redo_colors=True),
                call(
                    requested_file_path="chosen.jpg",
                    redo_colors=True,
                    add_to_history=False,
                    preload_next=False,
                ),
            ],
            wallpaper.request_wallpaper_change.call_args_list,
        )

    @patch.object(main_module, "require_gui_thread")
    @patch.object(main_module, "Db")
    def test_timer_entry_checks_nonempty_list_then_uses_admission(self, db_class, _require):
        wallpaper = SimpleNamespace(
            file_list="Default",
            request_wallpaper_change=MagicMock(),
        )
        db_class.return_value.__enter__.return_value.get_all_active_count.return_value = 1

        main_module.PyWallpaper.trigger_image_loop(wallpaper, redo_colors=True)

        wallpaper.request_wallpaper_change.assert_called_once_with(redo_colors=True)


class TestDeleteSafety(TestCase):
    def make_wallpaper(self):
        config = main_module.ConfigParser()
        config.read_dict({"Advanced": {"Deleted image path": "deleted/image"}})
        return SimpleNamespace(
            original_file_path="pictures/source.jpg",
            file_list="Default",
            config=config,
            icon=MagicMock(),
            trigger_image_loop=MagicMock(),
        )

    @patch.object(main_module, "require_gui_thread")
    @patch.object(main_module.wx, "MessageDialog")
    @patch.object(main_module.shutil, "move")
    @patch.object(main_module, "Db")
    def test_only_explicit_yes_can_delete(self, db_class, move, message_dialog, _require):
        wallpaper = self.make_wallpaper()
        dialog = MagicMock()
        dialog.__enter__.return_value = dialog
        message_dialog.return_value = dialog

        for answer in (main_module.wx.ID_NO, main_module.wx.ID_CANCEL, 123456):
            with self.subTest(answer=answer):
                dialog.ShowModal.return_value = answer
                main_module.PyWallpaper.delete_image(wallpaper)

        move.assert_not_called()
        db_class.assert_not_called()
        wallpaper.icon.notify.assert_not_called()
        wallpaper.trigger_image_loop.assert_not_called()

    @patch.object(main_module, "require_gui_thread")
    @patch.object(main_module.wx, "MessageDialog")
    @patch.object(main_module.shutil, "move")
    @patch.object(main_module, "Db")
    def test_changed_target_after_confirmation_is_not_deleted(
        self, db_class, move, message_dialog, _require
    ):
        wallpaper = self.make_wallpaper()
        dialog = MagicMock()
        dialog.__enter__.return_value = dialog

        def change_target():
            wallpaper.original_file_path = "pictures/new-current.jpg"
            return main_module.wx.ID_YES

        dialog.ShowModal.side_effect = change_target
        message_dialog.return_value = dialog

        main_module.PyWallpaper.delete_image(wallpaper)

        move.assert_not_called()
        db_class.assert_not_called()

    @patch.object(main_module.utils, "error_dialog")
    @patch.object(main_module.os.path, "isfile", return_value=True)
    @patch.object(main_module, "require_gui_thread")
    @patch.object(main_module.wx, "MessageDialog")
    @patch.object(main_module.shutil, "move", side_effect=OSError("locked"))
    @patch.object(main_module, "Db")
    def test_failed_move_keeps_database_and_does_not_advance(
        self, db_class, _move, message_dialog, _require, _isfile, error_dialog
    ):
        wallpaper = self.make_wallpaper()
        dialog = MagicMock()
        dialog.__enter__.return_value = dialog
        dialog.ShowModal.return_value = main_module.wx.ID_YES
        message_dialog.return_value = dialog

        main_module.PyWallpaper.delete_image(wallpaper)

        db_class.assert_not_called()
        wallpaper.icon.notify.assert_not_called()
        wallpaper.trigger_image_loop.assert_not_called()
        error_dialog.assert_called_once_with(wallpaper, "locked", "Could not delete image")

    @patch.object(main_module.os.path, "isfile", return_value=True)
    @patch.object(main_module, "require_gui_thread")
    @patch.object(main_module.wx, "MessageDialog")
    @patch.object(main_module.shutil, "move")
    @patch.object(main_module, "Db")
    def test_success_moves_then_deletes_database_notifies_and_requests_next(
        self, db_class, move, message_dialog, _require, _isfile
    ):
        wallpaper = self.make_wallpaper()
        dialog = MagicMock()
        dialog.__enter__.return_value = dialog
        dialog.ShowModal.return_value = main_module.wx.ID_YES
        message_dialog.return_value = dialog
        db = db_class.return_value.__enter__.return_value
        operations = MagicMock()
        operations.attach_mock(move, "move")
        operations.attach_mock(db.delete_image, "delete")
        operations.attach_mock(wallpaper.icon.notify, "notify")
        operations.attach_mock(wallpaper.trigger_image_loop, "next")

        main_module.PyWallpaper.delete_image(wallpaper)

        self.assertEqual(
            [
                call.move("pictures/source.jpg", "deleted/image.jpg"),
                call.delete("pictures/source.jpg"),
                call.notify("Deleted wallpaper", "source.jpg has been deleted."),
                call.next(None),
            ],
            operations.mock_calls,
        )


class TestDialogOwnership(TestCase):
    @patch.object(main_module.utils, "require_gui_thread")
    @patch.object(main_module.utils.wx, "MessageDialog")
    def test_shared_error_dialog_requires_gui_thread(self, message_dialog, require_gui_thread):
        dialog = MagicMock()
        dialog.__enter__.return_value = dialog
        message_dialog.return_value = dialog
        parent = MagicMock()

        main_module.utils.error_dialog(parent, "message", "title")

        require_gui_thread.assert_called_once_with("error dialog")
        dialog.ShowModal.assert_called_once_with()


class TestShutdownSafety(TestCase):
    @patch.object(main_module.wx, "CallAfter")
    @patch.object(main_module, "require_gui_thread")
    def test_posted_command_is_ignored_after_shutdown(self, require_gui_thread, call_after):
        command = MagicMock()
        wallpaper = SimpleNamespace(shutting_down=True)

        main_module.PyWallpaper.post_command(wallpaper, command, "argument")

        queued_callback = call_after.call_args.args[0]
        command.assert_not_called()
        require_gui_thread.assert_not_called()
        queued_callback()

        require_gui_thread.assert_called_once_with("posted application command")
        command.assert_not_called()

    @patch.object(main_module.wx, "CallAfter")
    @patch.object(main_module, "require_gui_thread")
    def test_posted_command_runs_only_after_wx_dispatch(self, require_gui_thread, call_after):
        command = MagicMock()
        wallpaper = SimpleNamespace(shutting_down=False)

        main_module.PyWallpaper.post_command(wallpaper, command, "argument", option=True)

        queued_callback = call_after.call_args.args[0]
        command.assert_not_called()
        queued_callback()

        require_gui_thread.assert_called_once_with("posted application command")
        command.assert_called_once_with("argument", option=True)

    @patch.object(main_module.wx, "Exit")
    @patch.object(main_module, "require_gui_thread")
    def test_shutdown_flag_is_set_before_components_are_stopped(self, _require, wx_exit):
        wallpaper = SimpleNamespace(
            shutting_down=False,
            icon=MagicMock(),
            observer=MagicMock(),
            keybind_listener=MagicMock(),
            cycle_timer=MagicMock(),
        )
        wallpaper.icon.stop.side_effect = lambda: self.assertTrue(wallpaper.shutting_down)
        wallpaper.observer.stop.side_effect = lambda: self.assertTrue(wallpaper.shutting_down)
        wallpaper.keybind_listener.stop.side_effect = lambda: self.assertTrue(wallpaper.shutting_down)

        main_module.PyWallpaper.on_exit(wallpaper)

        wallpaper.cycle_timer.Stop.assert_called_once_with()
        wallpaper.icon.stop.assert_called_once_with()
        wallpaper.observer.stop.assert_called_once_with()
        wallpaper.keybind_listener.stop.assert_called_once_with()
        wx_exit.assert_called_once_with()

    @patch.object(main_module, "require_gui_thread")
    def test_late_worker_result_after_shutdown_touches_nothing(self, _require):
        wallpaper = SimpleNamespace(
            shutting_down=True,
            original_file_path="current.jpg",
            next_file_path="next.jpg",
            temp_file_path="next.png",
            cycle_timer=MagicMock(),
            add_to_history=MagicMock(),
        )
        result = main_module.WallpaperJobResult(
            1,
            main_module.WallpaperJobStatus.SUCCESS,
            applied_file_path="late.jpg",
        )

        main_module.PyWallpaper.complete_wallpaper_change(wallpaper, result)

        self.assertEqual("current.jpg", wallpaper.original_file_path)
        self.assertEqual("next.jpg", wallpaper.next_file_path)
        wallpaper.cycle_timer.StartOnce.assert_not_called()
        wallpaper.add_to_history.assert_not_called()
