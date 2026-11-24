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
        wav_path = Path(path)
        with wave.open(str(wav_path), "rb") as wav:
            n_channels = wav.getnchannels()
            sampwidth = wav.getsampwidth()
            framerate = wav.getframerate()
            n_frames = wav.getnframes()

            read_count = min(n_frames, fft_size * 4)
            raw_data = wav.readframes(read_count)

        if sampwidth != 2:
            raise ValueError(f"Only 16-bit PCM WAV is supported, got {sampwidth * 8}-bit")

        # Unpack samples into floats [-1.0, 1.0]
        sample_count = len(raw_data) // (2 * n_channels)
        unpacked = struct.unpack(f"<{sample_count * n_channels}h", raw_data[: sample_count * n_channels * 2])

        samples = []
        for i in range(sample_count):
            if n_channels == 1:
                val = unpacked[i] / 32768.0
            else:
                val = (unpacked[i * 2] + unpacked[i * 2 + 1]) / 65536.0
            samples.append(val)

        if not samples:
            return AudioFeatures(0.5, 0.5, 0.5, 0.5, 0.5)

        # Truncate or zero-pad to exactly fft_size
        windowed = samples[:fft_size]
        if len(windowed) < fft_size:
            windowed.extend([0.0] * (fft_size - len(windowed)))

        # Apply Hann window to reduce spectral leakage
        hann = [windowed[i] * 0.5 * (1.0 - math.cos(2.0 * math.pi * i / (fft_size - 1))) for i in range(fft_size)]
        complex_samples = [complex(v, 0.0) for v in hann]

        # Compute FFT spectrum
        spectrum = _fft(complex_samples)
        half_n = fft_size // 2
        magnitudes = [abs(spectrum[i]) for i in range(half_n)]

        bin_hz = framerate / fft_size

        def band_energy(low_hz: float, high_hz: float) -> float:
            low_bin = max(1, int(low_hz / bin_hz))
            high_bin = min(half_n - 1, int(high_hz / bin_hz))
            if low_bin >= high_bin:
                return magnitudes[low_bin]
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

        # Dynamic analysis: estimate drive from crest factor
        peak = max(abs(s) for s in samples)
        rms = math.sqrt(sum(s * s for s in samples) / len(samples)) + 1e-9
        crest = peak / rms  # Lower crest factor indicates saturated/compressed signal
        # Map crest factor 1.2..5.0 to drive 1.0..0.1
        drive = max(0.0, min(1.0, 1.0 - ((crest - 1.2) / 3.8)))

        return AudioFeatures(
            bass_energy=round(bass_n, 3),
            mid_energy=round(mid_n, 3),
            treble_energy=round(treble_n, 3),
            presence_energy=round(presence_n, 3),
            drive_estimate=round(drive, 3),
        )
