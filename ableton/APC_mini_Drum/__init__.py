"""APC_mini_Drum: stock APC mini behavior plus Drum Mode feedback.

Drum Mode (entered by CC 120 on channel 16 from the Lua script):
  * disable the Session component inventory for the prototype
  * clear the 8x8 grid LEDs
  * drive the lower-left 4x4 from the selected track's Drum Rack:
      off   = empty pad
      amber = pad has a chain/sample
      red   = currently selected pad
  * CC 112 selects a pressed pad index 0..15
  * CC 113 marks that pad released so its LED can be repainted

The Lua script owns the green press overlay; this script owns the LEDs
underneath it. A task added to the surface's task group polls the rack so
rack swaps and sample loads refresh without re-entering Drum Mode.
"""

from __future__ import absolute_import, print_function, unicode_literals

from APC_mini.APC_mini import APC_mini as StockAPC_mini
from _Framework.ButtonElement import ButtonElement
from _Framework.ButtonMatrixElement import ButtonMatrixElement
from _Framework.Capabilities import (
    CONTROLLER_ID_KEY,
    NOTES_CC,
    PORTS_KEY,
    REMOTE,
    SCRIPT,
    controller_id,
    inport,
    outport,
)
from _Framework.InputControlElement import MIDI_CC_TYPE
from _Framework.Layer import Layer, SimpleLayerOwner
from _Framework.Task import Task
from .drum_feedback import (
    drum_pad_indices,
    is_drum_rack_device,
    pad_led_value,
)

DRUM_MODE_CC = 120
DRUM_PAD_CC = 112
DRUM_PAD_RELEASE_CC = 113
DRUM_IPC_CHANNEL = 15


class _DrumPollTask(Task):
    """Runs once per Live display tick (about 10 Hz).

    `ControlSurface.schedule_message` is a no-op outside `update_display`,
    so polling has to be added to the surface's task group directly.
    """

    def __init__(self, callback):
        super(_DrumPollTask, self).__init__()
        self._callback = callback

    def do_update(self, timer):
        self._callback()


def get_capabilities():
    return {
        CONTROLLER_ID_KEY: (
            controller_id(vendor_id=2536, product_ids=[40], model_name="APC mini")
        ),
        PORTS_KEY: [
            inport(props=[NOTES_CC, SCRIPT, REMOTE]),
            outport(props=[SCRIPT, REMOTE]),
        ],
    }


def create_instance(c_instance):
    return APC_mini_Drum(c_instance)


