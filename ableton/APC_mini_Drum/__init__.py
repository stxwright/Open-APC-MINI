"""Minimal APC_mini_Drum remote-script spike.

This is deliberately small: it loads in Live 12 Lite, listens for the Drum
Mode CC handshake on channel 16, and logs the values.  It does not yet drive
Drum Rack LEDs or replace the stock APC mini behavior.

Channel 16 is represented as channel index 15 in _Framework.
"""

from __future__ import absolute_import, print_function, unicode_literals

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
from _Framework.ControlSurface import ControlSurface
from _Framework.InputControlElement import MIDI_CC_TYPE
from _Framework.Layer import Layer, SimpleLayerOwner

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


class APC_mini_Drum(ControlSurface):
    def __init__(self, c_instance):
        super(APC_mini_Drum, self).__init__(c_instance)
        self._mode_cc = None
        self._pad_cc = None
        with self.component_guard():
            self._mode_cc = ButtonElement(
                True, MIDI_CC_TYPE, DRUM_IPC_CHANNEL, DRUM_MODE_CC,
                name="Drum_Mode_CC",
            )
            self._pad_cc = ButtonElement(
                True, MIDI_CC_TYPE, DRUM_IPC_CHANNEL, DRUM_PAD_CC,
                name="Drum_Pad_CC",
            )
            self._mode_cc.add_value_listener(self._on_mode_cc)
            self._pad_cc.add_value_listener(self._on_pad_cc)
            self.register_disconnectable(
                SimpleLayerOwner(
                    layer=Layer(
                        _drum_mode_cc=self._mode_cc,
                        _drum_pad_cc=self._pad_cc,
                    )
                )
            )
            self.request_rebuild_midi_map()
        self.log_message("APC_mini_Drum spike initialized")

    def _on_mode_cc(self, value):
        self.log_message("APC_mini_Drum CC%d=%s" % (DRUM_MODE_CC, value))

    def _on_pad_cc(self, value):
        self.log_message("APC_mini_Drum CC%d=%s" % (DRUM_PAD_CC, value))

    def disconnect(self):
        if self._mode_cc is not None:
            self._mode_cc.remove_value_listener(self._on_mode_cc)
        if self._pad_cc is not None:
            self._pad_cc.remove_value_listener(self._on_pad_cc)
        super(APC_mini_Drum, self).disconnect()
