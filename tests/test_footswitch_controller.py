import pytest
from openpod.editor import PresetEditor


def test_preset_footswitch_read_and_assign(tmp_path):
    preset = PresetEditor("Richie Sambora.pgp")
    dist = preset.find_model("HD2_DistScream808Mono")

    fs = preset.footswitch(dist)
    assert fs.index == 5
    assert fs.label == "Scream 808"
    assert fs.led_color == 13676288
    assert fs.enabled is True

    # Re-assign footswitch
    preset.assign_footswitch(dist, index=1, label="Overdrive", led_color=65408, momentary=True)
    fs_updated = preset.footswitch(dist)
    assert fs_updated.index == 1
    assert fs_updated.label == "Overdrive"
    assert fs_updated.led_color == 65408
    assert fs_updated.momentary is True

    # Save and reload
    output = tmp_path / "fs_preset.pgp"
    preset.save(output)
    reloaded = PresetEditor(output)
    reloaded_dist = reloaded.find_model("HD2_DistScream808Mono")
    assert reloaded.footswitch(reloaded_dist).label == "Overdrive"


def test_preset_assign_expression_pedal(tmp_path):
    preset = PresetEditor("Richie Sambora.pgp")
    wah = preset.find_model("HD2_WahFasselStereo")

    preset.assign_expression(wah, parameter="Pedal", controller=1, min_val=0.1, max_val=0.95)

    exp_data = preset.data["data"]["tone"]["controller"]["dsp0"]["block0"]["Pedal"]
    assert exp_data["@controller"] == 1
    assert exp_data["@min"] == 0.1
    assert exp_data["@max"] == 0.95