class APC_mini_Drum(StockAPC_mini):
    def __init__(self, c_instance):
        super(APC_mini_Drum, self).__init__(c_instance)
        self._drum_mode = False
        self._drum_rack = None
        self._drum_state = [None] * 16
        self._held_pad = None
        self._drum_poll = None
        self._mode_light_repaints = 0
        self._aux_repaints = 0
        self._drum_buttons = []
        for scene, track in drum_pad_indices():
            self._drum_buttons.append(self._matrix_buttons[scene][track])
        # The sixth scene button is the Shift+6 Drum Mode toggle. Keep it
        # steadily lit while the mode is active.
        self._mode_light = self._scene_launch_buttons[5]
        if getattr(self, "_shift_button", None) is not None and hasattr(
            self._shift_button, "add_value_listener"
        ):
            self._shift_button.add_value_listener(self._on_shift_changed)

        # APC_mini is an OptimizedControlSurface: Live only delivers mapped
        # controls to it, so the drum IPC must be real ButtonElements.
        with self.component_guard():
            self._drum_mode_cc = ButtonElement(
                True, MIDI_CC_TYPE, DRUM_IPC_CHANNEL, DRUM_MODE_CC,
                name="Drum_Mode_CC",
            )
            self._drum_pad_cc = ButtonElement(
                True, MIDI_CC_TYPE, DRUM_IPC_CHANNEL, DRUM_PAD_CC,
                name="Drum_Pad_CC",
            )
            self._drum_pad_release_cc = ButtonElement(
                True, MIDI_CC_TYPE, DRUM_IPC_CHANNEL, DRUM_PAD_RELEASE_CC,
                name="Drum_Pad_Release_CC",
            )
            self._drum_mode_cc.add_value_listener(self._on_drum_mode_cc)
            self._drum_pad_cc.add_value_listener(self._on_drum_pad_cc)
            self._drum_pad_release_cc.add_value_listener(
                self._on_drum_pad_release_cc
            )
            self.register_disconnectable(
                SimpleLayerOwner(
                    layer=Layer(
                        _drum_mode_cc=self._drum_mode_cc,
                        _drum_pad_cc=self._drum_pad_cc,
                        _drum_pad_release_cc=self._drum_pad_release_cc,
                    )
                )
            )
            self.request_rebuild_midi_map()
        self._ipc_controls = (
            self._drum_mode_cc,
            self._drum_pad_cc,
            self._drum_pad_release_cc,
        )
        self._aux_exclude = set(
            [id(button) for button in self._drum_buttons]
            + [id(self._mode_light)]
            + [id(control) for control in self._ipc_controls]
        )
        self._last_scale = None
        self._scale_poll = _DrumPollTask(self._poll_scale)
        self._task_group.add(self._scale_poll)
        self._poll_scale()
        self.log_message("APC_mini_Drum initialized")

    # -- mode -----------------------------------------------------------
    def _on_drum_mode_cc(self, value):
        if value > 0 and not self._drum_mode:
            self._enter_drum_mode()
        elif value == 0 and self._drum_mode:
            self._exit_drum_mode()

    def _enter_drum_mode(self):
        self._drum_mode = True
        self._session.set_enabled(False)
        self._clear_grid()
        self._mode_light.send_value(1, force=True)
        self._drum_rack = None
        self._drum_state = [None] * 16
        self._held_pad = None
        self._update_drum()
        self._start_drum_poll()
        self._clear_aux_buttons()
        self._aux_repaints = 2
        self.log_message(
            "Drum Mode ON; rack: %s"
            % (self._drum_rack.name if self._drum_rack else "none")
        )

    def _exit_drum_mode(self):
        self._stop_drum_poll()
        self._drum_mode = False
        self._drum_rack = None
        self._held_pad = None
        self._clear_grid()
        self._mode_light.send_value(0, force=True)
        self._session.set_enabled(True)
        self._session.update()
        # Session update may repaint scene 6; keep the Drum Mode light off.
        self._mode_light.send_value(0, force=True)
        self.log_message("Drum Mode OFF")

    def _start_drum_poll(self):
        if self._drum_poll is not None:
            return
        self._drum_poll = _DrumPollTask(self._poll_drum)
        self._task_group.add(self._drum_poll)
        self.log_message("Drum poll started")

    def _stop_drum_poll(self):
        task = self._drum_poll
        self._drum_poll = None
        if task is None:
            return
        task.kill()
        try:
            self._task_group.remove(task)
        except ValueError:
            pass

    def _on_shift_changed(self, value):
        # The stock Shift-mode repaint clears the scene buttons on release.
        # Re-assert the Drum Mode light for a couple of poll ticks only.
        if self._drum_mode:
            self._mode_light_repaints = 2
            self._aux_repaints = 2

    def _poll_drum(self):
        if self._drum_mode:
            self._update_drum()
            if self._aux_repaints > 0:
                self._clear_aux_buttons()
                self._aux_repaints -= 1
            if self._mode_light_repaints > 0:
                self._mode_light.send_value(1, force=True)
                self._mode_light_repaints -= 1

    def _clear_aux_buttons(self):
        """Keep every non-drum button dark while Drum Mode is active."""
        if self.controls is None:
            return
        for control in self.controls:
            if id(control) in self._aux_exclude:
                continue
            if isinstance(control, ButtonMatrixElement):
                continue
            # Shifted mode buttons are ComboElements wrapping ButtonElements.
            # Skip sliders, which have no LEDs and would create MIDI traffic.
            if not (
                isinstance(control, ButtonElement)
                or hasattr(control, "owned_control_elements")
            ):
                continue
            try:
                control.send_value(0)
            except TypeError:
                pass

    # -- Drum Rack feedback --------------------------------------------
    def _find_drum_rack(self):
        track = self.song().view.selected_track
        for device in track.devices:
            if is_drum_rack_device(device):
                return device
        return None

    def _update_drum(self, force=False):
        rack = self._find_drum_rack()
        self._drum_rack = rack

        selected_note = None
        if rack is not None:
            selected = rack.view.selected_drum_pad
            if selected is not None:
                selected_note = selected.note

        for index in range(16):
            # Address pads by the note the APC sends (36..51). This is more
            # direct than visible_drum_pads and follows note 36 regardless of
            # the Drum Rack's visible page.
            pad = rack.drum_pads[36 + index] if rack is not None else None
            chains = len(pad.chains) if pad is not None else 0
            value = (
                pad_led_value(chains > 0, pad.note == selected_note)
                if pad is not None
                else 0
            )
            changed = self._drum_state[index] != value
            self._drum_state[index] = value
            if index != self._held_pad and (changed or force):
                # The Lua writes the green press overlay directly to the LED,
                # so the element's send cache no longer matches the hardware.
                # Force every repaint.
                self._drum_buttons[index].send_value(value, force=True)

    def _on_drum_pad_cc(self, value):
        if not self._drum_mode:
            return
        index = int(value)
        if self._drum_rack is not None and 0 <= index < 16:
            self._held_pad = index
            self._drum_rack.view.selected_drum_pad = self._drum_rack.drum_pads[
                36 + index
            ]
            self._update_drum(force=True)

    def _on_drum_pad_release_cc(self, value):
        if not self._drum_mode:
            return
        index = int(value)
        if self._held_pad == index:
            self._held_pad = None
        self._update_drum(force=True)

    # -- scale sync -----------------------------------------------------
    def _param_frame(self, addr, values):
        check_byte = addr
        for value in values:
            check_byte ^= value
        # Live's c_instance.send_midi expects a tuple, not bytes.
        return tuple(
            [0xF0, 0x7D, 0x4C, 0x55, 0x41, 0x07, addr]
            + list(values)
            + [check_byte & 0x7F, 0xF7]
        )

    def _mask_for_intervals(self, intervals):
        mask = 0
        for interval in intervals:
            interval = int(interval)
            if 0 <= interval < 12:
                mask |= 1 << interval
        return mask

    def _clip_scale(self, clip):
        try:
            if not getattr(clip, "is_midi_clip", False):
                return None
            if not getattr(clip, "scale_mode", False):
                return None
            root = int(clip.root_note)
            intervals = tuple(int(i) for i in clip.scale_intervals)
            if 0 <= root <= 11 and len(intervals) == 7:
                return root, self._mask_for_intervals(intervals)
        except Exception:
            pass
        return None

    def _read_scale(self):
        song = self.song()
        clip = None
        try:
            clip = song.view.detail_clip
        except Exception:
            clip = None
        if clip is not None:
            scale = self._clip_scale(clip)
            if scale is not None:
                return scale
        try:
            slot = song.view.highlighted_clip_slot
            if slot is not None:
                scale = self._clip_scale(slot.clip)
                if scale is not None:
                    return scale
        except Exception:
            pass
        try:
            if getattr(song, "scale_mode", False):
                root = int(song.root_note)
                intervals = tuple(int(i) for i in song.scale_intervals)
                if 0 <= root <= 11 and len(intervals) == 7:
                    return root, self._mask_for_intervals(intervals)
        except Exception:
            pass
        return 0, self._mask_for_intervals((0, 2, 4, 5, 7, 9, 11))

    def _poll_scale(self):
        scale = self._read_scale()
        if scale == self._last_scale:
            return
        root, mask = scale
        try:
            self._send_midi(self._param_frame(3, (0,)))
            self._send_midi(
                self._param_frame(
                    0, (root, mask & 0x7F, (mask >> 7) & 0x7F)
                )
            )
            self._send_midi(self._param_frame(3, (1,)))
        except Exception as exc:
            self._last_scale = None
            self.log_message("scale send failed: %r" % (exc,))
            return
        self._last_scale = scale
        self.log_message("Scale root=%d mask=0x%03X" % (root, mask))

    def _clear_grid(self):
        for row in self._matrix_buttons:
            for button in row:
                button.send_value(0)

    def disconnect(self):
        self._stop_drum_poll()
        self._drum_mode = False
        if getattr(self, "_shift_button", None) is not None and hasattr(
            self._shift_button, "remove_value_listener"
        ):
            self._shift_button.remove_value_listener(self._on_shift_changed)
        super(APC_mini_Drum, self).disconnect()
