import importlib
import os
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

from config import basic_config_option, config


def _get_or_create_qapp():
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


class TestMacOSConfigAndSpec(unittest.TestCase):
    def test_config_macos_section_and_resolutions(self):
        mac_cfg = config['macos']
        self.assertIn('Wuthering Waves', mac_cfg['title'])
        self.assertIn('鸣潮', mac_cfg['title'])
        self.assertIn('Client-Mac-Shipping', mac_cfg['title'])
        self.assertIn('Wuthering Waves.app', mac_cfg['exe'])
        self.assertIn('鸣潮.app', mac_cfg['exe'])
        self.assertEqual('Mac', mac_cfg['interaction'])
        self.assertEqual(['MacCapture'], mac_cfg['capture_method'])
        self.assertTrue(mac_cfg['bundle_id'])

        ratios = config['supported_resolution']['ratio']
        self.assertIn('16:9', ratios)
        self.assertIn('16:10', ratios)
        self.assertNotIn('1512:982', ratios)
        self.assertIn('1512:982', config['supported_resolution']['allowed_ratio'])
        resize_to = config['supported_resolution']['resize_to']
        for expected in ((2560, 1600), (1920, 1200), (1440, 900), (1280, 800)):
            self.assertIn(expected, resize_to)

        self.assertIn('Mute Game while in Background', basic_config_option.default_config)

    def test_macos_pyinstaller_spec_compiles_and_declares_permissions(self):
        spec_path = Path(__file__).resolve().parents[1] / 'packaging' / 'macos' / 'OK-Wuthering-Waves.spec'
        source = spec_path.read_text(encoding='utf-8')
        compile(source, str(spec_path), 'exec')
        self.assertIn("'NSAudioCaptureUsageDescription'", source)
        self.assertIn("'NSScreenCaptureUsageDescription'", source)
        self.assertIn("'NSAccessibilityUsageDescription'", source)
        self.assertIn("'CFBundleVersion': '4.0.2'", source)
        self.assertIn("'CFBundleShortVersionString': '4.0.2'", source)
        self.assertIn('onnxocr_ppocrv6', source)
        self.assertNotIn('qfluentwidgets', source)


class TestMacOSTaskAndSceneImports(unittest.TestCase):
    def test_all_configured_tasks_and_scene_import_and_instantiate(self):
        from ok.task.task import BaseTask
        fake_executor = MagicMock()
        fake_executor.config_folder = tempfile.gettempdir()
        fake_executor.global_config = MagicMock()
        fake_executor.global_config.get_config.return_value = {}
        fake_executor.device_manager = MagicMock()
        fake_executor.interaction = MagicMock()
        fake_executor.feature_set = None

        scene_mod, scene_cls_name = config['scene']
        scene_cls = getattr(importlib.import_module(scene_mod), scene_cls_name)
        scene = scene_cls()
        self.assertIsNotNone(scene)

        entries = list(config['onetime_tasks']) + list(config['trigger_tasks'])
        self.assertGreater(len(entries), 0)
        for mod_name, cls_name in entries:
            with self.subTest(task=f'{mod_name}.{cls_name}'):
                cls = getattr(importlib.import_module(mod_name), cls_name)
                inst = cls(executor=fake_executor, app=MagicMock())
                self.assertIsInstance(inst, BaseTask)


@unittest.skipUnless(sys.platform == 'darwin', 'macOS-only DeviceManager wiring')
class TestMacOSDeviceManagerAndMuteWiring(unittest.TestCase):
    def test_device_manager_wires_mac_window_mute_option_and_closes_cleanly(self):
        from ok.device.DeviceManager import DeviceManager
        from ok.device.capture_methods import mac_audio
        from ok.device.capture_methods.mac_window import MacWindow
        from ok.util.config import Config
        from ok.util.GlobalConfig import GlobalConfig
        from ok.util.handler import ExitEvent

        with tempfile.TemporaryDirectory() as tmpdir, patch.object(Config, 'config_folder', tmpdir):
            gc = GlobalConfig(config['global_configs'])
            exit_event = ExitEvent()
            with patch.object(MacWindow, '_update_loop', return_value=None), \
                    patch.object(MacWindow, '_find_game_window', return_value=(None, None, None)), \
                    patch.object(mac_audio, 'set_mac_mute_state', return_value=True) as mock_mute:
                dm = DeviceManager(config, exit_event, gc)
                try:
                    self.assertIsInstance(dm.mac_window, MacWindow)
                    self.assertIsNone(dm.hwnd_window)
                    self.assertIsNotNone(dm.mac_window.mute_option)
                    self.assertEqual(
                        dm.mac_window.validate_mute_config,
                        dm.mac_window.mute_option.validator,
                    )

                    dm.mac_window.game_pid = 4242
                    dm.mac_window.visible = True
                    with patch.object(dm.mac_window, 'is_frontmost', return_value=False):
                        ok, err = dm.mac_window.mute_option.validator('Mute Game while in Background', True)
                        self.assertTrue(ok)
                        self.assertIsNone(err)
                        mock_mute.assert_called_with(4242, 1)

                        ok, err = dm.mac_window.mute_option.validator('Mute Game while in Background', False)
                        self.assertTrue(ok)
                        self.assertIsNone(err)
                        mock_mute.assert_called_with(4242, 0)
                finally:
                    exit_event.set()
                    dm.close()


