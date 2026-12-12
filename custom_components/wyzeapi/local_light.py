"""Local (LAN) light control for the Wyze Bulb Cam (HL_BC).

The Wyze cloud API accepts the light commands for this camera but the light does not move
(ha-wyzeapi issue #988). The Wyze app reaches the camera directly over TUTK/DTLS instead.
This module runs the static `lght` helper (jdeath/WYZE-HL_CFL2-LightToggle, built from go2rtc's
Wyze protocol code) against the camera on the LAN. Camera uid/enr/mac/ip come from the camera
object this integration already loaded, so there is no separate configuration.

Files (outside the integration folder so HACS updates keep them): <config>/wyze_local/lght and
<config>/wyze_local/<mac>.conf (created here, 0600; the helper caches the camera's UDP port in it).
"""

from __future__ import annotations

import asyncio
import logging
import os

from homeassistant.core import HomeAssistant

_LOGGER = logging.getLogger(__name__)

_LOCKS: dict[str, asyncio.Lock] = {}


def _write_conf(path: str, camera) -> None:
    dp = camera.device_params or {}
    ip = dp.get("ip")
    host = ip
    # keep the cached ip:port the helper wrote on an earlier run (same ip only)
    try:
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                key, _, val = line.partition("=")
                if key.strip() == "host" and val.strip().startswith(f"{ip}:"):
                    host = val.strip()
    except FileNotFoundError:
        pass
    body = (
        f"uid={dp.get('p2p_id')}\n"
        f"enr={camera.raw_dict.get('enr')}\n"
        f"mac={camera.mac}\n"
        f"model={camera.product_model}\n"
        f"host={host}\n"
    )
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write(body)


async def _run(args: list[str], timeout: int) -> str:
    proc = await asyncio.create_subprocess_exec(
        *args,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.STDOUT,
        env={"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "WYZ_TIMEOUT": "45"},
    )
    try:
        out, _ = await asyncio.wait_for(proc.communicate(), timeout)
    except asyncio.TimeoutError:
        proc.kill()
        await proc.wait()
        return "?timeout"
    lines = out.decode(errors="replace").strip().splitlines()
    return lines[-1].strip() if lines else "?"


async def async_set_light(hass: HomeAssistant, camera, on: bool) -> bool:
    """Switch the camera's light locally. True only if the camera confirms the new state."""
    base = hass.config.path("wyze_local")
    lght = os.path.join(base, "lght")
    if not os.path.isfile(lght):
        _LOGGER.debug("local light helper %s not installed", lght)
        return False
    conf = os.path.join(base, f"{camera.mac}.conf")
    try:
        await hass.async_add_executor_job(_write_conf, conf, camera)
    except (OSError, AttributeError, KeyError) as err:
        _LOGGER.warning("Wyze local light: cannot prepare config for %s: %s", camera.nickname, err)
        return False

    want = "1" if on else "0"
    verb = "on" if on else "off"
    lock = _LOCKS.setdefault(camera.mac, asyncio.Lock())
    async with lock:  # the camera drops overlapping DTLS sessions
        result = await _run([lght, verb, conf], 80)
        if result != want and result.startswith("?"):
            # port may have changed (camera reboot): re-learn it once, then retry
            _LOGGER.info("Wyze local light: %s answered %r, re-discovering UDP port", camera.nickname, result)
            await _run([lght, "discover", conf], 150)
            result = await _run([lght, verb, conf], 80)
    if result == want:
        return True
    _LOGGER.warning("Wyze local light: %s did not confirm %s (got %r)", camera.nickname, verb, result)
    return False
