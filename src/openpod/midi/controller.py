"""Native USB MIDI controller for Line 6 POD Go (zero external dependencies on Windows).

Implements standard Line 6 POD Go MIDI CC & Program Change messages over
Windows WinMM (`winmm.dll`) with a mockable backend for cross-platform testing.
"""

from __future__ import annotations

import ctypes
from dataclasses import dataclass
import math
from numbers import Real
import sys


# Official Line 6 POD Go MIDI CC mapping
CC_EXP1 = 1
CC_EXP2 = 2
CC_BANK_LSB = 32
FOOTSWITCH_CCS = {
    1: 49,
    2: 50,
    3: 51,
    4: 52,
    5: 53,
    6: 54,
}
CC_EXP_TOE = 59
CC_TAP_TEMPO = 64
CC_TUNER = 68
CC_SNAPSHOT = 69
CC_ALL_BYPASS = 70


@dataclass(slots=True)
class MidiDeviceInfo:
    """Represents an available MIDI output device."""

    index: int
    name: str


class MidiBackend:
    """Abstract interface for MIDI output backends."""

    def list_devices(self) -> list[MidiDeviceInfo]:
        raise NotImplementedError

    def open(self, device_index: int) -> None:
        raise NotImplementedError

    def close(self) -> None:
        raise NotImplementedError

    def send_short_message(self, status: int, data1: int, data2: int = 0) -> None:
        raise NotImplementedError

    @property
    def is_open(self) -> bool:
        raise NotImplementedError


class _MIDIOUTCAPSW(ctypes.Structure):
    _fields_ = [
        ("wMid", ctypes.c_ushort),
        ("wPid", ctypes.c_ushort),
        ("vDriverVersion", ctypes.c_uint),
        ("szPname", ctypes.c_wchar * 32),
        ("wTechnology", ctypes.c_ushort),
        ("wVoices", ctypes.c_ushort),
        ("wNotes", ctypes.c_ushort),
        ("wChannelMask", ctypes.c_ushort),
        ("dwSupport", ctypes.c_uint),
    ]


class WinMMBackend(MidiBackend):
    """Native Windows Multimedia API (`winmm.dll`) MIDI output backend."""

    def __init__(self):
        if sys.platform != "win32":
            raise RuntimeError("WinMMBackend is only available on Windows")
        self._winmm = ctypes.windll.winmm
        self._configure_signatures()
        self._handle = ctypes.c_void_p(0)

    def _configure_signatures(self) -> None:
        self._winmm.midiOutGetNumDevs.argtypes = []
        self._winmm.midiOutGetNumDevs.restype = ctypes.c_uint

        self._winmm.midiOutGetDevCapsW.argtypes = [
            ctypes.c_size_t,
            ctypes.POINTER(_MIDIOUTCAPSW),
            ctypes.c_uint,
        ]
        self._winmm.midiOutGetDevCapsW.restype = ctypes.c_uint

        self._winmm.midiOutOpen.argtypes = [
            ctypes.POINTER(ctypes.c_void_p),
            ctypes.c_uint,
            ctypes.c_size_t,
            ctypes.c_size_t,
            ctypes.c_uint,
        ]
        self._winmm.midiOutOpen.restype = ctypes.c_uint

        self._winmm.midiOutShortMsg.argtypes = [ctypes.c_void_p, ctypes.c_uint]
        self._winmm.midiOutShortMsg.restype = ctypes.c_uint

        self._winmm.midiOutClose.argtypes = [ctypes.c_void_p]
        self._winmm.midiOutClose.restype = ctypes.c_uint

    @property
    def is_open(self) -> bool:
        return bool(self._handle.value)

    def list_devices(self) -> list[MidiDeviceInfo]:
        count = int(self._winmm.midiOutGetNumDevs())
        devices: list[MidiDeviceInfo] = []
        caps = _MIDIOUTCAPSW()
        caps_size = ctypes.sizeof(_MIDIOUTCAPSW)
        for idx in range(count):
            res = self._winmm.midiOutGetDevCapsW(idx, ctypes.byref(caps), caps_size)
            if res == 0:
                devices.append(MidiDeviceInfo(index=idx, name=caps.szPname))
        return devices

    def open(self, device_index: int) -> None:
        if self.is_open:
            self.close()
        handle = ctypes.c_void_p(0)
        res = self._winmm.midiOutOpen(ctypes.byref(handle), int(device_index), 0, 0, 0)
        if res != 0:
            raise OSError(f"Failed to open MIDI output device {device_index} (WinMM error {res})")
        self._handle = handle

    def close(self) -> None:
        if self._handle.value:
            self._winmm.midiOutClose(self._handle)
            self._handle = ctypes.c_void_p(0)

    def send_short_message(self, status: int, data1: int, data2: int = 0) -> None:
        if not self.is_open:
            raise RuntimeError("MIDI device is not connected")
        msg = (status & 0xFF) | ((data1 & 0x7F) << 8) | ((data2 & 0x7F) << 16)
        res = self._winmm.midiOutShortMsg(self._handle, msg)
        if res != 0:
            raise OSError(f"Failed to send MIDI message (WinMM error {res})")


