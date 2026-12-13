"""Window sizing, screen clamping, splitter scaling, and state persistence tests."""
import importlib.util
from pathlib import Path
import sys
import types
import unittest

root = Path(__file__).parent
package = types.ModuleType('_window_fit_tests')
package.__path__ = [str(root)]
sys.modules['_window_fit_tests'] = package
spec = importlib.util.spec_from_file_location('_window_fit_tests.window_fit', root / 'window_fit.py')
module = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = module
spec.loader.exec_module(module)
window_fit = module


class FitWindowTests(unittest.TestCase):
    def test_desired_size_fitting_screen_centers_over_parent(self):
        result = window_fit.fit_window(
            desired_size=(820, 720),
            minimum_size=(560, 420),
            available_rect=(0, 0, 1920, 1040),
            frame_margins=(16, 48),
            parent_rect=(200, 100, 1200, 800),
        )
        self.assertEqual(result['size'], (820, 720))
        self.assertEqual(result['minimum_size'], (560, 420))
        # Outer window is (820+16, 720+48) = (836, 768) centered on parent (200..1400, 100..900)
        # Parent center = (800, 500) -> top-left = (800 - 418, 500 - 384) = (382, 116)
        self.assertEqual(result['position'], (382, 116))

    def test_oversized_dialog_and_minimum_clamp_to_small_screen_with_frame_margins(self):
        # e.g., 1920x1080 at 150% DPI -> 1280x680 available, or smaller 800x500 logical area
        result = window_fit.fit_window(
            desired_size=(1040, 720),
            minimum_size=(820, 540),
            available_rect=(0, 0, 800, 500),
            frame_margins=(16, 48),
            parent_rect=(0, 0, 800, 500),
        )
        # Max client area inside 800x500 with (16, 48) frame margins is (784, 452)
        self.assertEqual(result['size'], (784, 452))
        self.assertEqual(result['minimum_size'], (784, 452))
        self.assertEqual(result['position'], (0, 0))

    def test_offscreen_parent_still_clamps_dialog_inside_available_screen(self):
        # Secondary monitor positioned to the left of primary with negative x coordinates
        result = window_fit.fit_window(
            desired_size=(820, 720),
            minimum_size=(560, 420),
            available_rect=(-1280, 40, 1280, 680),
            frame_margins=(16, 48),
            parent_rect=(-200, 500, 600, 400),
        )
        # Max client height = 680 - 48 = 632 -> clamped size (820, 632)
        self.assertEqual(result['size'], (820, 632))
        self.assertEqual(result['minimum_size'], (560, 420))
        # Outer width = 836 -> max x = -1280 + 1280 - 836 = -836
        # Outer height = 680 -> clamped y = 40
        self.assertEqual(result['position'], (-836, 40))

    def test_desired_smaller_than_minimum_raises_to_clamped_minimum(self):
        result = window_fit.fit_window(
            desired_size=(200, 150),
            minimum_size=(640, 460),
            available_rect=(0, 0, 1920, 1040),
            frame_margins=(16, 48),
        )
        self.assertEqual(result['size'], (640, 460))
        self.assertEqual(result['minimum_size'], (640, 460))
        # Centered in available_rect: outer (656, 508) -> ((1920-656)//2, (1040-508)//2) = (632, 266)
        self.assertEqual(result['position'], (632, 266))

    def test_malformed_desired_size_falls_back_to_default_size(self):
        result = window_fit.fit_window(
            desired_size=None,
            minimum_size=(560, 420),
            available_rect=(0, 0, 1920, 1040),
            frame_margins=(16, 48),
            default_size=(820, 720),
        )
        self.assertEqual(result['size'], (820, 720))


class ScaleSplitTests(unittest.TestCase):
    def test_scales_saved_proportions_up_and_down(self):
        self.assertEqual(window_fit.scale_split([400, 600], 2000), [800, 1200])
        self.assertEqual(window_fit.scale_split([400, 600], 750), [300, 450])

    def test_invalid_or_collapsed_saved_split_falls_back_to_default_ratio(self):
        # Default [400, 640] has ratio 400 / 1040 = 5 / 13 -> at 1300px: [500, 800]
        self.assertEqual(window_fit.scale_split(None, 1300, default_split=(400, 640)), [500, 800])
        self.assertEqual(window_fit.scale_split([0, 0], 1300, default_split=(400, 640)), [500, 800])
        self.assertEqual(window_fit.scale_split([400], 1300, default_split=(400, 640)), [500, 800])

    def test_non_positive_total_width_returns_default_split(self):
        self.assertEqual(window_fit.scale_split([300, 700], 0, default_split=(400, 640)), [400, 640])


class RecordWindowStateTests(unittest.TestCase):
    def test_normal_close_records_size_and_clears_maximized(self):
        original = {'results_size': [1040, 720], 'results_maximized': True, 'other': 1}
        updated = window_fit.record_window_state(
            original, 'results_size', 'results_maximized',
            normal_size=(960, 680), is_maximized=False,
        )
        self.assertEqual(updated['results_size'], [960, 680])
        self.assertIs(updated['results_maximized'], False)
        self.assertEqual(updated['other'], 1)
        # Input dict is not mutated.
        self.assertEqual(original['results_size'], [1040, 720])
        self.assertIs(original['results_maximized'], True)

    def test_maximized_close_preserves_existing_normal_size_when_none_provided(self):
        original = {'main_size': [820, 700]}
        updated = window_fit.record_window_state(
            original, 'main_size', 'main_maximized',
            normal_size=None, is_maximized=True,
        )
        self.assertEqual(updated['main_size'], [820, 700])
        self.assertIs(updated['main_maximized'], True)

    def test_maximized_close_records_tracked_normal_size_if_valid(self):
        original = {'results_size': [1040, 720]}
        updated = window_fit.record_window_state(
            original, 'results_size', 'results_maximized',
            normal_size=(1120, 760), is_maximized=True,
        )
        self.assertEqual(updated['results_size'], [1120, 760])
        self.assertIs(updated['results_maximized'], True)

    def test_minimized_close_does_not_overwrite_size_with_invalid_dimensions(self):
        original = {'results_size': [1040, 720], 'results_maximized': False}
        updated = window_fit.record_window_state(
            original, 'results_size', 'results_maximized',
            normal_size=(0, 0), is_maximized=False,
        )
        self.assertEqual(updated['results_size'], [1040, 720])
        self.assertIs(updated['results_maximized'], False)

    def test_minimized_close_saves_valid_tracked_normal_size(self):
        original = {'results_size': [1040, 720], 'results_maximized': False}
        updated = window_fit.record_window_state(
            original, 'results_size', 'results_maximized',
            normal_size=(900, 620), is_maximized=False,
        )
        self.assertEqual(updated['results_size'], [900, 620])
        self.assertIs(updated['results_maximized'], False)


if __name__ == '__main__':
    unittest.main()
