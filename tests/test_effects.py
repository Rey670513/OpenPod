import math
import pytest
from openpod.editor import PresetEditor
from openpod.editor.effects import Delay, Distortion, EQ, Volume, Wah


def test_distortion_effect_editor(tmp_path):
    preset = PresetEditor("Richie Sambora.pgp")
    dist_block = preset.find_model("HD2_DistScream808Mono")
    distortion = Distortion(dist_block.data)

    assert distortion.model == "HD2_DistScream808Mono"
    distortion.gain = 0.65
    distortion.tone = 0.50
    distortion.level = 0.80

    assert distortion.gain == 0.65
    assert distortion.tone == 0.50
    assert distortion.level == 0.80

    with pytest.raises(ValueError, match="finite"):
        distortion.gain = float("nan")


def test_delay_effect_editor():
    preset = PresetEditor("Richie Sambora.pgp")
    delay_block = preset.find_model("HD2_DelayElephantManStereo")
    delay = Delay(delay_block.data)

    assert delay.model == "HD2_DelayElephantManStereo"
    delay.mix = 0.45
    delay.feedback = 0.35
    delay.time = 0.55

    assert delay.mix == 0.45
    assert delay.feedback == 0.35
    assert delay.time == 0.55

    with pytest.raises(ValueError, match="finite"):
        delay.mix = float("inf")


def test_wah_and_volume_effect_editors():
    preset = PresetEditor("Richie Sambora.pgp")
    wah = Wah(preset.find_model("HD2_WahFasselStereo").data)
    vol = Volume(preset.find_model("HD2_VolPanVolStereo").data)

    wah.pedal = 0.9
    vol.pedal = 0.75

    assert wah.pedal == 0.9
    assert vol.pedal == 0.75