class TestMacOSWWTaskBehaviors(unittest.TestCase):
    def test_open_f2_book_darwin_fn_f2_and_16_10_coords(self):
        from src.task.BaseWWTask import BaseWWTask

        task = BaseWWTask.__new__(BaseWWTask)
        task.key_config = {'Guidebook Key': 'f2'}
        task._executor = SimpleNamespace(method=SimpleNamespace(width=1680, height=1050))
        task.reset_to_false = MagicMock()
        task.ensure_main = MagicMock()
        task.log_info = MagicMock()
        task.log_error = MagicMock()
        task.tr = lambda s: s
        task.in_team_and_world = MagicMock(return_value=True)
        task.send_key = MagicMock()
        task.send_key_down = MagicMock()
        task.send_key_up = MagicMock()
        task.sleep = MagicMock()
        task.click_relative = MagicMock()
        fake_box = object()
        task.wait_book = MagicMock(return_value=fake_box)
        task.click_box = MagicMock()

        with patch('src.task.BaseWWTask.sys.platform', 'darwin'):
            result = task.openF2Book('gray_book_boss', select_tab=False)

        self.assertIs(result, fake_box)
        sent_keys = [c.args[0] for c in task.send_key.call_args_list]
        self.assertEqual(['f2', 'fn+f2'], sent_keys)
        expected_x = max(0.65, min(0.9, 1.0 - (0.409 / (1680 / 1050))))
        self.assertAlmostEqual(expected_x, task.click_relative.call_args.args[0], places=5)
        self.assertAlmostEqual(0.05, task.click_relative.call_args.args[1], places=5)

    def test_open_boss_book_scales_y_for_taller_aspect_ratios(self):
        from src.task.BaseWWTask import BaseWWTask

        def make_task(w, h):
            t = BaseWWTask.__new__(BaseWWTask)
            t._executor = SimpleNamespace(method=SimpleNamespace(width=w, height=h))
            t.log_info = MagicMock()
            t.tr = lambda s: s
            t.sleep = MagicMock()
            t.click_relative = MagicMock()
            return t

        # 16:9 keeps exact upstream coordinates and mengyan scroll click
        t16_9 = make_task(1920, 1080)
        t16_9.open_boss_book('wuyin')
        self.assertAlmostEqual(0.73, t16_9.click_relative.call_args.args[1], places=5)
        t16_9.click_relative.reset_mock()
        t16_9.open_boss_book('canxiang')
        self.assertAlmostEqual(0.83, t16_9.click_relative.call_args.args[1], places=5)
        t16_9.click_relative.reset_mock()
        t16_9.open_boss_book('mengyan')
        self.assertEqual(2, t16_9.click_relative.call_count)
        self.assertAlmostEqual(0.882, t16_9.click_relative.call_args_list[0].args[1], places=5)
        self.assertAlmostEqual(0.86, t16_9.click_relative.call_args_list[1].args[1], places=5)

        # 1512x982 (MacBook 14" 15.4:10) and 1920x1200 (16:10) scale sidebar y downward
        for w, h in ((1512, 982), (1920, 1200)):
            y_scale = (w * 9 / 16) / h
            t = make_task(w, h)
            t.open_boss_book('wuyin')
            self.assertAlmostEqual(0.73 * y_scale, t.click_relative.call_args.args[1], places=5)
            t.click_relative.reset_mock()
            t.open_boss_book('canxiang')
            self.assertAlmostEqual(0.83 * y_scale, t.click_relative.call_args.args[1], places=5)
            t.click_relative.reset_mock()
            t.open_boss_book('mengyan')
            self.assertEqual(1, t.click_relative.call_count)
            self.assertAlmostEqual(0.95 * y_scale, t.click_relative.call_args.args[1], places=5)

    def test_find_treasure_icon_covers_bottom_viewport_on_tall_aspect_ratios(self):
        from src.task.BaseWWTask import BaseWWTask

        t = BaseWWTask.__new__(BaseWWTask)
        captured = {}

        def fake_box(x, y, to_x=1, to_y=1, **kwargs):
            captured['args'] = (x, y, to_x, to_y)
            captured['kwargs'] = kwargs
            return 'box'

        t.box_of_screen = fake_box
        t.find_one = MagicMock(return_value='hit')
        self.assertEqual('hit', t.find_treasure_icon())
        self.assertGreaterEqual(captured['args'][3], 0.85)
        self.assertNotIn('vcenter', captured['kwargs'])

    def test_claim_stamina_modal_features_are_vcentered(self):
        from ok.feature.FeatureSet import adjust_coordinates

        vcenter_features = config['template_matching']['vcenter_features']
        self.assertIn('claim_stamina_sign', vcenter_features)
        self.assertIn('gem_add_stamina', vcenter_features)

        # 1512x982 (15.4:10): vcenter=True shifts claim_stamina_sign down from y=255 to y=321
        _, y_center, _, _, _ = adjust_coordinates(1284, 324, 62, 57, 1512, 982, 1920, 1080, hcenter=True, vcenter=True)
        _, y_top, _, _, _ = adjust_coordinates(1284, 324, 62, 57, 1512, 982, 1920, 1080, hcenter=True, vcenter=False)
        self.assertEqual(321, y_center)
        self.assertEqual(255, y_top)

        # 16:9 and ultrawide: vcenter is a mathematical no-op
        for w, h in ((1920, 1080), (2560, 1080)):
            _, y_vc, _, _, _ = adjust_coordinates(1284, 324, 62, 57, w, h, 1920, 1080, hcenter=True, vcenter=True)
            _, y_nvc, _, _, _ = adjust_coordinates(1284, 324, 62, 57, w, h, 1920, 1080, hcenter=True, vcenter=False)
            self.assertEqual(y_nvc, y_vc)

    def test_tacet_result_buttons_are_vcentered(self):
        from ok.feature.FeatureSet import adjust_coordinates
        from src.task.TacetTask import TacetTask

        t = TacetTask.__new__(TacetTask)
        ocr_calls = []
        t.ocr = lambda *args, **kwargs: (ocr_calls.append(args), [])[1]
        t.find_rechallenge_button()
        self.assertEqual(1, len(ocr_calls))
        self.assertLessEqual(ocr_calls[0][1], 0.78)

        t.wait_until = MagicMock(return_value=None)
        t.click_relative = MagicMock()
        t.wait_click_skip_dialog_confirm = MagicMock()
        t.rechallenge_tacet()
        t.click_relative.assert_called_once_with(0.640, 0.851, hcenter=True, vcenter=True, after_sleep=0.2)

        # On 1512x982 (15.4:10), vcenter=True maps 0.853 to y=791 (dead-center on 退出副本), vs 857 bottom-anchored
        should_width = (16 / 9) * 982
        _, y_vc, _, _, _ = adjust_coordinates(0.365 * should_width, 0.853 * 982, 0, 0, 1512, 982, should_width, 982, hcenter=True, vcenter=True)
        _, y_bot, _, _, _ = adjust_coordinates(0.365 * should_width, 0.853 * 982, 0, 0, 1512, 982, should_width, 982, hcenter=True, vcenter=False)
        self.assertEqual(791, y_vc)
        self.assertEqual(857, y_bot)

    def test_daily_task_opens_battle_pass_via_terminal_on_mac_interaction(self):
        from ok import Box
        from src.task import DailyTask as dt_mod

        class _FakeMacInteraction:
            pass

        task = dt_mod.DailyTask.__new__(dt_mod.DailyTask)
        task._executor = SimpleNamespace(interaction=_FakeMacInteraction())
        task.is_browser = MagicMock(return_value=False)
        task.send_key = MagicMock()
        task.send_key_down = MagicMock()
        task.send_key_up = MagicMock()
        task.click = MagicMock()
        task.click_relative = MagicMock()
        entry = Box(1000, 300, 120, 40, name='先约电台')
        task.wait_until = MagicMock(side_effect=[entry, True])

        with patch.object(dt_mod, 'MacInteraction', _FakeMacInteraction):
            self.assertTrue(task._open_battle_pass())

        task.send_key.assert_called_once_with('esc')
        task.send_key_down.assert_not_called()
        task.send_key_up.assert_not_called()
        task.click.assert_called_once_with(entry.center()[0], entry.y - entry.height)

    def test_garden_centered_features_are_vcentered(self):
        vcenter = config['template_matching']['vcenter_features']
        for name in (
            'garden_confirm', 'garden_continue_game', 'garden_unpause', 'garden_get_gold',
            'garden_get_purple', 'garden_not_interested_confirm',
            'garden_not_interested', 'a_garden_back',
            'garden_new_stage', 'a_garden_restart', 'garden_shop_buy', 'garden_shop_close',
            'garden_tip_close', 'the_garden_max',
        ):
            self.assertIn(name, vcenter)
        for name in ('garden_start_game', 'garden_get_skip', 'garden_get_confirm_gray'):
            self.assertNotIn(name, vcenter)

    def test_is_main_exits_garden_pause_menu_via_save_and_leave(self):
        import numpy as np
        from ok import Box, og
        from src.task.BaseWWTask import BaseWWTask

        task = BaseWWTask.__new__(BaseWWTask)
        task._executor = SimpleNamespace(frame=np.zeros((10, 10, 3), dtype=np.uint8))
        task._update_hwnd = None
        task.login_screen_visible = False
        task._main_esc_count = 0
        task.in_team_and_world = MagicMock(return_value=False)
        task.wait_login = MagicMock(return_value=False)
        task.handle_monthly_card = MagicMock(return_value=False)
        task.handle_cloud_disconnect = MagicMock(return_value=False)
        task.log_info = MagicMock()
        task.log_debug = MagicMock()
        task.back = MagicMock()
        task.click = MagicMock()
        task.click_relative = MagicMock()
        task.find_one = MagicMock(side_effect=lambda name, **_kw: Box(1070, 415, 50, 50, name='garden_unpause') if name == 'garden_unpause' else None)
        task.ocr = MagicMock(return_value=[])

        with patch.object(og, 'my_app', SimpleNamespace(logged_in=True)):
            self.assertFalse(task.is_main(esc=True))
            task.click_relative.assert_called_once_with(0.279, 0.462, hcenter=True, vcenter=True, after_sleep=2)
            task.back.assert_not_called()

            # When OCR finds 暂离并保存, click the icon directly above the caption (same row as garden_unpause)
            save_box = Box(380, 490, 90, 28, name='暂离并保存')
            task.click_relative.reset_mock()
            task.ocr = MagicMock(return_value=[save_box])
            self.assertFalse(task.is_main(esc=True))
            task.click.assert_called_once_with(save_box.center()[0], Box(1070, 415, 50, 50).center()[1], after_sleep=2)
            task.click_relative.assert_not_called()
            task.back.assert_not_called()

    def test_is_main_closes_garden_blessing_modal_after_failed_esc(self):
        import numpy as np
        from ok import Box, og
        from src.task.BaseWWTask import BaseWWTask

        task = BaseWWTask.__new__(BaseWWTask)
        task._executor = SimpleNamespace(frame=np.zeros((10, 10, 3), dtype=np.uint8))
        task._update_hwnd = None
        task.login_screen_visible = False
        task._main_esc_count = 2
        task.in_team_and_world = MagicMock(return_value=False)
        task.wait_login = MagicMock(return_value=False)
        task.handle_monthly_card = MagicMock(return_value=False)
        task.handle_cloud_disconnect = MagicMock(return_value=False)
        task.log_info = MagicMock()
        task.log_debug = MagicMock()
        task.back = MagicMock()
        task.click_relative = MagicMock()
        task.find_one = MagicMock(return_value=None)
        task.ocr = MagicMock(return_value=[Box(680, 240, 150, 40, name='幻梦祝福')])

        with patch.object(og, 'my_app', SimpleNamespace(logged_in=True)):
            self.assertFalse(task.is_main(esc=True))
        task.click_relative.assert_called_once_with(0.942, 0.056, after_sleep=1.5)
        task.back.assert_not_called()
        self.assertEqual(0, task._main_esc_count)

    def test_garden_task_expands_vertical_variance_when_out_of_ratio(self):
        from src.task.GardenTask import GardenTask

        task = GardenTask.__new__(GardenTask)
        task.garden_features = ['garden_confirm', 'garden_not_interested']
        task.garden_priority_features = []
        task.feature_exists = MagicMock(return_value=True)
        task.find_feature = MagicMock(return_value=[])

        task.out_of_ratio = MagicMock(return_value=True)
        task.find_best_garden_feature()
        task.find_feature.assert_any_call('garden_confirm', vertical_variance=0.08)
        task.find_feature.assert_any_call('garden_not_interested', vertical_variance=0.4)

        task.find_feature.reset_mock()
        task.out_of_ratio = MagicMock(return_value=False)
        task.find_best_garden_feature()
        task.find_feature.assert_any_call('garden_confirm')
        task.find_feature.assert_any_call('garden_not_interested', vertical_variance=0.4)

    def test_garden_find_best_skips_card_rarity_corners(self):
        from ok import Box
        from src.task.GardenTask import GardenTask

        task = GardenTask.__new__(GardenTask)
        task.garden_features = ['garden_get_gold', 'garden_get_purple', 'garden_shop_close']
        task.garden_priority_features = []
        task.feature_exists = MagicMock(return_value=True)
        task.out_of_ratio = MagicMock(return_value=True)
        purple = Box(1207, 251, 30, 30, confidence=0.98, name='garden_get_purple')
        close = Box(1256, 108, 30, 30, confidence=0.96, name='garden_shop_close')
        task.find_feature = MagicMock(side_effect=lambda name, **_kw: [purple] if name == 'garden_get_purple' else [close])

        best = task.find_best_garden_feature()
        self.assertIs(best, close)
        searched = [call.args[0] for call in task.find_feature.call_args_list]
        self.assertNotIn('garden_get_gold', searched)
        self.assertNotIn('garden_get_purple', searched)

    def test_garden_get_skip_clicks_card_body_and_falls_back_to_skip(self):
        import numpy as np
        from ok import Box
        from src.task.GardenTask import GardenTask

        task = GardenTask.__new__(GardenTask)
        task._executor = SimpleNamespace(method=SimpleNamespace(width=1512, height=982))
        task.sleep = MagicMock()
        task.log_info = MagicMock()
        task.tr = lambda s: s
        task.out_of_ratio = MagicMock(return_value=True)
        task.click = MagicMock()
        task.click_relative = MagicMock()
        task._click_garden_box = MagicMock()

        skip_box = Box(785, 789, 50, 63, name='garden_get_skip')
        gold_box = Box(829, 202, 28, 58, confidence=0.92, name='garden_get_gold')
        bg_purple = Box(94, 159, 50, 61, confidence=0.883, name='garden_get_purple')

        # 1) Valid gold match inside card header region clicks portrait/header band (cy + 0.04*h)
        task.find_feature = MagicMock(side_effect=lambda name, **_kw: [gold_box] if name == 'garden_get_gold' else [])
        ret = task._handle_garden_get_skip(skip_box, 1)
        self.assertEqual(1, ret)
        expected_x = gold_box.center()[0] - int(gold_box.width * 1.5)
        expected_y = gold_box.center()[1] + int(982 * 0.04)
        task.click.assert_called_once_with(expected_x, expected_y, after_sleep=1)
        task._click_garden_box.assert_called_once_with('garden_get_confirm_gray')

        # 2) Far-left blurred background false positive for purple is rejected -> clicks card 2 slot
        task.click.reset_mock()
        task.click_relative.reset_mock()
        task._click_garden_box.reset_mock()
        task.find_feature = MagicMock(side_effect=lambda name, **_kw: [bg_purple] if name == 'garden_get_purple' else [])
        ret = task._handle_garden_get_skip(skip_box, 1)
        self.assertEqual(1, ret)
        task.click.assert_not_called()
        task.click_relative.assert_called_once_with(*GardenTask.GARDEN_CARD_SLOTS[1], hcenter=True, vcenter=True, after_sleep=1)
        task._click_garden_box.assert_called_once_with('garden_get_confirm_gray')

        # 3) BGR color sanity rejects blue-header gold & grey-bg purple, accepts true gold/purple
        frame = np.zeros((982, 1512, 3), dtype=np.uint8)
        blue_box = Box(359, 207, 28, 47, confidence=0.83, name='garden_get_gold')
        grey_box = Box(354, 201, 50, 61, confidence=0.86, name='garden_get_purple')
        true_gold = Box(490, 207, 28, 47, confidence=0.81, name='garden_get_gold')
        true_purple = Box(1100, 201, 50, 61, confidence=0.82, name='garden_get_purple')
        frame[207:254, 359:387] = (230, 180, 120)     # blue card header
        frame[201:262, 354:404] = (175, 175, 175)     # grey background
        frame[207:254, 490:518] = (110, 204, 248)     # true gold header
        frame[201:262, 1100:1150] = (225, 156, 197)   # true purple header
        task._executor.frame = frame
        self.assertFalse(task._is_valid_card_rarity_match(blue_box, 'gold'))
        self.assertFalse(task._is_valid_card_rarity_match(grey_box, 'purple'))
        self.assertTrue(task._is_valid_card_rarity_match(true_gold, 'gold'))
        self.assertTrue(task._is_valid_card_rarity_match(true_purple, 'purple'))
        del task._executor.frame

        # 4) Retry 2 tries card 1 slot instead of re-clicking the same card
        task.click.reset_mock()
        task.click_relative.reset_mock()
        task._click_garden_box.reset_mock()
        ret = task._handle_garden_get_skip(skip_box, 2)
        self.assertEqual(2, ret)
        task.click_relative.assert_called_once_with(*GardenTask.GARDEN_CARD_SLOTS[0], hcenter=True, vcenter=True, after_sleep=1)
        task._click_garden_box.assert_called_once_with('garden_get_confirm_gray')

        # 5) After 2 failed confirms (retry 3), click skip directly and reset counter
        task.click.reset_mock()
        task.click_relative.reset_mock()
        task._click_garden_box.reset_mock()
        ret = task._handle_garden_get_skip(skip_box, 3)
        self.assertEqual(0, ret)
        task.click.assert_called_once_with(skip_box, after_sleep=1)
        task._click_garden_box.assert_not_called()

    def test_garden_shop_buys_relics_and_echoes_then_closes(self):
        from ok import Box
        from src.task.GardenTask import GardenTask

        task = GardenTask.__new__(GardenTask)
        task.out_of_ratio = MagicMock(return_value=True)
        task.click_relative = MagicMock()
        task.click = MagicMock()
        task.log_info = MagicMock()
        task.tr = lambda s: s

        buy_box = Box(1102, 612, 34, 75, confidence=0.99, name='garden_shop_buy')
        close_box = Box(1256, 108, 30, 29, confidence=0.96, name='garden_shop_close')
        buy_seq = [buy_box, None, buy_box, None, None, None]
        task.find_one = MagicMock(side_effect=lambda name, **_kw: buy_seq.pop(0) if name == 'garden_shop_buy' else close_box)

        task._handle_garden_shop()
        self.assertEqual(len(GardenTask.GARDEN_SHOP_SLOTS), task.click_relative.call_count)
        self.assertEqual(
            GardenTask.GARDEN_SHOP_SLOTS[0],
            task.click_relative.call_args_list[0].args,
        )
        self.assertEqual([buy_box, buy_box, close_box], [c.args[0] for c in task.click.call_args_list])

        # Stops early when shop closes / overlay replaces shop mid-loop
        task.click_relative.reset_mock()
        task.click.reset_mock()
        task.find_one = MagicMock(side_effect=lambda name, **_kw: buy_box if name == 'garden_shop_buy' else None)
        task._handle_garden_shop()
        self.assertEqual(1, task.click_relative.call_count)
        task.click.assert_called_once_with(buy_box, after_sleep=0.6)

    def test_do_walk_to_box_recenters_when_x_drifts_far(self):
        from ok import Box
        from src.task.BaseWWTask import BaseWWTask

        task = BaseWWTask.__new__(BaseWWTask)
        task.wait_until = MagicMock(return_value=True)
        task.next_frame = MagicMock()
        task.width_of_screen = lambda p: int(p * 1000)
        task.height_of_screen = lambda p: int(p * 1000)
        task.find_one = MagicMock(return_value=False)
        task.sleep = MagicMock()
        task.send_key_up = MagicMock()
        keys_down = []
        task.send_key_down = lambda k: keys_down.append(k)

        # First frame centered (x=500 -> 'w'), second frame drifted far right (x=700 -> recenter 'd')
        targets = iter([Box(495, 300, 10, 10), Box(695, 300, 10, 10)])
        clock = {'t': 0.0}

        def fake_time():
            return clock['t']

        def fake_find():
            try:
                return next(targets)
            except StopIteration:
                clock['t'] = 999.0
                return None

        with patch('src.task.BaseWWTask.time.time', side_effect=fake_time):
            task.do_walk_to_box(fake_find, time_out=10, end_condition=lambda: False, x_threshold=0.07)

        self.assertEqual(['w', 'd'], keys_down[:2])

    def test_ww_one_time_task_activates_mac_interaction(self):
        import src.task.WWOneTimeTask as ww_one_time

        class _FakeMacInteraction:
            def __init__(self):
                self.activated = False

            def activate(self):
                self.activated = True

        fake_interaction = _FakeMacInteraction()

        class _Dummy(ww_one_time.WWOneTimeTask):
            def __init__(self):
                self.executor = SimpleNamespace(
                    get_task_by_class=lambda _cls: SimpleNamespace(run=lambda: None),
                    interaction=fake_interaction,
                )

            def sleep(self, _secs):
                pass

        with patch.object(ww_one_time, 'MacInteraction', _FakeMacInteraction):
            _Dummy().run()
        self.assertTrue(fake_interaction.activated)

    def test_combat_check_non_windows_cursor_fallback(self):
        if sys.platform == 'win32':
            self.skipTest('Non-Windows cursor fallback test')
        from src.combat import CombatCheck

        with patch('ok.util.cursor.get_cursor_pos', return_value=(111, 222)) as mock_get, \
                patch('ok.util.cursor.set_cursor_pos') as mock_set:
            self.assertEqual((111, 222), CombatCheck.win32api.GetCursorPos())
            CombatCheck.win32api.SetCursorPos((333, 444))
            mock_get.assert_called_once()
            mock_set.assert_called_once_with(333, 444)

    def test_multi_account_tasks_safe_on_non_windows(self):
        from src.task.MultiAccountConfigTask import MultiAccountConfigTask
        from src.task.MultiAccountDailyTask import MultiAccountDailyTask

        if sys.platform != 'win32':
            import src.task.MultiAccountConfigTask as mact
            import src.task.MultiAccountDailyTask as madt
            self.assertIsNone(mact.win32api)
            self.assertIsNone(madt.win32con)
            self.assertIsNone(madt.win32gui)
            self.assertIsNone(madt.win32process)
            self.assertIsNone(madt._SendMessageW)

        fake_executor = MagicMock()
        fake_executor.config_folder = tempfile.gettempdir()
        fake_executor.global_config = MagicMock()
        fake_executor.global_config.get_config.return_value = {}
        daily = MultiAccountDailyTask(executor=fake_executor, app=MagicMock())
        cfg_task = MultiAccountConfigTask(executor=fake_executor, app=MagicMock())
        self.assertIsNotNone(daily)
        self.assertIsNotNone(cfg_task)

    def test_monitor_cloud_cursor_skipped_on_non_windows(self):
        from src import cloud_input

        with patch.object(cloud_input.sys, 'platform', 'darwin'), \
                patch.object(cloud_input.threading, 'Thread') as mock_thread:
            cloud_input.monitor_cloud_cursor(threading.Event())
        mock_thread.assert_not_called()

    def test_esc_world_confirm_retries_esc_until_confirm_appears(self):
        from ok import CannotFindException
        from src.Labels import Labels
        from src.task.BaseWWTask import BaseWWTask

        def make_task(find_results):
            task = BaseWWTask.__new__(BaseWWTask)
            task.tr = lambda s: s
            task.send_key = MagicMock()
            task.click = MagicMock()
            task.wait_in_team_and_world = MagicMock()
            responses = list(find_results)

            def fake_find_one(label):
                if label != Labels.confirm_btn_hcenter_vcenter:
                    return None
                return responses.pop(0) if responses else None

            def fake_wait_until(condition, time_out=0, post_action=None, raise_if_not_found=False, **_kwargs):
                for _ in range(3):
                    result = condition()
                    if result:
                        return result
                    if post_action is not None:
                        post_action()
                return None

            task.find_one = MagicMock(side_effect=fake_find_one)
            task.wait_until = MagicMock(side_effect=fake_wait_until)
            return task

        confirm_box = object()

        # Case 1: button present after first esc
        t1 = make_task([confirm_box])
        t1.esc_world_confirm(send_esc=True)
        t1.send_key.assert_called_once_with('esc', after_sleep=1)
        t1.click.assert_called_once_with(confirm_box, after_sleep=2)
        t1.wait_in_team_and_world.assert_called_once_with(time_out=120)

        # Case 2: first esc swallowed, second esc brings up confirm button
        t2 = make_task([None, confirm_box])
        t2.esc_world_confirm(send_esc=True)
        self.assertEqual(2, t2.send_key.call_count)
        for call_args in t2.send_key.call_args_list:
            self.assertEqual(('esc',), call_args.args)
            self.assertEqual({'after_sleep': 1}, call_args.kwargs)
        t2.click.assert_called_once_with(confirm_box, after_sleep=2)
        t2.wait_in_team_and_world.assert_called_once_with(time_out=120)

        # Case 3: button never appears -> raises CannotFindException without waiting in world
        t3 = make_task([])
        with self.assertRaises(CannotFindException):
            t3.esc_world_confirm(send_esc=True)
        t3.wait_in_team_and_world.assert_not_called()

        # Case 4: send_esc=False -> no esc / no wait_until, clicks confirm directly
        t4 = make_task([confirm_box])
        t4.esc_world_confirm(send_esc=False)
        t4.send_key.assert_not_called()
        t4.wait_until.assert_not_called()
        t4.click.assert_called_once_with(confirm_box, after_sleep=2)
        t4.wait_in_team_and_world.assert_called_once_with(time_out=120)

    def test_esc_cancel_retries_esc_until_cancel_appears(self):
        from ok import CannotFindException
        from src.Labels import Labels
        from src.task.BaseWWTask import BaseWWTask

        def make_task(find_results):
            task = BaseWWTask.__new__(BaseWWTask)
            task.tr = lambda s: s
            task.send_key = MagicMock()
            task.click = MagicMock()
            task.wait_in_team_and_world = MagicMock()
            responses = list(find_results)

            def fake_find_one(label):
                if label != Labels.cancel_button_hcenter_vcenter:
                    return None
                return responses.pop(0) if responses else None

            def fake_wait_until(condition, time_out=0, post_action=None, raise_if_not_found=False, **_kwargs):
                for _ in range(3):
                    result = condition()
                    if result:
                        return result
                    if post_action is not None:
                        post_action()
                return None

            task.find_one = MagicMock(side_effect=fake_find_one)
            task.wait_until = MagicMock(side_effect=fake_wait_until)
            return task

        cancel_box = object()

        # Case 1: button present after first esc
        t1 = make_task([cancel_box])
        t1.esc_cancel(send_esc=True)
        t1.send_key.assert_called_once_with('esc', after_sleep=1)
        t1.click.assert_called_once_with(cancel_box, after_sleep=2)
        t1.wait_in_team_and_world.assert_called_once_with(time_out=120)

        # Case 2: first esc swallowed, second esc brings up cancel button
        t2 = make_task([None, cancel_box])
        t2.esc_cancel(send_esc=True)
        self.assertEqual(2, t2.send_key.call_count)
        for call_args in t2.send_key.call_args_list:
            self.assertEqual(('esc',), call_args.args)
            self.assertEqual({'after_sleep': 1}, call_args.kwargs)
        t2.click.assert_called_once_with(cancel_box, after_sleep=2)
        t2.wait_in_team_and_world.assert_called_once_with(time_out=120)

        # Case 3: button never appears -> raises CannotFindException without waiting in world
        t3 = make_task([])
        with self.assertRaises(CannotFindException):
            t3.esc_cancel(send_esc=True)
        t3.wait_in_team_and_world.assert_not_called()

        # Case 4: send_esc=False -> no esc / no wait_until, clicks cancel directly
        t4 = make_task([cancel_box])
        t4.esc_cancel(send_esc=False)
        t4.send_key.assert_not_called()
        t4.wait_until.assert_not_called()
        t4.click.assert_called_once_with(cancel_box, after_sleep=2)
        t4.wait_in_team_and_world.assert_called_once_with(time_out=120)

    def test_exit_tacet_reward_uses_ocr_with_relative_fallback(self):
        from src.task.BaseWWTask import EXIT_DOMAIN_TEXT
        from src.task.TacetTask import TacetTask

        exit_btn = object()

        t_ocr = TacetTask.__new__(TacetTask)
        t_ocr.ocr = MagicMock(return_value=[exit_btn])
        t_ocr.wait_until = lambda condition, **kwargs: condition()
        t_ocr.click = MagicMock()
        t_ocr.click_relative = MagicMock()
        t_ocr.exit_tacet_reward()
        t_ocr.ocr.assert_called_once_with(0.25, 0.76, 0.48, 0.90, match=EXIT_DOMAIN_TEXT)
        t_ocr.click.assert_called_once_with(exit_btn, after_sleep=0.2)
        t_ocr.click_relative.assert_not_called()

        t_fb = TacetTask.__new__(TacetTask)
        t_fb.ocr = MagicMock(return_value=[])
        t_fb.wait_until = lambda condition, **kwargs: condition()
        t_fb.click = MagicMock()
        t_fb.click_relative = MagicMock()
        t_fb.exit_tacet_reward()
        t_fb.ocr.assert_called_once_with(0.25, 0.76, 0.48, 0.90, match=EXIT_DOMAIN_TEXT)
        t_fb.click.assert_not_called()
        t_fb.click_relative.assert_called_once_with(0.365, 0.853, hcenter=True, vcenter=True)

    def test_forgery_selects_domain_by_name_and_skips_extra_click_on_team_screen(self):
        from src.task.ForgeryTask import ForgeryTask

        task = ForgeryTask.__new__(ForgeryTask)
        task.structure = [5, 5, 5, 5, 5]
        task.total_number = 25
        task.teleport_timeout = 100
        task._executor = SimpleNamespace(
            device_manager=SimpleNamespace(hwnd_window=None),
            method=SimpleNamespace(width=1512, height=982),
        )
        task.is_browser = MagicMock(return_value=False)
        task.open_boss_book = MagicMock()
        task.info_set = MagicMock()
        task.sleep = MagicMock()
        task.scroll_relative = MagicMock()
        task.click = MagicMock()
        task.click_relative = MagicMock()
        task.click_on_book_target = MagicMock()
        task.click_team_challenge = MagicMock()
        task.wait_in_team_and_world = MagicMock()
        task._wait_book_destination = MagicMock(return_value=True)
        task.find_one = MagicMock(return_value=object())

        title_box = SimpleNamespace(y=500, height=30)
        other_btn = SimpleNamespace(y=300, height=40)
        row_btn = SimpleNamespace(y=495, height=40)
        task.ocr = MagicMock(side_effect=[[], [title_box]])
        task._book_proceed_buttons = MagicMock(return_value=[other_btn, row_btn])

        with patch.object(ForgeryTask, 'game_lang', new='zh_CN'):
            task.teleport_into_domain(6)

        task.scroll_relative.assert_called_once_with(0.50, 0.35, -6)
        task.click.assert_called_once_with(row_btn, after_sleep=1)
        task._wait_book_destination.assert_called_once_with(6, [5, 5, 5, 5, 5])
        task.click_on_book_target.assert_not_called()
        task.click_team_challenge.assert_called_once()
        task.wait_in_team_and_world.assert_called_once_with(time_out=100)