class MockMidiBackend(MidiBackend):
    """In-memory MIDI backend for testing and non-Windows environments."""

    def __init__(self, devices: list[MidiDeviceInfo] | None = None):
        self._devices = list(devices) if devices is not None else [
            MidiDeviceInfo(index=0, name="Line 6 POD Go")
        ]
        self._opened_index: int | None = None
        self.sent_messages: list[tuple[int, int, int]] = []

    @property
    def is_open(self) -> bool:
        return self._opened_index is not None

    def list_devices(self) -> list[MidiDeviceInfo]:
        return list(self._devices)

    def open(self, device_index: int) -> None:
        if not any(d.index == device_index for d in self._devices):
            raise ValueError(f"Unknown MIDI device index: {device_index}")
        self._opened_index = device_index

    def close(self) -> None:
        self._opened_index = None

    def send_short_message(self, status: int, data1: int, data2: int = 0) -> None:
        if not self.is_open:
            raise RuntimeError("MIDI device is not connected")
        self.sent_messages.append((status & 0xFF, data1 & 0x7F, data2 & 0x7F))


def _default_backend() -> MidiBackend:
    if sys.platform == "win32":
        return WinMMBackend()
    return MockMidiBackend(devices=[])


def _validate_int_range(name: str, value: int, low: int, high: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not (low <= value <= high):
        raise ValueError(f"{name} must be an integer between {low} and {high}")
    return value


class PodGoMidiController:
    """High-level live USB MIDI controller for Line 6 POD Go."""

    def __init__(self, channel: int = 1, backend: MidiBackend | None = None):
        self.channel = channel
        self._backend = backend if backend is not None else _default_backend()
        self._device_name: str | None = None

    @property
    def channel(self) -> int:
        return self._channel

    @channel.setter
    def channel(self, value: int) -> None:
        self._channel = _validate_int_range("channel", value, 1, 16)

    @property
    def is_connected(self) -> bool:
        return self._backend.is_open

    @property
    def connected_device_name(self) -> str | None:
        return self._device_name if self.is_connected else None

    def list_devices(self) -> list[MidiDeviceInfo]:
        return self._backend.list_devices()

    def find_pod_go_device(self) -> MidiDeviceInfo | None:
        for dev in self.list_devices():
            lower = dev.name.lower()
            if "pod go" in lower or "line 6" in lower:
                return dev
        return None

    def connect(self, device_index: int | None = None) -> MidiDeviceInfo:
        devices = self.list_devices()
        if device_index is None:
            target = self.find_pod_go_device()
            if target is None:
                raise RuntimeError(
                    "Line 6 POD Go tidak ditemukan di daftar USB MIDI. "
                    "Pastikan POD Go terhubung via USB dan menyala."
                )
        else:
            matches = [d for d in devices if d.index == device_index]
            if not matches:
                raise ValueError(f"MIDI device index {device_index} tidak ditemukan")
            target = matches[0]

        self._backend.open(target.index)
        self._device_name = target.name
        return target

    def disconnect(self) -> None:
        self._backend.close()
        self._device_name = None

    def __enter__(self) -> "PodGoMidiController":
        if not self.is_connected:
            self.connect()
        return self

    def __exit__(self, *args) -> None:
        self.disconnect()

    def send_cc(self, cc: int, value: int) -> None:
        cc_num = _validate_int_range("cc", cc, 0, 127)
        val = _validate_int_range("value", value, 0, 127)
        status = 0xB0 | (self._channel - 1)
        self._backend.send_short_message(status, cc_num, val)

    def send_program_change(self, program: int) -> None:
        prog = _validate_int_range("program", program, 0, 127)
        status = 0xC0 | (self._channel - 1)
        self._backend.send_short_message(status, prog, 0)

    def select_preset(self, program: int, setlist: int | None = None) -> None:
        """Select a POD Go preset (0–127) and optional setlist (0=Factory, 1=User)."""
        if setlist is not None:
            bank = _validate_int_range("setlist", setlist, 0, 1)
            self.send_cc(CC_BANK_LSB, bank)
        self.send_program_change(program)

    def select_snapshot(self, snapshot: int) -> None:
        """Switch POD Go to Snapshot 0–3 (Snapshot 1–4)."""
        snap = _validate_int_range("snapshot", snapshot, 0, 3)
        self.send_cc(CC_SNAPSHOT, snap)

    def trigger_footswitch(self, fs_number: int) -> None:
        """Trigger POD Go footswitch FS1–FS6 (CC 49–54)."""
        fs = _validate_int_range("fs_number", fs_number, 1, 6)
        self.send_cc(FOOTSWITCH_CCS[fs], 127)

    def set_expression(self, pedal: int, value: float) -> None:
        """Set EXP1 or EXP2 position (0.0–1.0 -> MIDI 0–127)."""
        p = _validate_int_range("pedal", pedal, 1, 2)
        if isinstance(value, bool) or not isinstance(value, Real) or not math.isfinite(value) or not (0.0 <= value <= 1.0):
            raise ValueError("value must be a finite number between 0.0 and 1.0")
        cc = CC_EXP1 if p == 1 else CC_EXP2
        self.send_cc(cc, int(round(float(value) * 127)))

    def toggle_exp_toe_switch(self) -> None:
        """Toggle between EXP1 and EXP2 via toe switch CC 59."""
        self.send_cc(CC_EXP_TOE, 127)

    def tap_tempo(self) -> None:
        """Send a Tap Tempo pulse (CC 64)."""
        self.send_cc(CC_TAP_TEMPO, 127)

    def set_tuner(self, enabled: bool) -> None:
        """Turn POD Go Tuner screen on or off (CC 68)."""
        self.send_cc(CC_TUNER, 127 if enabled else 0)

    def set_all_bypass(self, bypassed: bool) -> None:
        """Set POD Go All Bypass state (CC 70: 0=bypass, 127=active)."""
        self.send_cc(CC_ALL_BYPASS, 0 if bypassed else 127)
