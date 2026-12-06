"""APC_mini_Drum: stock APC mini behavior plus Drum Mode feedback.

Drum Mode (entered by CC 120 on channel 16 from the Lua script):
  * disable the Session component inventory for the prototype
  * clear the 8x8 grid LEDs
  * drive the lower-left 4x4 from the selected track's Drum Rack:
      off   = empty pad
      amber = pad has a chain/sample
      red   = currently selected pad
  * CC 121 selects a pressed pad index 0..15
  * CC 122 marks that pad released so its LED can be repainted

The Lua script owns the green press overlay; this script owns the LEDs
underneath it. A task added to the surface's task group polls the rack so
rack swaps and sample loads refresh without re-entering Drum Mode.
"""

from __future__ import absolute_import, print_function, unicode_literals

from APC_mini.APC_mini import APC_mini as StockAPC_mini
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
from _Framework.Task import Task
from .drum_feedback import drum_pad_indices, pad_led_value

DRUM_MODE_CC = 120
DRUM_PAD_CC = 121
DRUM_PAD_RELEASE_CC = 122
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
        self._visible_pads = []
        self._drum_state = [None] * 16
        self._held_pad = None
        self._drum_poll = None
        self._rx_debug = 0
        self._drum_buttons = []
        for scene, track in drum_pad_indices():
            self._drum_buttons.append(self._matrix_buttons[scene][track])
        # The sixth scene button is the Shift+6 Drum Mode toggle. Keep it
        # steadily lit while the mode is active.
        self._mode_light = self._scene_launch_buttons[5]

        # Handle the drum IPC straight from the input stream instead of
        # mapping ButtonElements. Disabling the Session component can rebuild
        # the MIDI map, and the raw listener is immune to that.
        self.add_received_midi_listener(self._on_received_midi)
        self.log_message("APC_mini_Drum initialized")

    # -- IPC ------------------------------------------------------------
    def _on_received_midi(self, *midi_bytes):
        if len(midi_bytes) != 3:
            return
        if self._rx_debug < 100:
            self._rx_debug += 1
            self.log_message(
                "RX %02X %d %d" % (midi_bytes[0], midi_bytes[1], midi_bytes[2])
            )
        status = midi_bytes[0]
        if status & 0xF0 != 0xB0:
            return
        cc = midi_bytes[1]
        if cc not in (DRUM_MODE_CC, DRUM_PAD_CC, DRUM_PAD_RELEASE_CC):
            return
        channel = status & 0x0F
        if channel != DRUM_IPC_CHANNEL:
            self.log_message(
                "Drum IPC on unexpected channel %d: cc=%d val=%d"
                % (channel + 1, cc, midi_bytes[2])
            )
            return
        value = midi_bytes[2]
        if cc == DRUM_MODE_CC:
            self._on_drum_mode_cc(value)
        elif cc == DRUM_PAD_CC:
            self._on_drum_pad_cc(value)
        else:
            self._on_drum_pad_release_cc(value)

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
        self._visible_pads = []
        self._drum_state = [None] * 16
        self._held_pad = None
        self._update_drum()
        self._start_drum_poll()
        self.log_message(
            "Drum Mode ON; rack: %s"
            % (self._drum_rack.name if self._drum_rack else "none")
        )

    def _exit_drum_mode(self):
        self._stop_drum_poll()
        self._drum_mode = False
        self._drum_rack = None
        self._visible_pads = []
        self._held_pad = None
        self._clear_grid()
        self._mode_light.send_value(0, force=True)
        self._session.set_enabled(True)
        self._session.update()
        self.log_message("Drum Mode OFF")

    def _start_drum_poll(self):
        if self._drum_poll is not None:
            return
        self._drum_poll = _DrumPollTask(self._poll_drum)
        self._task_group.add(self._drum_poll)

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

    def _poll_drum(self):
        if self._drum_mode:
            self._update_drum()

    # -- Drum Rack feedback --------------------------------------------
    def _find_drum_rack(self):
        track = self.song().view.selected_track
        for device in track.devices:
            if getattr(device, "drum_pads", None) is not None:
                return device
        return None

    def _update_drum(self, force=False):
        rack = self._find_drum_rack()
        self._drum_rack = rack
        self._visible_pads = (
            list(rack.visible_drum_pads)[:16] if rack else []
        )

        selected_note = None
        if rack is not None:
            selected = rack.view.selected_drum_pad
            if selected is not None:
                # LOM wrappers are recreated between calls, so compare the
                # pad note instead of object identity.
                selected_note = selected.note

        for index in range(16):
            pad = self._visible_pads[index] if index < len(self._visible_pads) else None
            value = (
                pad_led_value(
                    len(pad.chains) > 0,
                    pad.note == selected_note,
                )
                if pad is not None
                else 0
            )
            changed = self._drum_state[index] != value
            self._drum_state[index] = value
            if index != self._held_pad and (changed or force):
                self._drum_buttons[index].send_value(value)

    def _on_drum_pad_cc(self, value):
        if not self._drum_mode:
            return
        index = int(value)
        self.log_message("Drum pad %d down" % index)
        if (
            self._drum_rack is not None
            and 0 <= index < len(self._visible_pads)
        ):
            self._held_pad = index
            self._drum_rack.view.selected_drum_pad = self._visible_pads[index]
            self._update_drum(force=True)

    def _on_drum_pad_release_cc(self, value):
        if not self._drum_mode:
            return
        index = int(value)
        self.log_message("Drum pad %d up" % index)
        if self._held_pad == index:
            self._held_pad = None
        self._update_drum(force=True)

    def _clear_grid(self):
        for row in self._matrix_buttons:
            for button in row:
                button.send_value(0)

    def disconnect(self):
        self._stop_drum_poll()
        self._drum_mode = False
        try:
            self.remove_received_midi_listener(self._on_received_midi)
        except AttributeError:
            pass
        super(APC_mini_Drum, self).disconnect()
