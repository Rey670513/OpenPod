"""Pure-Python guitar tone preview simulator and Windows audio playback.

Renders an approximate local audio preview of a PresetEditor's Amp Drive,
4-band tone stack (Bass/Mid/Treble/Presence), Cab/IR LowCut & HighCut filters,
distortion boost, and output level — with zero external dependencies.
"""

from __future__ import annotations

import atexit
from io import BytesIO
import math
from pathlib import Path
import random
import struct
import sys
import tempfile
import wave

from openpod.editor import PresetEditor


DEFAULT_SAMPLE_RATE = 22050


class _Biquad:
    """Direct Form II transposed biquad filter (Audio EQ Cookbook)."""

    __slots__ = ("b0", "b1", "b2", "a1", "a2", "z1", "z2")

    def __init__(self, b0: float, b1: float, b2: float, a0: float, a1: float, a2: float):
        inv_a0 = 1.0 / a0
        self.b0 = b0 * inv_a0
        self.b1 = b1 * inv_a0
        self.b2 = b2 * inv_a0
        self.a1 = a1 * inv_a0
        self.a2 = a2 * inv_a0
        self.z1 = 0.0
        self.z2 = 0.0

    def process(self, samples: list[float]) -> list[float]:
        b0, b1, b2, a1, a2 = self.b0, self.b1, self.b2, self.a1, self.a2
        z1, z2 = self.z1, self.z2
        out = [0.0] * len(samples)
        for i, x in enumerate(samples):
            y = b0 * x + z1
            z1 = b1 * x - a1 * y + z2
            z2 = b2 * x - a2 * y
            out[i] = y
        self.z1, self.z2 = z1, z2
        return out

    @classmethod
    def highpass(cls, freq: float, sample_rate: int, q: float = 0.7071) -> "_Biquad":
        nyq = sample_rate * 0.48
        f = max(20.0, min(nyq, freq))
        w0 = 2.0 * math.pi * f / sample_rate
        cos_w = math.cos(w0)
        alpha = math.sin(w0) / (2.0 * q)
        return cls(
            (1.0 + cos_w) * 0.5,
            -(1.0 + cos_w),
            (1.0 + cos_w) * 0.5,
            1.0 + alpha,
            -2.0 * cos_w,
            1.0 - alpha,
        )

    @classmethod
    def lowpass(cls, freq: float, sample_rate: int, q: float = 0.7071) -> "_Biquad":
        nyq = sample_rate * 0.48
        f = max(120.0, min(nyq, freq))
        w0 = 2.0 * math.pi * f / sample_rate
        cos_w = math.cos(w0)
        alpha = math.sin(w0) / (2.0 * q)
        return cls(
            (1.0 - cos_w) * 0.5,
            1.0 - cos_w,
            (1.0 - cos_w) * 0.5,
            1.0 + alpha,
            -2.0 * cos_w,
            1.0 - alpha,
        )

    @classmethod
    def peaking(cls, freq: float, gain_db: float, sample_rate: int, q: float = 1.0) -> "_Biquad":
        nyq = sample_rate * 0.48
        f = max(40.0, min(nyq, freq))
        a = 10.0 ** (gain_db / 40.0)
        w0 = 2.0 * math.pi * f / sample_rate
        cos_w = math.cos(w0)
        alpha = math.sin(w0) / (2.0 * q)
        return cls(
            1.0 + alpha * a,
            -2.0 * cos_w,
            1.0 - alpha * a,
            1.0 + alpha / a,
            -2.0 * cos_w,
            1.0 - alpha / a,
        )

    @classmethod
    def low_shelf(cls, freq: float, gain_db: float, sample_rate: int) -> "_Biquad":
        nyq = sample_rate * 0.48
        f = max(40.0, min(nyq, freq))
        a = 10.0 ** (gain_db / 40.0)
        w0 = 2.0 * math.pi * f / sample_rate
        cos_w = math.cos(w0)
        sin_w = math.sin(w0)
        sqrt_a = math.sqrt(a)
        alpha = sin_w * 0.5 * math.sqrt(2.0)
        two_sqrt_a_alpha = 2.0 * sqrt_a * alpha
        return cls(
            a * ((a + 1.0) - (a - 1.0) * cos_w + two_sqrt_a_alpha),
            2.0 * a * ((a - 1.0) - (a + 1.0) * cos_w),
            a * ((a + 1.0) - (a - 1.0) * cos_w - two_sqrt_a_alpha),
            (a + 1.0) + (a - 1.0) * cos_w + two_sqrt_a_alpha,
            -2.0 * ((a - 1.0) + (a + 1.0) * cos_w),
            (a + 1.0) + (a - 1.0) * cos_w - two_sqrt_a_alpha,
        )

    @classmethod
    def high_shelf(cls, freq: float, gain_db: float, sample_rate: int) -> "_Biquad":
        nyq = sample_rate * 0.48
        f = max(120.0, min(nyq, freq))
        a = 10.0 ** (gain_db / 40.0)
        w0 = 2.0 * math.pi * f / sample_rate
        cos_w = math.cos(w0)
        sin_w = math.sin(w0)
        sqrt_a = math.sqrt(a)
        alpha = sin_w * 0.5 * math.sqrt(2.0)
        two_sqrt_a_alpha = 2.0 * sqrt_a * alpha
        return cls(
            a * ((a + 1.0) + (a - 1.0) * cos_w + two_sqrt_a_alpha),
            -2.0 * a * ((a - 1.0) + (a + 1.0) * cos_w),
            a * ((a + 1.0) + (a - 1.0) * cos_w - two_sqrt_a_alpha),
            (a + 1.0) - (a - 1.0) * cos_w + two_sqrt_a_alpha,
            2.0 * ((a - 1.0) - (a + 1.0) * cos_w),
            (a + 1.0) - (a - 1.0) * cos_w - two_sqrt_a_alpha,
        )


