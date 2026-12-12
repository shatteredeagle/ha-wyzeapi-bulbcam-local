# Wyze Bulb Cam (HL_BC) light: local control for ha-wyzeapi

Workaround for [SecKatie/ha-wyzeapi#988](https://github.com/SecKatie/ha-wyzeapi/issues/988).
On the Wyze Bulb Cam the cloud API accepts the light commands (`run_action floodlight_on`,
`set_property P1056`) but the light never moves, although the Wyze app can switch it. The app
talks to the camera directly over TUTK/DTLS on the LAN. This patch does the same, in pure Python.

No Go binary, no sidecar container. `custom_components/wyzeapi/wyze_local.py` (stdlib +
`cryptography`, which Home Assistant already ships) speaks the camera's local protocol:
TUTK discovery and framing, a hand-rolled DTLS 1.2 client for `TLS_ECDHE_PSK_WITH_CHACHA20_POLY1305_SHA256`,
AV login, then the floodlight commands (10790 write, 10788 read). It takes uid / enr / mac / IP
from the camera object the integration already loaded, and reports success only if the camera
reads back the new state. `light.py.diff` adds a `bulbcam` branch that tries the local path first
and falls back to the old cloud call.

The protocol work is based on [jdeath/WYZE-HL_CFL2-LightToggle](https://github.com/jdeath/WYZE-HL_CFL2-LightToggle),
which is built on go2rtc's Wyze/TUTK code. Thanks to both. This is a Python reimplementation
written against that source and checked against the real camera.

Tested: Wyze Bulb Cam HL_BC, firmware 21.1.7.1256, ha-wyzeapi 0.1.44, wyzeapy 0.9.3, HA OS
(Python 3.14, cryptography 50). Warm toggle confirms in about 2 s. Other cameras, firmware and
versions are untested. Only the `bulbcam` light type is touched.

## Install

1. Copy `custom_components/wyzeapi/wyze_local.py` into your `custom_components/wyzeapi/`.
2. Apply `light.py.diff` to `custom_components/wyzeapi/light.py`
   (from `/config`: `patch -p1 < light.py.diff`). It adds one import and a `bulbcam` branch at the
   top of `async_turn_on` / `async_turn_off`.
3. Restart Home Assistant and toggle the light entity.

The camera's cached UDP port is stored in `/config/wyze_local/<mac>.conf` (created 0600).
A HACS update of ha-wyzeapi overwrites `light.py` and `wyze_local.py`: re-apply steps 1 and 2.

## How it behaves

- **The camera's UDP port changes after a camera reboot.** When the cached port stops answering,
  the module sweeps UDP ports 1024-65535 (about 30 s, up to two passes, 120 s budget, set
  `WYZE_LOCAL_SWEEP_SEC` to change), caches the one that answers, and retries.
- **The camera ignores discovery probes for a while after other sessions or probe floods.**
  Run one thing at a time when testing. Calls are serialised per camera.
- **Dual-NIC HA hosts.** If HA has a second NIC on the camera's VLAN it may be unable to ARP the
  camera. The module runs `ip route replace <camera>/32 via <default gw> dev <default dev>` before
  each call (needs the `ip` command and NET_ADMIN, which HA core has). It is skipped when `ip` is
  missing, when the camera already routes via the default device, or with `WYZE_LOCAL_NO_ROUTE=1`.
  Across VLANs you still need a firewall rule that lets HA reach the camera.
- It never raises: any local failure returns False and the integration falls back to the cloud call.
- It makes no Wyze cloud calls of its own.

## Tests

`python3 -m unittest discover -s tests` (34 tests: crypto and key derivation, packet builders, a DTLS
handshake against `openssl s_server`, conf handling, route logic, retry and sweep with fakes).
Test data uses made-up uids and addresses.

## Files

| File | What |
|---|---|
| `custom_components/wyzeapi/wyze_local.py` | The local protocol client and `async_set_light` |
| `light.py.diff` | Patch for ha-wyzeapi 0.1.44 `light.py` |
| `tests/test_wyze_local.py` | Offline tests |

Not an upstream fix, but it should port into wyzeapy cleanly. No license is claimed on the patch
beyond the licenses of the projects it builds on; use at your own risk.
