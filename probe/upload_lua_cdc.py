"""Upload a compiled LUA1 image to the APC mini over its CDC serial port.

The v1.0.2 firmware exposes a USB CDC port (COM3 here).  Its monome serial
parser forwards SysEx to the same sysex_handle_msg() used by USB-MIDI, so the
Lua BEGIN/CHUNK/COMMIT/SAVE frames work over the serial port.

Usage:
    python.exe upload_lua_cdc.py --image ..\\scripts\\note_mode.luac
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

import serial
from serial.tools import list_ports

LUA_SYSEX_CMD_BEGIN = 0x01
LUA_SYSEX_CMD_CHUNK = 0x02
LUA_SYSEX_CMD_COMMIT = 0x03
LUA_SYSEX_CMD_SAVE = 0x04


def build_packets(image: bytes, save_to_flash: bool = True) -> list[bytes]:
    packets: list[bytes] = []
    total = len(image)
    packets.append(
        bytes(
            [
                0xF0, 0x7D, 0x4C, 0x55, 0x41, LUA_SYSEX_CMD_BEGIN,
                total & 0x7F, (total >> 7) & 0x7F, 0xF7,
            ]
        )
    )
    for off in range(0, total, 16):
        chunk = image[off : off + 16]
        nibbles: list[int] = []
        for b in chunk:
            nibbles.append((b >> 4) & 0x0F)
            nibbles.append(b & 0x0F)
        packets.append(
            bytes(
                [
                    0xF0, 0x7D, 0x4C, 0x55, 0x41, LUA_SYSEX_CMD_CHUNK,
                    off & 0x7F, (off >> 7) & 0x7F, *nibbles, 0xF7,
                ]
            )
        )
    xor = 0
    for b in image:
        xor ^= b
    packets.append(
        bytes(
            [
                0xF0, 0x7D, 0x4C, 0x55, 0x41, LUA_SYSEX_CMD_COMMIT,
                (xor >> 4) & 0x0F, xor & 0x0F, 0xF7,
            ]
        )
    )
    if save_to_flash:
        packets.append(bytes([0xF0, 0x7D, 0x4C, 0x55, 0x41, LUA_SYSEX_CMD_SAVE, 0xF7]))
    return packets


def find_port(explicit: str | None) -> str:
    if explicit:
        return explicit
    for p in list_ports.comports():
        text = f"{p.device} {p.description} {p.hwid}".lower()
        if "09e8:0028" in text or "usb serial device" in text or "apc mini" in text:
            return p.device
    raise RuntimeError(
        "No APC CDC serial port found. Ports: "
        + ", ".join(f"{p.device}={p.description}" for p in list_ports.comports())
    )


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--image", required=True, type=Path)
    ap.add_argument("--port", default=None, help="COM port (auto-detect by default)")
    ap.add_argument("--baud", type=int, default=115200)
    ap.add_argument("--no-save", action="store_true")
    args = ap.parse_args()

    image = Path(args.image).read_bytes()
    packets = build_packets(image, save_to_flash=not args.no_save)
    port = find_port(args.port)
    print(f"port={port} image={args.image} bytes={len(image)} packets={len(packets)}", flush=True)

    with serial.Serial(port, args.baud, timeout=0.1, write_timeout=1.0) as ser:
        ser.reset_input_buffer()
        time.sleep(0.1)
        for i, pkt in enumerate(packets):
            ser.write(pkt)
            ser.flush()
            time.sleep(0.004)
            if (i + 1) % 32 == 0 or i == len(packets) - 1:
                print(f"  sent {i + 1}/{len(packets)}", flush=True)
        time.sleep(0.5)
        data = ser.read(256)
        print(f"reply: {data.hex(' ').upper()}", flush=True)
        acks = [
            data[i + 1]
            for i in range(len(data) - 2)
            if data[i] == 0xF0 and data[i + 2] == 0xF7
        ]
        print(f"acks={[hex(a) for a in acks]}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
