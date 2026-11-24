from openpod.editor import PresetEditor
from openpod.matcher import AudioFeatures, ToneMatcher
from test_audio_analyzer import create_synthetic_wav


def test_tone_matcher_from_features():
    features = AudioFeatures(
        bass_energy=0.45,
        mid_energy=0.75,
        treble_energy=0.60,
        presence_energy=0.50,
        drive_estimate=0.80,
    )

    preset = ToneMatcher.from_features(features, name="High Gain Lead")

    assert isinstance(preset, PresetEditor)
    assert preset.name == "High Gain Lead"
    assert preset.amp.drive == 0.80
    assert preset.amp.mid == 0.75
    assert preset.amp.bass == 0.45
    assert preset.amp.treble == 0.60
    assert preset.amp.presence == 0.50
    assert preset.validate() is True


def test_tone_matcher_match_audio_end_to_end(tmp_path):
    wav_path = tmp_path / "guitar_track.wav"
    create_synthetic_wav(wav_path, frequency=800.0, duration=0.3)

    preset = ToneMatcher.match_audio(wav_path, name="Matched Guitar")

    assert isinstance(preset, PresetEditor)
    assert preset.name == "Matched Guitar"
    assert preset.validate() is True

    # Save and reload
    output = tmp_path / "matched_guitar.pgp"
    preset.save(output)

    reloaded = PresetEditor(output)
    assert reloaded.validate() is True
    assert reloaded.name == "Matched Guitar"
