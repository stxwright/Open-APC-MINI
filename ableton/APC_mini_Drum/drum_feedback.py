"""Pure logic for the APC mini Drum Mode LED mapping.

Kept free of Live imports so it can be unit-tested on the host.
"""

from __future__ import absolute_import, print_function, unicode_literals

PAD_EMPTY = 0
PAD_SELECTED = 3  # red
PAD_LOADED = 5  # amber


def drum_pad_indices():
    """Return (scene, track) matrix indices for pads 1..16, bottom-left first."""
    return [(7 - (index // 4), index % 4) for index in range(16)]


def pad_led_value(has_chain, is_selected):
    """LED velocity: selected red > loaded amber > empty off."""
    if is_selected:
        return PAD_SELECTED
    if has_chain:
        return PAD_LOADED
    return PAD_EMPTY
