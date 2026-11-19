import json
from pathlib import Path
import pytest
from openpod.editor import PresetEditor


PRESET_SAMPLES = [
    Path("ModernRock.pgp"),
    Path("Richie Sambora.pgp"),
    Path("src/openpod/templates/richie_sambora.pgp"),
]


@pytest.mark.parametrize("preset_path", PRESET_SAMPLES)
def test_comprehensive_roundtrip_and_key_preservation(preset_path, tmp_path):
    if not preset_path.exists():
        pytest.skip(f"{preset_path} does not exist")

    original_raw = preset_path.read_text(encoding="utf-8")
    original_data = json.loads(original_raw)

    editor = PresetEditor(preset_path)
    assert editor.validate() is True

    # Validate metadata
    assert editor.metadata.name == original_data["data"]["meta"]["name"]

    # Validate amp and cab access
    assert editor.amp is not None
    assert editor.cab is not None

    # Save to temp path
    output = tmp_path / f"roundtrip_{preset_path.name}"
    editor.save(output)

    # Reload and verify complete fidelity
    reloaded = PresetEditor(output)
    reloaded_data = json.loads(output.read_text(encoding="utf-8"))

    # Assert deep equality of preserved structure
    assert reloaded_data == editor.data
    assert reloaded.metadata == editor.metadata
    assert len(reloaded.blocks) == len(editor.blocks)
    assert len(reloaded.snapshots) == len(editor.snapshots)


def test_preset_preserves_unknown_extra_keys(tmp_path):
    # Testing principle: "Jangan menghapus data yang tidak dikenal"
    sample = Path("Richie Sambora.pgp")
    data = json.loads(sample.read_text(encoding="utf-8"))

    # Add unknown custom hardware attributes
    data["data"]["meta"]["custom_unknown_field"] = "preserved_value"
    data["data"]["tone"]["dsp0"]["block0"]["@unknown_hardware_tag"] = 9999
    data["data"]["tone"]["dsp0"]["block0"]["UnknownParam"] = 12.34

    test_file = tmp_path / "unknown_keys.pgp"
    test_file.write_text(json.dumps(data), encoding="utf-8")

    editor = PresetEditor(test_file)
    output = tmp_path / "unknown_keys_saved.pgp"
    editor.save(output)

    saved_data = json.loads(output.read_text(encoding="utf-8"))
    assert saved_data["data"]["meta"]["custom_unknown_field"] == "preserved_value"
    assert saved_data["data"]["tone"]["dsp0"]["block0"]["@unknown_hardware_tag"] == 9999
    assert saved_data["data"]["tone"]["dsp0"]["block0"]["UnknownParam"] == 12.34
