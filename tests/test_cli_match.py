import pytest

from openpod.__main__ import main
from openpod.editor import PresetEditor


def test_cli_match_generates_valid_preset(monkeypatch, capsys, tmp_path, make_wav):
    wav_file = make_wav("sample_guitar.wav", frequency=1200.0, duration=0.2)
    output_file = tmp_path / "matched_tone.pgp"

    monkeypatch.setattr(
        "sys.argv",
        ["openpod", "match", str(wav_file), "--output", str(output_file), "--name", "Solo Match"],
    )

    main()

    captured = capsys.readouterr().out
    assert "Berhasil membuat preset 'Solo Match'" in captured

    assert output_file.exists()
    preset = PresetEditor(output_file)
    assert preset.validate() is True
    assert preset.name == "Solo Match"


def test_cli_match_reports_missing_audio_file(monkeypatch, capsys, tmp_path):
    missing_wav = tmp_path / "missing.wav"
    output_file = tmp_path / "out.pgp"

    monkeypatch.setattr(
        "sys.argv",
        ["openpod", "match", str(missing_wav), "--output", str(output_file)],
    )

    with pytest.raises(SystemExit) as error:
        main()

    assert error.value.code == 2
    assert "file audio tidak ditemukan" in capsys.readouterr().err