class TestQtV3UISmoke(unittest.TestCase):
    def test_construct_and_teardown_v3_widgets(self):
        _get_or_create_qapp()
        from ok import og
        from ok.ui.qt.debug.diagnosis_page import DiagnosisPage
        from ok.ui.qt.settings.settings_page import SettingsPage
        from ok.ui.qt.shell.connection import ConnectionPopover
        from ok.ui.qt.shell.run_bar import RunBar
        from ok.util.config import Config
        from ok.util.GlobalConfig import GlobalConfig
        from PySide6.QtWidgets import QWidget

        with tempfile.TemporaryDirectory() as tmpdir, patch.object(Config, 'config_folder', tmpdir):
            gc = GlobalConfig(config['global_configs'])
            old_executor = getattr(og, 'executor', None)
            old_dm = getattr(og, 'device_manager', None)
            old_app = getattr(og, 'app', None)
            old_config = getattr(og, 'config', None)

            fake_dm = MagicMock()
            fake_dm.get_devices.return_value = []
            fake_dm.get_preferred_device.return_value = {
                'nick': 'Wuthering Waves',
                'device': 'macos',
                'connected': False,
                'width': 1280,
                'height': 720,
                'resolution': '1280x720',
                'ime': None,
            }
            fake_dm.capture_method = None
            fake_dm.interaction = None
            fake_dm.config = {'preferred': None, 'capture': None, 'interaction': None}
            fake_dm.available_capture_methods.return_value = ['MacCapture']
            fake_dm.available_interaction_methods.return_value = ['Mac']

            fake_executor = MagicMock()
            fake_executor.global_config = gc
            fake_executor.basic_options = gc.get_config(basic_config_option)
            fake_executor.config = config
            fake_executor.device_manager = fake_dm
            fake_executor.current_task = None
            fake_executor.current_job = None
            fake_executor.paused = True
            fake_executor.get_all_tasks.return_value = []
            fake_executor.get_task_queue.return_value = []
            fake_executor.get_scheduled_tasks.return_value = []

            og.executor = fake_executor
            og.device_manager = fake_dm
            og.config = config

            from ok.util.handler import ExitEvent
            exit_event = ExitEvent()
            parent = QWidget()
            widgets = []
            try:
                popover = ConnectionPopover(parent)
                widgets.append(popover)
                run_bar = RunBar(exit_event, parent)
                widgets.append(run_bar)
                diagnosis = DiagnosisPage(exit_event, debug=True, parent=parent)
                widgets.append(diagnosis)
                settings = SettingsPage(parent)
                widgets.append(settings)
                self.assertTrue(
                    any(section.has_key('Mute Game while in Background') for section in settings.sections),
                    'SettingsPage must expose "Mute Game while in Background"',
                )
            finally:
                exit_event.set()
                for w in reversed(widgets):
                    timer = getattr(w, 'timer', None)
                    if timer is not None:
                        timer.stop()
                    w.close()
                    w.deleteLater()
                parent.close()
                parent.deleteLater()
                og.executor = old_executor
                og.device_manager = old_dm
                og.app = old_app
                og.config = old_config


if __name__ == '__main__':
    unittest.main()
