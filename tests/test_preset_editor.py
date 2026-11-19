from pathlib import Path

from openpod.editor import PresetEditor


def test_preset_name_can_be_changed():
    preset = PresetEditor("Richie Sambora.pgp")

    preset.name = "Soul Blues"

    assert preset.name == "Soul Blues"


def test_preset_name_change_survives_save_and_reload(tmp_path):
    preset = PresetEditor("Richie Sambora.pgp")
    output = tmp_path / "renamed-preset.pgp"

    preset.name = 42
    preset.save(output)

    reloaded = PresetEditor(output)

    assert reloaded.name == "42"


def test_save_without_filename_overwrites_loaded_preset(tmp_path):
    source = tmp_path / "source.pgp"
    source.write_bytes(Path("Richie Sambora.pgp").read_bytes())
    preset = PresetEditor(source)

    preset.name = "Saved in place"
    preset.save()

    reloaded = PresetEditor(source)

    assert reloaded.name == "Saved in place"


def test_preset_editor_exposes_metadata():
    from openpod.models.metadata import Metadata

    preset = PresetEditor("Richie Sambora.pgp")
    metadata = preset.metadata

    assert isinstance(metadata, Metadata)
    assert metadata.name == "Richie Sambora"
    assert metadata.application == "POD Go Edit"
    assert metadata.app_version == 38797312


def test_preset_editor_validates_structure_and_reports_missing_sections(tmp_path):
    import json
    import pytest

    bad_file = tmp_path / "bad_structure.pgp"
    bad_file.write_text(json.dumps({"not_data": {}}))

    with pytest.raises(ValueError, match="struktur preset tidak valid"):
        PresetEditor(bad_file)


def test_preset_editor_full_validation(tmp_path):
    import json
    import pytest

    # Preset without tone fails full validate()
    minimal_file = tmp_path / "no_tone.pgp"
    minimal_file.write_text(json.dumps({"data": {"meta": {"name": "Test"}}}))
    preset = PresetEditor(minimal_file)
    with pytest.raises(ValueError, match="'tone' tidak ditemukan"):
        preset.validate()

    # Preset with complete tone succeeds validate()
    complete = PresetEditor("Richie Sambora.pgp")
    assert complete.validate() is True


