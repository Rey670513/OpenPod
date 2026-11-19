from openpod.editor import PresetEditor


def test_preset_exposes_four_snapshots():
    preset = PresetEditor("Richie Sambora.pgp")

    assert len(preset.snapshots) == 4
    assert [snapshot.name for snapshot in preset.snapshots] == [
        "SNAPSHOT 1",
        "SNAPSHOT 2",
        "SNAPSHOT 3",
        "SNAPSHOT 4",
    ]


def test_snapshot_name_change_survives_save_and_reload(tmp_path):
    preset = PresetEditor("Richie Sambora.pgp")
    output = tmp_path / "renamed-snapshot.pgp"

    preset.snapshots[1].name = 42
    preset.save(output)

    reloaded = PresetEditor(output)

    assert reloaded.snapshots[1].name == "42"


def test_snapshot_properties_index_and_valid():
    preset = PresetEditor("Richie Sambora.pgp")
    snap0 = preset.snapshots[0]

    assert snap0.index == 0
    assert isinstance(snap0.valid, bool)


def test_preset_snapshot_lookup_by_index_and_name():
    import pytest

    preset = PresetEditor("Richie Sambora.pgp")

    assert preset.snapshot(0).name == "SNAPSHOT 1"
    assert preset.snapshot("SNAPSHOT 2").index == 1

    with pytest.raises(KeyError, match="NonExistent"):
        preset.snapshot("NonExistent")


def test_snapshot_parser_handles_partial_or_missing_snapshots():
    from openpod.parser.snapshot import SnapshotParser

    assert SnapshotParser({}).parse() == []

