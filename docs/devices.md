# Device registry

One row per assembled wearable. The Bench's Kit labels (`~/.formcoach/kits.json`, keyed by the BLE
identifier) put the kit number in each take's `meta.json`. Update firmware version on every flash.

The BLE name is `FormCoach-` + the last two bytes of the MAC from firmware 1.1.2 on (ADR-0037).
Firmware 1.1.1 and older name every `28:84:85:…` board `FormCoach-8428`; the arrow shows the
name a kit gets once re-flashed. Board `28:84:85:B3:8E:94` (STATUS 2026-11-18) has no kit label yet.

| Kit | Owner | MAC | BLE name | IMU addr | FW version | Calibrated | Known issues |
|---|---|---|---|---|---|---|---|
| K1 | Robert (bench unit) | 28:84:85:B3:8F:05 | FormCoach-8428 (→ `FormCoach-8F05` on 1.1.2) | 0x69 | 1.1.0 | 2026-10-08 | full circuit verified 2026-10-08: self-test PASS (50 Hz, 0 drops, 1.0 g, 13.4 ms inference); antenna must be clipped on |
| K2 | | 28:84:85:B3:8E:81 | FormCoach-8428 (→ `FormCoach-8E81` on 1.1.2) | 0x69 | 1.1.1 | | self-test 2026-10-28: IMU, 50 Hz, 0 drops, gate, BLE pass; button flag, session toggle and calibration not seen (`reports/logs/K2_20261028-131125.log`); re-test the button after re-flash |
| K3 | | 28:84:85:B3:8E:21 | FormCoach-8428 (→ `FormCoach-8E21` on 1.1.2) | 0x69 | 1.1.1 | | self-test 2026-10-28: everything passes except the button flag (the session did toggle) (`reports/logs/K3_20261028-131530.log`) |
| K4 | | 28:84:85:B3:8E:95 | FormCoach-8428 (→ `FormCoach-8E95` on 1.1.2) | 0x69 | 1.1.1 | 2026-10-28 | self-test PASS 2026-10-28 incl. button, calibration, gate (`reports/logs/K4_20261028-132020.log`); re-flash to 1.1.2 pending |
| K5 | Bryce | 44:BD:8D:76:BB:69 | FormCoach-BB69 | 0x69 | 1.1.2 | 2026-11-29 | self-test PASS 2026-11-29 on 1.1.1 incl. button, calibration, gate (`reports/logs/K5_20261129-151802.log`) and on 1.1.2 (`…-204433.log`); runs on battery and streams to the BLE viewer; cell arrived tripped, recovered on USB; battery 2026-12-01: > 30 min of active use on one charge (not run to empty), then recharged over USB |
| K6 (spare) | | | | | | | |
