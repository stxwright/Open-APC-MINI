"""Host-side simulation of the APC_mini_Drum remote script.

Runs the real remote script against fake Live LOM objects and fake LED
elements.  This lets us assert exactly which LED values would be sent without
Live, the APC, or a human looking at pads.
"""

from __future__ import annotations

import contextlib
import importlib.util
import sys
import types
import unittest
from pathlib import Path

SCRIPT_DIR = (
    Path(__file__).resolve().parent.parent / "ableton" / "APC_mini_Drum"
)


class FakeButton:
    def __init__(self, *args, **kwargs):
        self.identifier = args[3] if len(args) > 3 else kwargs.get("identifier")
        self.name = kwargs.get("name")
        self.listeners = []
        self.calls = []
        self.effective = []
        self._last = None

    def add_value_listener(self, listener):
        self.listeners.append(listener)

    def remove_value_listener(self, listener):
        if listener in self.listeners:
            self.listeners.remove(listener)

    def send_value(self, value, force=False):
        self.calls.append((value, force))
        if force or self._last != value:
            self._last = value
            self.effective.append(value)

    def receive_value(self, value):
        for listener in list(self.listeners):
            listener(value)


class FakeMatrix:
    """Mimics ButtonMatrixElement's three-argument send_value."""

    def __init__(self, rows):
        self.rows = rows

    def send_value(self, row, column, value):
        self.rows[row][column].send_value(value)


class FakeSlider:
    """SliderElement has send_value too, but no LED and no cache."""

    def __init__(self):
        self.calls = []

    def send_value(self, value):
        self.calls.append(value)


class FakeTask:
    def __init__(self, *args, **kwargs):
        self.killed = False

    def kill(self):
        self.killed = True


class FakeTaskGroup:
    def __init__(self):
        self.tasks = []

    def add(self, task):
        self.tasks.append(task)
        return task

    def remove(self, task):
        self.tasks.remove(task)

    def update(self):
        for task in list(self.tasks):
            if not task.killed:
                task.do_update(0)


class FakeSession:
    def __init__(self):
        self.enabled = True
        self.updates = 0

    def set_enabled(self, enabled):
        self.enabled = bool(enabled)

    def update(self):
        self.updates += 1


class FakeStockAPC:
    def __init__(self, c_instance):
        self._c_instance = c_instance
        self._matrix_buttons = [
            [FakeButton(True, 0, 0, row * 8 + col) for col in range(8)]
            for row in range(8)
        ]
        self._scene_launch_buttons = [
            FakeButton(True, 0, 0, 112 + index) for index in range(8)
        ]
        self._shift_button = FakeButton(True, 0, 0, 98)
        self.slider = FakeSlider()
        self.controls = (
            [FakeMatrix(self._matrix_buttons)]
            + [button for row in self._matrix_buttons for button in row]
            + self._scene_launch_buttons
            + [self._shift_button, self.slider]
        )
        self._session = FakeSession()
        self._task_group = FakeTaskGroup()
        self.logs = []
        self.midi_out = []
        self.disconnected = None

    def _send_midi(self, data):
        self.midi_out.append(bytes(data))

    def song(self):
        return self._c_instance.song()

    def log_message(self, message):
        self.logs.append(message)

    def component_guard(self):
        return contextlib.nullcontext()

    def register_disconnectable(self, disconnectable):
        self.disconnected = disconnectable

    def request_rebuild_midi_map(self):
        pass

    def disconnect(self):
        pass


class FakePad:
    def __init__(self, note):
        self.note = note
        self.chains = []


class FakeRackView:
    def __init__(self):
        self.selected_drum_pad = None


class FakeRack:
    can_have_drum_pads = True

    def __init__(self, name="Test Rack"):
        self.name = name
        self.drum_pads = [FakePad(note) for note in range(128)]
        self.view = FakeRackView()


class FakeOtherDevice:
    can_have_drum_pads = False

    @property
    def drum_pads(self):
        raise RuntimeError("Only drum racks can have pads!")


