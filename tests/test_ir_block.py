import json
import pytest
from openpod.editor import PresetEditor
from openpod.editor.effects import IR


def test_ir_block_parsing_and_editing(tmp_path):
    preset_data = {
        "data": {
            "meta": {"name": "IR Test Preset"},
            "tone": {
                "dsp0": {
                    "block1": {"@model": "HD2_AmpBrit2204", "@type": 1, "@position": 1, "Drive": 0.5},
                    "block2": {
                        "@model": "HD2_ImpulseResponse1024",
                        "@type": 3,
                        "@position": 2,
                        "Index": 12,
                        "HighCut": 8000.0,
                        "LowCut": 100.0,
                        "Mix": 1.0,
                        "Level": 0.0,
                    },
                }
            },
        }
    }
    preset_file = tmp_path / "ir_preset.pgp"
    preset_file.write_text(json.dumps(preset_data))

    preset = PresetEditor(preset_file)

    assert preset.has_ir is True
    assert preset.has_cab is False
    assert isinstance(preset.ir, IR)
    assert preset.ir.index == 12
    assert preset.ir.high_cut == 8000.0
    assert preset.ir.low_cut == 100.0

    # Modify and save
    preset.ir.index = 24
    preset.ir.high_cut = 6500.0
    output = tmp_path / "ir_saved.pgp"
    preset.save(output)

    reloaded = PresetEditor(output)
    assert reloaded.ir.index == 24
    assert reloaded.ir.high_cut == 6500.0

    # cab access on IR-only preset gives informative message
    with pytest.raises(KeyError, match="preset uses an IR block"):
        _ = reloaded.cab
