import json
import pytest

from openpod import AudioAnalyzer, ModernRock, PresetEditor, ToneMatcher
from openpod.__main__ import main
from openpod.editor import Amp, Volume
from openpod.matcher import AudioFeatures
from openpod.parser.binary import BinaryReader, BinaryWriter


# --- Priority 1: Template safety, UTF-8, NaN guard, CLI, AudioAnalyzer ---


def test_generated_and_matched_presets_do_not_point_to_package_template():
    mr = ModernRock()
    assert mr.filename is None
    with pytest.raises(ValueError, match="filename is required"):
        mr.save()

    matched = ToneMatcher.from_features(
        AudioFeatures(0.4, 0.6, 0.5, 0.4, 0.7), name="Safe Match"
    )
    assert matched.filename is None
    with pytest.raises(ValueError, match="filename is required"):
        matched.save()


def test_preset_editor_requires_filename_or_data():
    with pytest.raises(ValueError, match="filename or data is required"):
        PresetEditor()


def test_preset_editor_handles_raw_utf8_names(tmp_path, sample_preset_path):
    data = json.loads(sample_preset_path.read_text(encoding="utf-8"))
    data["data"]["meta"]["name"] = "Café — Rock 🔥"
    source = tmp_path / "utf8_source.pgp"
    source.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

    preset = PresetEditor(source)
    assert preset.name == "Café — Rock 🔥"

    output = tmp_path / "utf8_out.pgp"
    preset.save(output)
    assert PresetEditor(output).name == "Café — Rock 🔥"


def test_save_rejects_nan_values_without_corrupting_file(tmp_path, sample_preset_path):
    source = tmp_path / "clean.pgp"
    original_text = sample_preset_path.read_text(encoding="utf-8")
    source.write_text(original_text, encoding="utf-8")

    preset = PresetEditor(source)
    preset.data["data"]["tone"]["dsp0"]["block3"]["Drive"] = float("nan")

    with pytest.raises(ValueError):
        preset.save()

    assert source.read_text(encoding="utf-8") == original_text


def test_assign_expression_rejects_non_finite_and_bool_values(sample_preset_path):
    preset = PresetEditor(sample_preset_path)
    wah = preset.find_model("HD2_WahFasselStereo")

    with pytest.raises(ValueError, match="controller"):
        preset.assign_expression(wah, controller=True)
    with pytest.raises(ValueError, match="min_val"):
        preset.assign_expression(wah, min_val=float("nan"))
    with pytest.raises(ValueError, match="max_val"):
        preset.assign_expression(wah, max_val=float("inf"))
    with pytest.raises(ValueError, match="min_val"):
        preset.assign_expression(wah, min_val=False)


def test_cli_inspect_and_export_report_invalid_structure_cleanly(
    monkeypatch, capsys, tmp_path
):
    bad_json = tmp_path / "empty_obj.pgp"
    bad_json.write_text("{}", encoding="utf-8")

    monkeypatch.setattr("sys.argv", ["openpod", "inspect", str(bad_json)])
    with pytest.raises(SystemExit) as error:
        main()
    assert error.value.code == 2
    assert "struktur preset tidak valid" in capsys.readouterr().err

    out_json = tmp_path / "out.json"
    monkeypatch.setattr(
        "sys.argv", ["openpod", "export-json", str(bad_json), str(out_json)]
    )
    with pytest.raises(SystemExit) as error:
        main()
    assert error.value.code == 2
    assert "struktur preset tidak valid" in capsys.readouterr().err


def test_audio_analyzer_silent_wav_returns_zero_drive(make_wav):
    silent = make_wav("silent.wav", amplitude=0.0, duration=0.2)
    features = AudioAnalyzer.analyze_wav(silent)

    assert features == AudioFeatures(0.0, 0.0, 0.0, 0.0, 0.0)


def test_audio_analyzer_low_sample_rate_does_not_crash(make_wav):
    low_sr = make_wav("low_sr.wav", frequency=1000.0, sample_rate=8000, duration=0.4)
    features = AudioAnalyzer.analyze_wav(low_sr)

    assert features.presence_energy == 0.0
    assert 0.0 <= features.mid_energy <= 1.0


def test_audio_analyzer_skips_leading_silence_to_detect_tone(make_wav):
    delayed_tone = make_wav(
        "delayed.wav",
        frequency=1000.0,
        leading_silence=0.25,
        duration=0.3,
        amplitude=0.6,
    )
    features = AudioAnalyzer.analyze_wav(delayed_tone)

    assert features.mid_energy > features.bass_energy
    assert features.mid_energy > features.presence_energy


def test_audio_analyzer_supports_multichannel_wav(make_wav):
    quad = make_wav("quad.wav", frequency=150.0, channels=4, duration=0.2)
    features = AudioAnalyzer.analyze_wav(quad)

    assert features.bass_energy > features.treble_energy
    assert features.bass_energy > features.presence_energy


@pytest.mark.parametrize("bad_fft", [0, 1, -1024, 1000, True])
def test_audio_analyzer_rejects_invalid_fft_size(make_wav, bad_fft):
    wav = make_wav("valid.wav", duration=0.1)
    with pytest.raises(ValueError, match="power of 2"):
        AudioAnalyzer.analyze_wav(wav, fft_size=bad_fft)