class FakeTrack:
    def __init__(self, devices):
        self.devices = devices


class FakeClip:
    def __init__(self, root=0, intervals=(0, 2, 4, 5, 7, 9, 11), midi=True, scale_mode=True):
        self.root_note = root
        self.scale_intervals = intervals
        self.is_midi_clip = midi
        self.scale_mode = scale_mode


class FakeClipSlot:
    def __init__(self, clip=None):
        self.clip = clip


class FakeSongView:
    def __init__(self, track):
        self.selected_track = track
        self.detail_clip = None
        self.highlighted_clip_slot = None


class FakeSong:
    def __init__(self, track):
        self.view = FakeSongView(track)
        self.scale_mode = True
        self.root_note = 0
        self.scale_intervals = (0, 2, 4, 5, 7, 9, 11)


class FakeCInstance:
    def __init__(self, song):
        self._song = song

    def song(self):
        return self._song


def _install_framework_stubs():
    apc_pkg = types.ModuleType("APC_mini")
    apc_pkg.__path__ = []
    apc_mod = types.ModuleType("APC_mini.APC_mini")
    apc_mod.APC_mini = FakeStockAPC

    fw = types.ModuleType("_Framework")
    fw.__path__ = []

    button_mod = types.ModuleType("_Framework.ButtonElement")
    button_mod.ButtonElement = FakeButton
    matrix_mod = types.ModuleType("_Framework.ButtonMatrixElement")
    matrix_mod.ButtonMatrixElement = FakeMatrix

    cap_mod = types.ModuleType("_Framework.Capabilities")
    for name in (
        "CONTROLLER_ID_KEY",
        "NOTES_CC",
        "PORTS_KEY",
        "REMOTE",
        "SCRIPT",
    ):
        setattr(cap_mod, name, name)
    cap_mod.controller_id = lambda **kwargs: kwargs
    cap_mod.inport = lambda **kwargs: kwargs
    cap_mod.outport = lambda **kwargs: kwargs

    input_mod = types.ModuleType("_Framework.InputControlElement")
    input_mod.MIDI_CC_TYPE = 0

    layer_mod = types.ModuleType("_Framework.Layer")

    class Layer:
        def __init__(self, **kwargs):
            self.kwargs = kwargs

    class SimpleLayerOwner:
        def __init__(self, layer=None):
            self.layer = layer

    layer_mod.Layer = Layer
    layer_mod.SimpleLayerOwner = SimpleLayerOwner

    task_mod = types.ModuleType("_Framework.Task")
    task_mod.Task = FakeTask

    for name, module in (
        ("APC_mini", apc_pkg),
        ("APC_mini.APC_mini", apc_mod),
        ("_Framework", fw),
        ("_Framework.ButtonElement", button_mod),
        ("_Framework.ButtonMatrixElement", matrix_mod),
        ("_Framework.Capabilities", cap_mod),
        ("_Framework.InputControlElement", input_mod),
        ("_Framework.Layer", layer_mod),
        ("_Framework.Task", task_mod),
    ):
        sys.modules[name] = module


def _load_script():
    package_name = "apc_drum_host_sim"
    spec = importlib.util.spec_from_file_location(
        package_name,
        SCRIPT_DIR / "__init__.py",
        submodule_search_locations=[str(SCRIPT_DIR)],
    )
    assert spec is not None and spec.loader is not None
    package = importlib.util.module_from_spec(spec)
    sys.modules[package_name] = package
    spec.loader.exec_module(package)
    return package


_install_framework_stubs()
SCRIPT = _load_script()


