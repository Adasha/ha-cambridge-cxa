"""Tests for the developer tools themselves (probe CLI, mock amplifier)."""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import socket
import time

import pytest

from tools import probe
from tools.mock_amplifier import MockAmplifier, MockState

from .conftest import HOST

pytestmark = pytest.mark.usefixtures("socket_enabled")


def _args(port: int, **overrides: object) -> argparse.Namespace:
    base = {
        "host": HOST,
        "port": port,
        "group_format": "unpadded",
        "timeout": 0.3,
        "quiet": 0.05,
        "listen": 0,
        "jsonl": None,
        "allow_writes": False,
        "set_power": None,
        "set_mute": None,
        "set_source": None,
        "write_group_format": "unpadded",
        "power_timeout": 0.3,
    }
    return argparse.Namespace(**{**base, **overrides})


async def test_probe_is_read_only_by_default(amp: MockAmplifier, tmp_path) -> None:
    amp.state = MockState(power=False, muted=True, source="03")
    log = tmp_path / "t.jsonl"
    assert await probe.run(_args(amp.port, group_format="both", jsonl=str(log))) == 0  # type: ignore[attr-defined]
    allowed = {b"#1,01", b"#1,03", b"#3,01", b"#13,01", b"#13,02", b"#01,01", b"#01,03", b"#03,01"}
    assert set(amp.received) <= allowed
    assert amp.state == MockState(power=False, muted=True, source="03")
    assert '"kind": "FRAME"' in log.read_text()


async def test_probe_reports_silent_amplifier(amp: MockAmplifier) -> None:
    amp.behaviour.unresponsive = True
    assert await probe.run(_args(amp.port)) == 1  # type: ignore[attr-defined]


async def test_probe_reports_unreachable_bridge() -> None:
    with socket.socket() as s:
        s.bind((HOST, 0))
        port = s.getsockname()[1]
    assert await probe.run(_args(port)) == 2


async def test_probe_writes_only_with_opt_in(amp: MockAmplifier) -> None:
    args = _args(amp.port, allow_writes=True, set_mute="on", set_source="05")  # type: ignore[attr-defined]
    assert await probe.run(args) == 0
    assert amp.state.muted is True
    assert amp.state.source == "05"


async def test_probe_listen_window_is_fixed(amp: MockAmplifier) -> None:
    """Pushes during --listen must not extend the window (seen on hardware)."""

    async def keep_pushing() -> None:
        muted = False
        while True:
            muted = not muted
            await amp.front_panel(muted=muted)
            # Slower than the 0.05 s quiet gap (queries still end), faster than
            # the 0.5 s listen window (which used to restart on every push).
            await asyncio.sleep(0.2)

    pusher = asyncio.create_task(keep_pushing())
    try:
        started = time.monotonic()
        async with asyncio.timeout(5):  # fail, don't hang, if the window restarts
            assert await probe.run(_args(amp.port, listen=0.5)) == 0  # type: ignore[attr-defined]
        elapsed = time.monotonic() - started
    finally:
        pusher.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await pusher
    # Five queries plus a 0.5 s window; without the fix this never ends while pushes flow.
    assert elapsed < 2.0


def test_probe_cli_refuses_writes_without_opt_in(monkeypatch, capsys) -> None:
    monkeypatch.setattr("sys.argv", ["probe.py", HOST, "1", "--set-power", "on"])
    with pytest.raises(SystemExit):
        probe.main()
    assert "--allow-writes" in capsys.readouterr().err


async def test_mock_reports_documented_errors(amp: MockAmplifier) -> None:
    proc = amp._process
    assert proc(b"#7,01") == ["#00,01"]  # unknown group
    assert proc(b"#1,09") == ["#00,02"]  # unknown number
    assert proc(b"#1,02,5") == ["#00,03"]  # bad data
    assert proc(b"#3,04,10") == ["#00,03"]  # MP3 is not a CXA81 source


async def test_mock_observed_cxa81_standby(amp: MockAmplifier) -> None:
    """Mirrors hardware-validation.md runs C and E."""
    amp.behaviour.standby_mode = "observed_cxa81"
    amp.behaviour.protocol_version = "1.1"
    amp.state = MockState(power=False, muted=False, source="00")
    proc = amp._process
    assert proc(b"#1,01") == ["#02,01,0"]
    assert proc(b"#01,01") == ["#02,01,0"]
    assert proc(b"#1,03") == ["#00,04"]
    assert proc(b"#3,01") == ["#00,04"]
    assert proc(b"#1,04,1") == ["#00,04"]
    assert proc(b"#3,04,04") == ["#00,04"]
    assert proc(b"#13,01") == ["#14,01,1.1"]
    assert proc(b"#13,02")[0].startswith("#14,02,")
    assert proc(b"#1,02,1") == ["#02,01,1", "#04,01,00", "#02,03,0"]
    assert proc(b"#1,02,1") == ["#02,01,1"]  # already on: no wake burst
    assert proc(b"#1,02,0") == ["#02,01,0"]