# --- Priority 2: Amp, Volume, Snapshot, Footswitch, Binary ---


@pytest.mark.parametrize("attr", ["drive", "bass", "mid", "treble", "presence", "master"])
def test_amp_property_setters_reject_booleans(sample_preset_path, attr):
    preset = PresetEditor(sample_preset_path)
    with pytest.raises(ValueError, match="between 0.0 and 1.0"):
        setattr(preset.amp, attr, True)


def test_amp_model_safely_returns_none_when_missing():
    assert Amp({}).model is None


def test_cab_supports_spaced_high_cut_and_low_cut_keys_in_place():
    from openpod.editor import Cab

    cab = Cab(
        {
            "@model": "HD2_Cab1x6x9SoupProEllipse",
            "@type": 2,
            "Low Cut": 130.0,
            "High Cut": 12600.0,
            "Distance": 2.5,
            "Level": 1.5,
        }
    )

    assert cab.low_cut == 130.0
    assert cab.high_cut == 12600.0

    cab.low_cut = 110.0
    cab.high_cut = 10500.0

    assert cab.data["Low Cut"] == 110.0
    assert cab.data["High Cut"] == 10500.0
    assert "LowCut" not in cab.data
    assert "HighCut" not in cab.data


def test_volume_taper_uses_boolean_schema(sample_preset_path):
    preset = PresetEditor(sample_preset_path)
    vol = Volume(preset.find_model("HD2_VolPanVolStereo").data)

    vol.volume_taper = True
    assert vol.volume_taper is True
    assert type(vol.data["VolumeTaper"]) is bool

    vol.volume_taper = False
    assert vol.volume_taper is False
    assert type(vol.data["VolumeTaper"]) is bool


def test_snapshot_set_parameter_works_with_partial_snapshots(
    tmp_path, sample_preset_path
):
    data = json.loads(sample_preset_path.read_text(encoding="utf-8"))
    del data["data"]["tone"]["snapshot2"]
    del data["data"]["tone"]["snapshot3"]
    partial_file = tmp_path / "partial.pgp"
    partial_file.write_text(json.dumps(data), encoding="utf-8")

    preset = PresetEditor(partial_file)
    assert len(preset.snapshots) == 2

    preset.snapshots[0].set_parameter(preset.amp, "Drive", 0.35)
    assert preset.snapshots[0].get_parameter(preset.amp, "Drive") == 0.35


def test_snapshot_revert_parameter_cleans_up_controller_when_all_reverted(
    sample_preset_path,
):
    preset = PresetEditor(sample_preset_path)
    amp = preset.amp
    preset.snapshots[0].set_parameter(amp, "Drive", 0.9)
    preset.snapshots[1].set_parameter(amp, "Drive", 0.3)

    preset.snapshots[0].revert_parameter(amp, "Drive")
    ctrl = preset.data["data"]["tone"]["controller"]["dsp0"]["block3"]["Drive"]
    assert ctrl["@max"] <= 0.6

    for snap in preset.snapshots:
        snap.revert_parameter(amp, "Drive")

    assert "block3" not in preset.data["data"]["tone"]["controller"]["dsp0"]


def test_snapshot_copy_from_copies_tempo_and_clears_stale_keys(sample_preset_path):
    preset = PresetEditor(sample_preset_path)
    snap0 = preset.snapshots[0]
    snap1 = preset.snapshots[1]

    snap0.tempo = 145.0
    snap0._data.pop("controllers", None)
    snap1._data["controllers"] = {"dsp0": {"block3": {"Drive": {"@value": 0.9}}}}

    snap1.copy_from(snap0)

    assert snap1.tempo == 145.0
    assert "controllers" not in snap1._data


def test_tempo_and_snapshot_lookup_reject_booleans(sample_preset_path):
    preset = PresetEditor(sample_preset_path)

    with pytest.raises(ValueError, match="finite number"):
        preset.tempo = True
    with pytest.raises(ValueError, match="finite number"):
        preset.snapshots[0].tempo = False
    with pytest.raises(KeyError):
        preset.snapshot(True)


def test_footswitch_read_does_not_mutate_preset_until_written(sample_preset_path):
    preset = PresetEditor(sample_preset_path)
    fs_dsp0 = preset.data["data"]["tone"]["footswitch"]["dsp0"]
    assert "block3" not in fs_dsp0

    fs = preset.footswitch(preset.amp)
    assert fs.index == 0
    assert fs.label == ""
    assert "block3" not in fs_dsp0

    fs.index = 7
    fs.label = "Amp Boost"
    assert fs_dsp0["block3"]["@fs_index"] == 7
    assert fs_dsp0["block3"]["@fs_label"] == "Amp Boost"


def test_binary_reader_and_writer_edge_cases():
    reader = BinaryReader(b"\x01\x02")
    with pytest.raises(ValueError, match="non-negative"):
        reader.read_bytes(-1)

    writer = BinaryWriter()
    with pytest.raises(ValueError, match="non-negative"):
        writer.write_string("abc", size=-1)

    # Multi-byte UTF-8 truncation stays valid UTF-8 on character boundary
    writer.write_string("Café🔥", size=6)
    encoded = writer.to_bytes()
    assert len(encoded) == 6
    decoded = BinaryReader(encoded).read_string(6)
    assert decoded == "Café"