class HostSimulationTests(unittest.TestCase):
    def make_script(self):
        self.rack = FakeRack()
        self.track = FakeTrack([self.rack])
        self.song = FakeSong(self.track)
        self.c_instance = FakeCInstance(self.song)
        self.script = SCRIPT.APC_mini_Drum(self.c_instance)
        return self.script

    def enter(self):
        self.script._on_drum_mode_cc(127)

    def test_non_drum_device_before_rack_does_not_crash(self):
        self.make_script()
        self.track.devices = [FakeOtherDevice(), self.rack]
        self.rack.drum_pads[36].chains.append(object())
        self.rack.view.selected_drum_pad = self.rack.drum_pads[36]

        self.enter()

        self.assertTrue(self.script._drum_mode)
        self.assertFalse(self.script._session.enabled)
        self.assertIsNotNone(self.script._drum_poll)
        self.assertEqual(self.script._drum_buttons[0].effective[-1], 3)

    def test_track_with_only_non_drum_device_is_safe(self):
        self.make_script()
        self.track.devices = [FakeOtherDevice()]

        self.enter()
        self.script._poll_drum()

        self.assertIsNone(self.script._drum_rack)
        self.assertTrue(all(button.effective[-1] == 0 for button in self.script._drum_buttons))

    def test_poll_forces_chain_change_even_with_stale_send_cache(self):
        self.make_script()
        self.enter()
        button = self.script._drum_buttons[2]
        button._last = 0  # pretend Live still thinks the pad is empty

        self.rack.drum_pads[38].chains.append(object())
        self.script._poll_drum()

        self.assertIn(5, button.effective)

    def test_poll_clears_removed_pad(self):
        self.make_script()
        self.rack.drum_pads[40].chains.append(object())
        self.enter()
        button = self.script._drum_buttons[4]
        button._last = 5

        self.rack.drum_pads[40].chains[:] = []
        self.script._poll_drum()

        self.assertEqual(button.effective[-1], 0)

    def test_held_pad_is_not_overwritten_then_repainted_on_release(self):
        self.make_script()
        self.rack.drum_pads[39].chains.append(object())
        self.enter()
        button = self.script._drum_buttons[3]
        button.effective.clear()

        self.script._on_drum_pad_cc(3)
        self.assertEqual(button.effective, [])
        self.assertEqual(self.rack.view.selected_drum_pad.note, 39)

        self.script._on_drum_pad_release_cc(3)
        self.assertEqual(button.effective, [3])

    def test_clear_aux_does_not_call_matrix_send_value(self):
        self.make_script()
        self.enter()  # would raise TypeError with the old implementation

        self.assertEqual(self.script._mode_light.effective[-1], 1)
        self.assertTrue(
            all(button.effective[-1] == 0 for button in self.script._scene_launch_buttons[:5])
        )
        self.assertEqual(self.script.slider.calls, [])

    def test_mode_light_reasserts_only_after_shift_release(self):
        self.make_script()
        self.enter()
        self.script._mode_light.effective.clear()

        # A normal poll must not send the mode light at all.
        self.script._poll_drum()
        self.assertEqual(self.script._mode_light.effective, [])

        # Shift release asks for a short burst of repaints, then silence.
        self.script._on_shift_changed(0)
        self.script._poll_drum()
        self.script._poll_drum()
        self.assertEqual(self.script._mode_light.effective, [1, 1])
        self.script._poll_drum()
        self.assertEqual(self.script._mode_light.effective, [1, 1])

    def test_drum_light_is_off_after_exit(self):
        self.make_script()
        self.enter()
        self.script._on_drum_mode_cc(0)
        self.assertEqual(self.script._mode_light.effective[-1], 0)

    def test_all_pad_indices_select_matching_notes_and_session_restores(self):
        self.make_script()
        self.enter()
        self.assertFalse(self.script._session.enabled)

        for index in range(16):
            self.script._on_drum_pad_cc(index)
            self.assertEqual(
                self.rack.view.selected_drum_pad.note,
                36 + index,
                "index %d selected the wrong pad" % index,
            )
            self.script._on_drum_pad_release_cc(index)

        self.script._on_drum_mode_cc(0)
        self.assertTrue(self.script._session.enabled)
        self.assertEqual(self.script._session.updates, 1)

    def test_aux_buttons_clear_after_shift_release(self):
        self.make_script()
        self.enter()
        # Let the entry burst finish.
        self.script._poll_drum()
        self.script._poll_drum()
        button = self.script._scene_launch_buttons[0]

        # Stock component relights the mode button on Shift release.
        button.send_value(1, force=True)
        self.assertEqual(button.effective[-1], 1)

        self.script._on_shift_changed(0)
        self.script._poll_drum()
        self.assertEqual(button.effective[-1], 0)

    @staticmethod
    def _scale_from_frames(frames):
        for frame in frames:
            if len(frame) >= 10 and frame[0] == 0xF0 and frame[1:6] == b"\x7dLUA\x07":
                if frame[6] == 0 and len(frame) >= 10:
                    root = frame[7]
                    mask = frame[8] | (frame[9] << 7)
                    return root, mask
        return None

    def test_scale_from_detail_clip(self):
        self.make_script()
        self.song.view.detail_clip = FakeClip(root=2, intervals=(0, 2, 4, 5, 7, 9, 11))
        self.script.midi_out.clear()

        self.script._poll_scale()

        self.assertEqual(len(self.script.midi_out), 3)
        self.assertEqual(self._scale_from_frames(self.script.midi_out), (2, 0xAB5))
        self.assertEqual(self.script.midi_out[-1][6], 3)
        self.assertEqual(self.script.midi_out[-1][7], 1)

    def test_scale_source_falls_back_to_slot_then_song(self):
        self.make_script()
        self.song.view.detail_clip = None
        self.song.view.highlighted_clip_slot = FakeClipSlot(
            FakeClip(root=2, intervals=(0, 2, 3, 5, 7, 8, 10))
        )
        self.song.root_note = 4
        self.song.scale_intervals = (0, 2, 4, 5, 7, 9, 11)
        self.script.midi_out.clear()
        self.script._poll_scale()
        self.assertEqual(self._scale_from_frames(self.script.midi_out), (2, 0x5AD))

        self.song.view.highlighted_clip_slot = None
        self.script.midi_out.clear()
        self.script._poll_scale()
        self.assertEqual(self._scale_from_frames(self.script.midi_out), (4, 0xAB5))

    def test_scale_mode_off_and_non_heptatonic_fall_back_to_c_major(self):
        self.make_script()
        self.song.scale_mode = False
        self.script._last_scale = None
        self.script.midi_out.clear()
        self.script._poll_scale()
        self.assertEqual(self._scale_from_frames(self.script.midi_out), (0, 0xAB5))

        self.song.scale_mode = True
        self.song.root_note = 5
        self.song.scale_intervals = (0, 2, 4, 7, 9)  # pentatonic
        self.script._last_scale = None
        self.script.midi_out.clear()
        self.script._poll_scale()
        self.assertEqual(self._scale_from_frames(self.script.midi_out), (0, 0xAB5))

    def test_scale_is_sent_only_when_it_changes(self):
        self.make_script()
        self.song.view.detail_clip = FakeClip(root=2)
        self.script.midi_out.clear()
        self.script._poll_scale()
        self.assertEqual(len(self.script.midi_out), 3)

        self.script._poll_scale()
        self.assertEqual(len(self.script.midi_out), 3)

        self.song.view.detail_clip = FakeClip(root=3)
        self.script.midi_out.clear()
        self.script._poll_scale()
        self.assertEqual(self._scale_from_frames(self.script.midi_out), (3, 0xAB5))

    def test_rack_replacement_is_followed(self):
        self.make_script()
        self.enter()
        replacement = FakeRack("Replacement")
        replacement.drum_pads[37].chains.append(object())
        replacement.view.selected_drum_pad = replacement.drum_pads[37]
        self.track.devices = [replacement]

        self.script._poll_drum()

        self.assertIs(self.script._drum_rack, replacement)
        self.assertEqual(self.script._drum_buttons[1].effective[-1], 3)


if __name__ == "__main__":
    unittest.main()
