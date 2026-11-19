import pytest
from openpod.editor import PresetEditor


def test_preset_tempo_get_and_set(tmp_path):
    preset = PresetEditor("Richie Sambora.pgp")
    output = tmp_path / "tempo_preset.pgp"

    assert preset.tempo == 120.0

    preset.tempo = 135.5
    assert preset.tempo == 135.5
    assert preset.data["data"]["tone"]["global"]["@tempo"] == 135.5

    # Out of range / non-finite rejection
    with pytest.raises(ValueError, match="between 20.0 and 300.0"):
        preset.tempo = 10.0

    with pytest.raises(ValueError, match="between 20.0 and 300.0"):
        preset.tempo = 350.0

    with pytest.raises(ValueError, match="finite"):
        preset.tempo = float("nan")

    # Save and reload
    preset.save(output)
    reloaded = PresetEditor(output)
    assert reloaded.tempo == 135.5


def test_snapshot_tempo():
    preset = PresetEditor("Richie Sambora.pgp")
    snap0 = preset.snapshots[0]
    snap1 = preset.snapshots[1]

    assert snap0.tempo == 120.0
    snap1.tempo = 140.0
    assert snap1.tempo == 140.0
    assert snap0.tempo == 120.0
