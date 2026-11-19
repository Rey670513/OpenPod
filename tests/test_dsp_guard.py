import json
import pytest
from openpod.editor import PresetEditor


def test_valid_preset_dsp_allocation():
    preset = PresetEditor("Richie Sambora.pgp")
    alloc = preset.check_dsp_allocation()

    assert alloc["valid"] is True
    assert alloc["amp_count"] == 1
    assert alloc["cab_ir_count"] == 1
    assert alloc["wah_count"] == 1
    assert alloc["vol_count"] == 1
    assert alloc["fx_loop_count"] == 1
    assert alloc["eq_count"] == 1
    assert alloc["user_fx_count"] == 4
    assert alloc["errors"] == []


def test_over_budget_user_fx_allocation(tmp_path):
    preset_data = {
        "data": {
            "meta": {"name": "Too Many FX"},
            "tone": {
                "dsp0": {
                    "block0": {"@model": "HD2_DistScream808Mono", "@type": 0, "@position": 0},
                    "block1": {"@model": "HD2_DistMinotaur", "@type": 0, "@position": 1},
                    "block2": {"@model": "HD2_DelayElephantManStereo", "@type": 5, "@position": 2},
                    "block3": {"@model": "HD2_Chorus70sChorusStereo", "@type": 0, "@position": 3},
                    "block4": {"@model": "HD2_FM4VoiceBox", "@type": 0, "@position": 4},
                }
            },
        }
    }
    test_file = tmp_path / "over_dsp.pgp"
    test_file.write_text(json.dumps(preset_data))

    preset = PresetEditor(test_file)
    alloc = preset.check_dsp_allocation()

    assert alloc["valid"] is False
    assert alloc["user_fx_count"] == 5
    assert any("User FX limit exceeded" in err for err in alloc["errors"])

    with pytest.raises(ValueError, match="User FX limit exceeded"):
        preset.validate(strict_dsp=True)
