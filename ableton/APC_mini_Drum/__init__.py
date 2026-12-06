"""APC_mini_Drum: stock APC mini behavior plus Drum Mode feedback.

Drum Mode (entered by CC 120 on channel 16 from the Lua script):
  * disable the Session component inventory for the prototype
  * clear the 8x8 grid LEDs
  * drive the lower-left 4x4 from the selected track's Drum Rack:
      off   = empty pad
      amber = pad has a chain/sample
      red   = currently selected pad
  * CC 121 selects a pad index 0..15

The Lua script owns the green press overlay; this script owns the LEDs
underneath it.
"""

from __future__ import absolute_import, print_function, unicode_literals

from APC_mini.APC_mini import APC_mini as StockAPC_mini
from _Framework.ButtonElement import ButtonElement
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
from .drum_feedback import drum_pad_indices, pad_led_value

DRUM_MODE_CC = 120
DRUM_PAD_CC = 121
DRUM_IPC_CHANNEL = 15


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
        self._drum_buttons = []
        for scene, track in drum_pad_indices():
            self._drum_buttons.append(self._matrix_buttons[scene][track])

        with self.component_guard():
            self._drum_mode_cc = ButtonElement(
                True, MIDI_CC_TYPE, DRUM_IPC_CHANNEL, DRUM_MODE_CC,
                name="Drum_Mode_CC",
            )
            self._drum_pad_cc = ButtonElement(
                True, MIDI_CC_TYPE, DRUM_IPC_CHANNEL, DRUM_PAD_CC,
                name="Drum_Pad_CC",
            )
            self._drum_mode_cc.add_value_listener(self._on_drum_mode_cc)
            self._drum_pad_cc.add_value_listener(self._on_drum_pad_cc)
            self.register_disconnectable(
                SimpleLayerOwner(
                    layer=Layer(
                        _drum_mode_cc=self._drum_mode_cc,
                        _drum_pad_cc=self._drum_pad_cc,
                    )
                )
            )
            self.request_rebuild_midi_map()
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
        self._drum_rack = None
        self._visible_pads = []
        self._drum_state = [None] * 16
        self._update_drum()
        self._schedule_drum_update()
        self.log_message("Drum Mode ON")

    def _exit_drum_mode(self):
        self._drum_mode = False
        self._drum_rack = None
        self._visible_pads = []
        self._clear_grid()
        self._session.set_enabled(True)
        self._session.update()
        self.log_message("Drum Mode OFF")

    def _schedule_drum_update(self):
        if self._drum_mode:
            self.schedule_message(2, self._drum_tick)

    def _drum_tick(self, *args):
        if not self._drum_mode:
            return
        self._update_drum()
        self._schedule_drum_update()

    # -- Drum Rack feedback --------------------------------------------
    def _find_drum_rack(self):
        track = self.song().view.selected_track
        for device in track.devices:
            if getattr(device, "drum_pads", None) is not None:
                return device
        return None

    def _update_drum(self):
        rack = self._find_drum_rack()
        if rack is not self._drum_rack:
            self._drum_rack = rack
            self._visible_pads = list(rack.visible_drum_pads) if rack else []
            self._drum_state = [None] * 16

        selected = rack.view.selected_drum_pad if rack else None
        for index in range(16):
            pad = self._visible_pads[index] if index < len(self._visible_pads) else None
            value = (
                pad_led_value(len(pad.chains) > 0, pad == selected)
                if pad is not None
                else 0
            )
            if self._drum_state[index] != value:
                self._drum_state[index] = value
                self._drum_buttons[index].send_value(value)

    def _on_drum_pad_cc(self, value):
        if not self._drum_mode or self._drum_rack is None:
            return
        index = int(value)
        if 0 <= index < len(self._visible_pads):
            self._drum_rack.view.selected_drum_pad = self._visible_pads[index]
            self._update_drum()

    def _clear_grid(self):
        for row in self._matrix_buttons:
            for button in row:
                button.send_value(0)

    def disconnect(self):
        self._drum_mode = False
        super(APC_mini_Drum, self).disconnect()
