"""Send a bounded Lua parameter frame to the APC over CDC and read the ACK.

Usage (Windows Python, from the repository root):

    python probe\\lua_param_cdc.py --root 2 --mask 0xAB5 --valid 1

The frame is:
    F0 7D 'L' 'U' 'A' 07 <addr> <root> <mask-lo> <mask-hi> <valid> <xor> F7

Values are 7-bit. The default address is 0 (mem[480]).
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

import serial
from serial.tools import list_ports

CMD_PARAM = 0x07
ACK_HEADER = bytes([0xF0, 0x7D, 0x4C, 0x55, 0x41, 0x7F])


def find_port(explicit: str | None) -> str:
    if explicit:
        return explicit
    for port in list_ports.comports():
        text = f"{port.device} {port.description} {port.hwid}".lower()
        if "09e8:0028" in text or "usb serial device" in text or "apc mini" in text:
            return port.device
    raise RuntimeError(
        "No APC CDC serial port found. Ports: "
        + ", ".join(f"{p.device}={p.description}" for p in list_ports.comports())
    )


def build_frame(addr: int, values: list[int]) -> bytes:
    check = addr
    for value in values:
        check ^= value
    return bytes(
        [0xF0, 0x7D, 0x4C, 0x55, 0x41, CMD_PARAM, addr]
        + values
        + [check & 0x7F, 0xF7]
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", default=None)
    parser.add_argument("--addr", type=int, default=0, help="0..31")
    parser.add_argument("--root", type=int, default=2, help="0=C .. 11=B")
    parser.add_argument("--mask", type=lambda s: int(s, 0), default=0xAB5)
    parser.add_argument("--valid", type=int, default=1, choices=(0, 1))
    parser.add_argument("--baud", type=int, default=115200)
    args = parser.parse_args()

    if not 0 <= args.addr < 32:
        parser.error("--addr must be 0..31")
    if not 0 <= args.root <= 11:
        parser.error("--root must be 0..11")
    if not 0 <= args.mask <= 0xFFF:
        parser.error("--mask must be a 12-bit value")

    values = [args.root, args.mask & 0x7F, (args.mask >> 7) & 0x7F, args.valid]
    frame = build_frame(args.addr, values)
    port = find_port(args.port)
    print(f"port={port} frame={frame.hex(' ')}")

    with serial.Serial(port, args.baud, timeout=0.2, write_timeout=1.0) as ser:
        ser.reset_input_buffer()
        ser.write(frame)
        ser.flush()
        time.sleep(0.2)
        reply = ser.read(64)

    print(f"reply={reply.hex(' ')}")
    if reply.startswith(ACK_HEADER) and len(reply) >= 8:
        print(f"ack=0x{reply[6]:02X}")
        return 0 if reply[6] == 0x01 else 1
    print("no ACK")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
