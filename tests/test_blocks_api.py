from openpod.editor import PresetEditor
from openpod.editor.amp import Amp
from openpod.editor.cab import Cab


def test_preset_blocks():
    preset = PresetEditor("Richie Sambora.pgp")

    blocks = preset.blocks

    assert isinstance(blocks, list)
    assert len(blocks) > 0


def test_preset_blocks_models():
    preset = PresetEditor("Richie Sambora.pgp")

    models = [block.model for block in preset.blocks]

    assert "HD2_AmpBrit2204" in models
    assert "HD2_Cab4x12Blackback30" in models


def test_preset_blocks_uses_typed_amp():
    preset = PresetEditor("Richie Sambora.pgp")

    amp = next(block for block in preset.blocks if block.model == preset.amp.model)

    assert isinstance(amp, Amp)


def test_preset_blocks_uses_typed_cab():
    preset = PresetEditor("Richie Sambora.pgp")

    cab = next(block for block in preset.blocks if block.model == preset.cab.model)

    assert isinstance(cab, Cab)


def test_preset_editor_resolves_amp_and_cab_in_non_standard_slots(tmp_path):
    preset_data = {
        "data": {
            "meta": {"name": "Custom Slot Preset"},
            "tone": {
                "dsp0": {
                    "block1": {"@model": "HD2_AmpBrit2204", "@type": 1, "@position": 1, "Drive": 0.5},
                    "block2": {"@model": "HD2_Cab4x12Blackback30", "@type": 2, "@position": 2, "Level": 0.0},
                }
            },
        }
    }
    preset_file = tmp_path / "custom_slot.pgp"
    import json
    preset_file.write_text(json.dumps(preset_data))

    preset = PresetEditor(preset_file)

    assert isinstance(preset.amp, Amp)
    assert preset.amp.model == "HD2_AmpBrit2204"
    assert isinstance(preset.cab, Cab)
    assert preset.cab.model == "HD2_Cab4x12Blackback30"


def test_preset_editor_raises_key_error_when_amp_or_cab_missing(tmp_path):
    preset_data = {
        "data": {
            "meta": {"name": "No Amp Preset"},
            "tone": {
                "dsp0": {
                    "block1": {"@model": "HD2_DistScream808Mono", "@type": 0, "@position": 1},
                }
            },
        }
    }
    preset_file = tmp_path / "no_amp.pgp"
    import json
    import pytest
    preset_file.write_text(json.dumps(preset_data))

    preset = PresetEditor(preset_file)

    with pytest.raises(KeyError, match="Amp"):
        _ = preset.amp

    with pytest.raises(KeyError, match="Cab"):
        _ = preset.cab