def _karplus_strong_note(
    freq: float,
    num_samples: int,
    sample_rate: int,
    rng: random.Random,
    decay: float = 0.996,
) -> list[float]:
    period = max(2, int(round(sample_rate / freq)))
    ring = [rng.uniform(-1.0, 1.0) for _ in range(period)]
    out = [0.0] * num_samples
    idx = 0
    for i in range(num_samples):
        cur = ring[idx]
        nxt = ring[(idx + 1) % period]
        out[i] = cur
        ring[idx] = 0.5 * decay * (cur + nxt)
        idx = (idx + 1) % period
    return out


def generate_guitar_riff(
    sample_rate: int = DEFAULT_SAMPLE_RATE,
    duration: float = 2.0,
) -> list[float]:
    """Generate a deterministic Karplus-Strong plucked electric guitar DI riff."""
    total_samples = max(1, int(sample_rate * duration))
    buf = [0.0] * total_samples
    rng = random.Random(42)

    # E major / power-chord strummed arpeggio (E2, B2, E3, G#3, B3)
    notes = [
        (0.00, 82.41, 0.42),
        (0.04, 123.47, 0.36),
        (0.08, 164.81, 0.34),
        (0.12, 207.65, 0.28),
        (0.60, 110.00, 0.38),
        (0.64, 164.81, 0.34),
        (0.68, 220.00, 0.30),
        (1.15, 123.47, 0.38),
        (1.19, 185.00, 0.34),
        (1.23, 246.94, 0.30),
    ]
    for start_sec, freq, amp in notes:
        start_idx = int(start_sec * sample_rate)
        if start_idx >= total_samples:
            continue
        length = total_samples - start_idx
        note_samples = _karplus_strong_note(freq, length, sample_rate, rng)
        for j, sample in enumerate(note_samples):
            buf[start_idx + j] += sample * amp

    # Fade out the final 40 ms cleanly to prevent clicks
    fade_len = min(total_samples, int(sample_rate * 0.04))
    for i in range(fade_len):
        buf[total_samples - 1 - i] *= i / fade_len

    peak = max((abs(s) for s in buf), default=1.0)
    if peak > 1e-6:
        scale = 0.65 / peak
        buf = [s * scale for s in buf]
    return buf


