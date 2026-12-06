"""Host-side tests for the Drum Mode LED mapping logic."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent.parent / "ableton" / "APC_mini_Drum"
sys.path.insert(0, str(SCRIPT_DIR))

import drum_feedback as df  # noqa: E402


class DrumFeedbackTests(unittest.TestCase):
    def test_pad_indices_are_bottom_left_first(self):
        indices = df.drum_pad_indices()
        self.assertEqual(len(indices), 16)
        self.assertEqual(indices[0], (7, 0))   # bottom-left
        self.assertEqual(indices[3], (7, 3))   # bottom-right
        self.assertEqual(indices[4], (6, 0))   # next row up
        self.assertEqual(indices[15], (4, 3))  # top-right of the 4x4
        self.assertEqual(len(set(indices)), 16)

    def test_led_precedence(self):
        self.assertEqual(df.pad_led_value(False, False), df.PAD_EMPTY)
        self.assertEqual(df.pad_led_value(True, False), df.PAD_LOADED)
        self.assertEqual(df.pad_led_value(True, True), df.PAD_SELECTED)
        self.assertEqual(df.pad_led_value(False, True), df.PAD_SELECTED)

    def test_is_drum_rack_device(self):
        class NonDrum:
            @property
            def drum_pads(self):
                raise RuntimeError("Only drum racks can have pads!")

        class Drum:
            drum_pads = []

        class Missing:
            pass

        self.assertFalse(df.is_drum_rack_device(NonDrum()))
        self.assertTrue(df.is_drum_rack_device(Drum()))
        self.assertFalse(df.is_drum_rack_device(Missing()))


if __name__ == "__main__":
    unittest.main()
