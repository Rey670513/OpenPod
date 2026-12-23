from io import BytesIO
import wave
import pytest

from openpod import AudioPreviewEngine, ModernRock, PresetEditor
from openpod.audio import generate_guitar_riff


def test_generate_guitar_riff_is_deterministic_and_bounded():
    a = generate_guitar_riff(sample_rate=11025, duration=0.2)
    b = generate_guitar_riff(sample_rate=11025, duration=0.2)

    assert a == b
    assert len(a) == int(11025 * 0.2)
    assert max(abs(s) for s in a) > 0.1
    assert max(abs(s) for s in a) <= 1.0


def test_audio_preview_renders_valid_wav_from_builtin_and_custom_wav(make_wav):
    preset = ModernRock()

    builtin_wav = AudioPreviewEngine.render_wav_bytes(preset, max_seconds=0.3)
    with wave.open(BytesIO(builtin_wav), "rb") as w:
        assert w.getnchannels() == 1
        assert w.getsampwidth() == 2
        assert w.getnframes() > 0

    custom_path = make_wav("di_input.wav", frequency=220.0, duration=0.2)
    custom_wav = AudioPreviewEngine.render_wav_bytes(
        preset, source_wav=custom_path, max_seconds=0.2
    )
    with wave.open(BytesIO(custom_wav), "rb") as w:
        assert w.getnchannels() == 1
        assert w.getsampwidth() == 2
        assert w.getframerate() == 44100


def test_audio_preview_reflects_amp_drive_cab_and_snapshot_changes(sample_preset_path):
    riff = generate_guitar_riff(sample_rate=11025, duration=0.2)

    clean = PresetEditor(sample_preset_path)
    clean.amp.drive = 0.05
    clean.cab.high_cut = 1500.0
    out_clean = AudioPreviewEngine.render_samples(clean, riff, sample_rate=11025)

    lead = PresetEditor(sample_preset_path)
    lead.amp.drive = 0.95
    lead.cab.high_cut = 9000.0
    out_lead = AudioPreviewEngine.render_samples(lead, riff, sample_rate=11025)

    assert out_clean != out_lead

    # Snapshot override must change preview when snapshot_index is passed
    clean.snapshots[1].set_parameter(clean.amp, "Drive", 0.95)
    out_snap1 = AudioPreviewEngine.render_samples(
        clean, riff, sample_rate=11025, snapshot_index=1
    )
    assert out_snap1 != out_clean


def test_audio_preview_handles_empty_samples():
    preset = ModernRock()
    assert AudioPreviewEngine.render_samples(preset, []) == []


def test_audio_player_plays_async_on_windows_and_cleans_up_temp_file():
    from openpod import AudioPlayer

    if not AudioPlayer.is_supported():
        pytest.skip("Windows winsound playback test")

    preset = ModernRock()
    wav_bytes = AudioPreviewEngine.render_wav_bytes(preset, max_seconds=0.05)

    player = AudioPlayer()
    player.play_wav_bytes(wav_bytes)
    temp_path = player._temp_path
    assert temp_path is not None and temp_path.exists()

    player.stop()
    assert player._temp_path is None
    assert not temp_path.exists()
