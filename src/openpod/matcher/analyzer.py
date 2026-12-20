"""
Audio analysis for tone matching.
"""

from dataclasses import dataclass
import math
from pathlib import Path
import struct
import wave


@dataclass(slots=True)
class AudioFeatures:
    """Extracted acoustic and spectral features from audio."""

    bass_energy: float
    mid_energy: float
    treble_energy: float
    presence_energy: float
    drive_estimate: float


def _fft(x: list[complex]) -> list[complex]:
    """Cooley-Tukey radix-2 FFT in pure Python (zero external dependencies)."""
    n = len(x)
    if n <= 1:
        return x
    even = _fft(x[0::2])
    odd = _fft(x[1::2])
    t = [math.e ** (-2j * math.pi * k / n) * odd[k] for k in range(n // 2)]
    return [even[k] + t[k] for k in range(n // 2)] + [even[k] - t[k] for k in range(n // 2)]


class AudioAnalyzer:
    """Analyze PCM audio files to extract guitar tone spectral and dynamic characteristics."""

    @classmethod
    def analyze_wav(cls, path: str | Path, fft_size: int = 2048) -> AudioFeatures:
        if (
            isinstance(fft_size, bool)
            or not isinstance(fft_size, int)
            or fft_size < 2
            or (fft_size & (fft_size - 1)) != 0
        ):
            raise ValueError("fft_size must be a power of 2 >= 2")

        wav_path = Path(path)
        with wave.open(str(wav_path), "rb") as wav:
            n_channels = wav.getnchannels()
            sampwidth = wav.getsampwidth()
            framerate = wav.getframerate()
            n_frames = wav.getnframes()

            if sampwidth != 2:
                raise ValueError(f"Only 16-bit PCM WAV is supported, got {sampwidth * 8}-bit")
            if n_channels < 1:
                raise ValueError(f"Invalid channel count: {n_channels}")
            if framerate <= 0:
                raise ValueError(f"Invalid sample rate: {framerate}")

            # Read up to 2 seconds (or at least 4 FFT windows) to capture sustained tone
            max_frames = max(fft_size * 4, framerate * 2)
            read_count = min(n_frames, max_frames)
            raw_data = wav.readframes(read_count)

        # Unpack samples and downmix all channels to mono in [-1.0, 1.0]
        frame_bytes = 2 * n_channels
        sample_count = len(raw_data) // frame_bytes
        if sample_count == 0:
            return AudioFeatures(0.0, 0.0, 0.0, 0.0, 0.0)

        unpacked = struct.unpack(
            f"<{sample_count * n_channels}h",
            raw_data[: sample_count * frame_bytes],
        )

        if n_channels == 1:
            samples = [s / 32768.0 for s in unpacked]
        elif n_channels == 2:
            samples = [
                (unpacked[i] + unpacked[i + 1]) / 65536.0
                for i in range(0, len(unpacked), 2)
            ]
        else:
            scale = 32768.0 * n_channels
            samples = [
                sum(unpacked[i : i + n_channels]) / scale
                for i in range(0, len(unpacked), n_channels)
            ]

        peak = max(abs(s) for s in samples)
        if peak < 1e-6:
            return AudioFeatures(0.0, 0.0, 0.0, 0.0, 0.0)

        # Split into non-overlapping frames of fft_size and select up to 4 most active frames
        frames: list[tuple[float, list[float]]] = []
        for start in range(0, len(samples), fft_size):
            chunk = samples[start : start + fft_size]
            if len(chunk) < fft_size:
                if frames:
                    break
                chunk = chunk + [0.0] * (fft_size - len(chunk))
            energy = sum(s * s for s in chunk) / fft_size
            frames.append((energy, chunk))

        frames.sort(key=lambda item: item[0], reverse=True)
        selected_frames = [chunk for _, chunk in frames[:4]]

        hann_weights = [
            0.5 * (1.0 - math.cos(2.0 * math.pi * i / (fft_size - 1)))
            for i in range(fft_size)
        ]

        half_n = fft_size // 2
        magnitudes = [0.0] * half_n
        for frame in selected_frames:
            complex_samples = [
                complex(frame[i] * hann_weights[i], 0.0)
                for i in range(fft_size)
            ]
            spectrum = _fft(complex_samples)
            for i in range(half_n):
                magnitudes[i] += abs(spectrum[i])

        frame_count = len(selected_frames)
        magnitudes = [m / frame_count for m in magnitudes]

        bin_hz = framerate / fft_size
        nyquist = framerate / 2.0

        def band_energy(low_hz: float, high_hz: float) -> float:
            if low_hz >= nyquist or half_n <= 1:
                return 0.0
            low_bin = max(1, min(half_n - 1, int(low_hz / bin_hz)))
            high_bin = max(low_bin, min(half_n - 1, int(min(high_hz, nyquist) / bin_hz)))
            sub = magnitudes[low_bin : high_bin + 1]
            return sum(sub) / len(sub)

        raw_bass = band_energy(80.0, 300.0)
        raw_mid = band_energy(300.0, 2500.0)
        raw_treble = band_energy(2500.0, 6000.0)
        raw_presence = band_energy(6000.0, 12000.0)

        total = raw_bass + raw_mid + raw_treble + raw_presence + 1e-9
        bass_n = min(1.0, (raw_bass / total) * 2.0)
        mid_n = min(1.0, (raw_mid / total) * 2.0)
        treble_n = min(1.0, (raw_treble / total) * 2.0)
        presence_n = min(1.0, (raw_presence / total) * 2.0)

        # Dynamic analysis on active frames: estimate drive from crest factor
        active_samples = [s for frame in selected_frames for s in frame]
        active_peak = max(abs(s) for s in active_samples)
        rms = math.sqrt(sum(s * s for s in active_samples) / len(active_samples)) + 1e-9
        crest = active_peak / rms  # Lower crest factor indicates saturated/compressed signal
        # Map crest factor 1.2..5.0 to drive 1.0..0.1
        drive = max(0.0, min(1.0, 1.0 - ((crest - 1.2) / 3.8)))

        return AudioFeatures(
            bass_energy=round(bass_n, 3),
            mid_energy=round(mid_n, 3),
            treble_energy=round(treble_n, 3),
            presence_energy=round(presence_n, 3),
            drive_estimate=round(drive, 3),
        )
