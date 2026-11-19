from openpod import ModernRock
from openpod.editor import PresetEditor


def test_modern_rock_generator(tmp_path):
    preset = ModernRock()

    assert preset.name == "Modern Rock"
    assert preset.amp.drive == 0.74
    assert preset.cab.high_cut == 7000.0
    assert preset.cab.low_cut == 90.0

    snapshot_names = [s.name for s in preset.snapshots]
    assert snapshot_names == [
        "Crystal Clean",
        "Warm Crunch",
        "Arena Rhythm",
        "Arena Lead",
    ]

    output = tmp_path / "Generated_ModernRock.pgp"
    preset.save(output)

    reloaded = PresetEditor(output)
    assert reloaded.validate() is True
    assert reloaded.name == "Modern Rock"
    assert reloaded.amp.drive == 0.74
    assert reloaded.cab.high_cut == 7000.0
    assert reloaded.cab.low_cut == 90.0
    assert [s.name for s in reloaded.snapshots] == snapshot_names