def _load_wav_mono(path: str | Path, max_seconds: float = 3.0) -> tuple[list[float], int]:
    with wave.open(str(path), "rb") as wav:
        n_channels = wav.getnchannels()
        sampwidth = wav.getsampwidth()
        framerate = wav.getframerate()
        n_frames = wav.getnframes()

        if sampwidth != 2:
            raise ValueError(f"Only 16-bit PCM WAV is supported, got {sampwidth * 8}-bit")
        if n_channels < 1 or framerate <= 0:
            raise ValueError("Invalid WAV format")

        max_frames = max(1, int(framerate * max_seconds))
        raw = wav.readframes(min(n_frames, max_frames))

    frame_bytes = 2 * n_channels
    count = len(raw) // frame_bytes
    if count == 0:
        return [0.0], framerate

    unpacked = struct.unpack(f"<{count * n_channels}h", raw[: count * frame_bytes])
    if n_channels == 1:
        return [s / 32768.0 for s in unpacked], framerate
    scale = 32768.0 * n_channels
    return [
        sum(unpacked[i : i + n_channels]) / scale
        for i in range(0, len(unpacked), n_channels)
    ], framerate


def _encode_wav_bytes(samples: list[float], sample_rate: int) -> bytes:
    buf = BytesIO()
    with wave.open(buf, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(sample_rate)
        pcm = [
            max(-32767, min(32767, int(round(s * 32767.0))))
            for s in samples
        ]
        wav.writeframes(struct.pack(f"<{len(pcm)}h", *pcm))
    return buf.getvalue()


class AudioPreviewEngine:
    """Render approximate local audio previews from a PresetEditor."""

    @classmethod
    def render_samples(
        cls,
        preset: PresetEditor,
        samples: list[float],
        sample_rate: int = DEFAULT_SAMPLE_RATE,
        snapshot_index: int | None = None,
    ) -> list[float]:
        if not samples:
            return []

        snap = None
        if snapshot_index is not None:
            snapshots = preset.snapshots
            if 0 <= snapshot_index < len(snapshots):
                snap = snapshots[snapshot_index]

        def is_enabled(block) -> bool:
            if snap is not None:
                return snap.get_block_enabled(block)
            return block.enabled

        def get_param(block, name: str, default: float) -> float:
            try:
                if snap is not None and name in block.parameters:
                    return float(snap.get_parameter(block, name))
                return float(block.get(name))
            except (KeyError, TypeError, ValueError):
                return default

        signal = list(samples)

        # 1. Pre-amp overdrive / distortion boost if an active Dist block exists
        dist_boost = 1.0
        for block in preset.blocks:
            model = str(block.model or "")
            if model.startswith("HD2_Dist") and is_enabled(block):
                gain = max(0.0, min(1.0, get_param(block, "Gain", 0.5)))
                dist_boost += gain * 3.5

        # 2. Amp stage: asymmetric tube-style soft clipping + 4-band tone stack
        try:
            amp = preset.amp
            amp_active = is_enabled(amp)
        except KeyError:
            amp = None
            amp_active = False

        if amp is not None and amp_active:
            drive = max(0.0, min(1.0, get_param(amp, "Drive", 0.5)))
            bass = max(0.0, min(1.0, get_param(amp, "Bass", 0.5)))
            mid = max(0.0, min(1.0, get_param(amp, "Mid", 0.5)))
            treble = max(0.0, min(1.0, get_param(amp, "Treble", 0.5)))
            presence = max(0.0, min(1.0, get_param(amp, "Presence", 0.5)))
            master = max(0.0, min(1.0, get_param(amp, "Master", 0.5)))

            pre_gain = (1.0 + (drive ** 1.6) * 14.0) * dist_boost
            post_scale = (0.35 + 0.65 * master) / math.tanh(max(1.0, pre_gain * 0.45))

            driven = [0.0] * len(signal)
            for i, x in enumerate(signal):
                g = x * pre_gain
                # Slight asymmetry for warmer even-order harmonics
                y = math.tanh(g + 0.08 * g * g) - 0.08 * math.tanh(0.0)
                driven[i] = y * post_scale
            signal = driven

            # 4-band tone stack around neutral 0.5 (-9 dB .. +9 dB)
            signal = _Biquad.low_shelf(180.0, (bass - 0.5) * 18.0, sample_rate).process(signal)
            signal = _Biquad.peaking(800.0, (mid - 0.5) * 18.0, sample_rate, q=0.9).process(signal)
            signal = _Biquad.high_shelf(3000.0, (treble - 0.5) * 16.0, sample_rate).process(signal)
            signal = _Biquad.high_shelf(5500.0, (presence - 0.5) * 14.0, sample_rate).process(signal)
        elif dist_boost > 1.0:
            signal = [math.tanh(x * dist_boost) for x in signal]

        # 3. Cab / IR speaker contour (LowCut, HighCut, Level)
        cab_block = None
        if preset.has_cab:
            cab_block = preset.cab
        elif preset.has_ir:
            cab_block = preset.ir

        if cab_block is not None and is_enabled(cab_block):
            low_cut_key = "Low Cut" if "Low Cut" in cab_block.data else "LowCut"
            high_cut_key = "High Cut" if "High Cut" in cab_block.data else "HighCut"
            low_cut = get_param(cab_block, low_cut_key, 80.0)
            high_cut = get_param(cab_block, high_cut_key, 7500.0)
            cab_level_db = max(-24.0, min(12.0, get_param(cab_block, "Level", 0.0)))

            if low_cut > 20.0:
                signal = _Biquad.highpass(low_cut, sample_rate).process(signal)
            if high_cut < sample_rate * 0.48:
                signal = _Biquad.lowpass(high_cut, sample_rate).process(signal)
                # Double-pole cab roll-off for realistic guitar speaker smoothness
                signal = _Biquad.lowpass(high_cut, sample_rate).process(signal)

            cab_gain = 10.0 ** (cab_level_db / 20.0)
            signal = [x * cab_gain for x in signal]

        # 4. Output gain + safety soft-limiter
        out_gain_db = 0.0
        try:
            if preset.output.gain is not None:
                out_gain_db = max(-24.0, min(12.0, float(preset.output.gain)))
        except (KeyError, TypeError, ValueError):
            out_gain_db = 0.0

        out_scale = 10.0 ** (out_gain_db / 20.0)
        return [math.tanh(x * out_scale * 0.9) * 0.92 for x in signal]

    @classmethod
    def render_wav_bytes(
        cls,
        preset: PresetEditor,
        source_wav: str | Path | None = None,
        *,
        snapshot_index: int | None = None,
        max_seconds: float = 3.0,
    ) -> bytes:
        if source_wav is not None:
            samples, sample_rate = _load_wav_mono(source_wav, max_seconds=max_seconds)
        else:
            sample_rate = DEFAULT_SAMPLE_RATE
            samples = generate_guitar_riff(sample_rate=sample_rate, duration=min(2.0, max_seconds))

        processed = cls.render_samples(
            preset,
            samples,
            sample_rate=sample_rate,
            snapshot_index=snapshot_index,
        )
        return _encode_wav_bytes(processed, sample_rate)


class AudioPlayer:
    """Asynchronous WAV player using Windows `winsound` with managed temp file."""

    def __init__(self):
        self._temp_path: Path | None = None
        atexit.register(self._cleanup_temp_file)

    @staticmethod
    def is_supported() -> bool:
        return sys.platform == "win32"

    def _cleanup_temp_file(self) -> None:
        if self._temp_path is not None:
            try:
                self._temp_path.unlink(missing_ok=True)
            except OSError:
                pass
            self._temp_path = None

    def play_wav_bytes(self, wav_bytes: bytes) -> None:
        if not self.is_supported():
            raise RuntimeError("Direct audio playback requires Windows (use Export Preview WAV on other OS)")
        import winsound

        self.stop()
        with tempfile.NamedTemporaryFile(
            prefix="openpod_preview_",
            suffix=".wav",
            delete=False,
        ) as temp_file:
            temp_file.write(wav_bytes)
            temp_path = Path(temp_file.name)

        self._temp_path = temp_path
        try:
            winsound.PlaySound(
                str(temp_path),
                winsound.SND_FILENAME | winsound.SND_ASYNC,
            )
        except Exception:
            self._cleanup_temp_file()
            raise

    def stop(self) -> None:
        if self.is_supported():
            import winsound

            winsound.PlaySound(None, winsound.SND_PURGE)
        self._cleanup_temp_file()
