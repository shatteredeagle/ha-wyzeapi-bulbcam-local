# Wyze Bulb Cam (HL_BC) light: local control for ha-wyzeapi

Workaround for [SecKatie/ha-wyzeapi#988](https://github.com/SecKatie/ha-wyzeapi/issues/988).
On the Wyze Bulb Cam the cloud API accepts the light commands (`run_action floodlight_on`,
`set_property P1056`) but the light never moves, although the Wyze app can switch it. The app
talks to the camera directly over TUTK/DTLS on the LAN. This patch does the same.

It does **not** port the protocol to Python. It shells out to the static Go binary `lght` from
[jdeath/WYZE-HL_CFL2-LightToggle](https://github.com/jdeath/WYZE-HL_CFL2-LightToggle) (all credit to
jdeath, whose tool is built on go2rtc's Wyze code). `local_light.py` collects the camera's
uid / enr / mac / IP from the camera object the integration already loaded, writes a 0600 conf,
runs `lght on|off`, and reports success only if the camera confirms. If the local call fails,
`light.py` falls back to the old cloud call.

Tested: Wyze Bulb Cam HL_BC, firmware 21.1.7.1256, ha-wyzeapi 0.1.44, wyzeapy 0.9.3, HA OS.
Other HL_BC firmware and ha-wyzeapi versions are untested. Only the `bulbcam` light type is touched.

## Install

1. Build `lght` for your HA host (static, no cgo), per jdeath's README:
   `CGO_ENABLED=0 GOOS=linux GOARCH=amd64 go build -o lght .` (use `arm64` on a Pi).
2. Copy it to `/config/wyze_local/lght` (create the folder). It lives outside
   `custom_components` so HACS updates do not remove it.
3. Copy `custom_components/wyzeapi/local_light.py` into your `custom_components/wyzeapi/`.
4. Apply `light.py.diff` to `custom_components/wyzeapi/light.py`
   (`patch -p1 < light.py.diff` from `/config`). It adds one import and a `bulbcam` branch at the
   top of `async_turn_on` / `async_turn_off`.
5. Restart Home Assistant. Toggle the light entity.

A HACS update of ha-wyzeapi overwrites `light.py` and `local_light.py`. Re-apply steps 3 and 4.

## Caveats

- **The camera's UDP port changes after a camera reboot.** `local_light.py` retries once with
  `lght discover` when the camera does not answer, then caches the new port in the conf.
- **Dual-NIC HA hosts:** if HA has a second NIC on the camera's VLAN, it may be unable to ARP
  the camera. `wyze_local/lght` in this repo is an optional `sh` wrapper that forces the camera
  through the default gateway. To use it, rename your built binary to `lght.real` and put the
  wrapper at `lght`. It needs `ip` and NET_ADMIN, and a firewall rule that lets HA reach the camera
  across VLANs. Skip it on a single-NIC setup.
- The camera drops overlapping sessions, so calls are serialised per camera.
- Not an upstream fix: a proper one would speak the protocol natively in wyzeapy.

## Files

| File | What |
|---|---|
| `custom_components/wyzeapi/local_light.py` | Helper that writes the conf and runs `lght` |
| `light.py.diff` | Patch for ha-wyzeapi 0.1.44 `light.py` |
| `wyze_local/lght` | Optional dual-NIC routing wrapper (see Caveats) |

No license is claimed on the patch beyond the licenses of the projects it touches; use at your own risk.
