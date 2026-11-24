import math
import struct
import wave
import pytest

from openpod.matcher.analyzer import AudioAnalyzer, AudioFeatures


def create_synthetic_wav(path, frequency=1000.0, duration=0.5, sample_rate=44100, amplitude=0.5):
    """Generate a clean sine wave PCM WAV file for deterministic testing."""
    num_samples = int(duration * sample_rate)
    with wave.open(str(path), "wb") as wav_file:
        wav_file.setnchannels(1)  # Mono
        wav_file.setsampwidth(2)  # 16-bit
        wav_file.setframerate(sample_rate)
        frames = bytearray()
        for i in range(num_samples):
            val = int(amplitude * 32767.0 * math.sin(2.0 * math.pi * frequency * (i / sample_rate)))
            frames.extend(struct.pack("<h", max(-32768, min(32767, val))))
        wav_file.writeframes(frames)


def test_audio_analyzer_extracts_features_from_wav(tmp_path):
    wav_path = tmp_path / "mid_tone.wav"
    create_synthetic_wav(wav_path, frequency=1000.0, duration=0.2)

    features = AudioAnalyzer.analyze_wav(wav_path)

    assert isinstance(features, AudioFeatures)
    assert 0.0 <= features.bass_energy <= 1.0
    assert 0.0 <= features.mid_energy <= 1.0
    assert 0.0 <= features.treble_energy <= 1.0
    assert 0.0 <= features.presence_energy <= 1.0
    assert 0.0 <= features.drive_estimate <= 1.0

    # 1000 Hz is in the Mid frequency range (300 Hz - 2500 Hz), so mid energy should dominate
    assert features.mid_energy > features.bass_energy
    assert features.mid_energy > features.presence_energy


def test_audio_analyzer_detects_low_frequency_bias(tmp_path):
    low_wav = tmp_path / "low_tone.wav"
    create_synthetic_wav(low_wav, frequency=150.0, duration=0.2)

    features = AudioAnalyzer.analyze_wav(low_wav)
    assert features.bass_energy > features.treble_energy
    assert features.bass_energy > features.presence_energy
