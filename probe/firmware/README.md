# Flashable app images

These are the upstream Open APC Mini release applications, kept for recovery
and rollback. They are **not** the exact Akai factory image.

| Version | File | SHA-256 | Notes |
|---|---|---|---|
| v0.1.0 | `apc_mini_v0.1.0.bin` | `d2bb954057c0a4e8354ec8ad9b62fa5fc1ca2f8365bbe8e33b710066c54decb4` | initial reconstruction |
| v0.2.0 | `apc_mini_v0.2.0.bin` | `0babda930f86b1292cf64fa91e90c03933f43d437099f4ccd76fb651eab9709d` | libopencm3 / fixes |
| v0.2.1 | `apc_mini_v0.2.1.bin` | `6b7a1ece70a8ae031cb67be95be670b69d24bcea634c4afc3e86c830fb623215` | stock-like, Akai USB identity, no Lua |
| v1.0.2 | `apc_mini_v1.0.2.bin` | `f2ce4b220f8d8f182303eb6deb98910edbe3aa1db3e4e031c610d70fcb0f3882` | Lua VM, serialosc, current Note Mode base |

Source releases:
<https://github.com/cyrillsemenov/Open-APC-MINI/releases>

All images are 22,528-byte stamped applications for the factory bootloader.
`probe/verify_firmware.py` checks the checksum, sum16/sum32, and stock-version
fields. The exact Akai factory app (`AkaiAPC_1.bin`, app checksum `0xAB4B`)
is not included and would have to come from the upstream author's dump or an
Akai service image.
