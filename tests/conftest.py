import math
from pathlib import Path
import struct
import wave

import pytest


REPO_ROOT = Path(__file__).resolve().parent.parent
TEMPLATE_PRESET = (
    REPO_ROOT / "src" / "openpod" / "templates" / "richie_sambora.pgp"
)


def write_synthetic_wav(
    path: Path,
    frequency: float = 1000.0,
    duration: float = 0.5,
    sample_rate: int = 44100,
    amplitude: float = 0.5,
    channels: int = 1,
    leading_silence: float = 0.0,
) -> Path:
    """Generate a deterministic 16-bit PCM WAV file for testing."""
    silence_frames = int(leading_silence * sample_rate)
    tone_frames = int(duration * sample_rate)
    with wave.open(str(path), "wb") as wav_file:
        wav_file.setnchannels(channels)
        wav_file.setsampwidth(2)
        wav_file.setframerate(sample_rate)
        frames = bytearray()
        if silence_frames > 0:
            frames.extend(b"\x00\x00" * (silence_frames * channels))
        for i in range(tone_frames):
            val = int(
                amplitude
                * 32767.0
                * math.sin(2.0 * math.pi * frequency * (i / sample_rate))
            )
            clamped = max(-32768, min(32767, val))
            sample_bytes = struct.pack("<h", clamped)
            frames.extend(sample_bytes * channels)
        wav_file.writeframes(frames)
    return path


@pytest.fixture
def sample_preset_path() -> Path:
    return TEMPLATE_PRESET


@pytest.fixture
def make_wav(tmp_path):
    def _factory(filename: str = "sample.wav", **kwargs) -> Path:
        return write_synthetic_wav(tmp_path / filename, **kwargs)

    return _factory
