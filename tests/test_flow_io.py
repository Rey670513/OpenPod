import pytest
from openpod.editor import PresetEditor


def test_preset_input_and_output_access(tmp_path):
    preset = PresetEditor("Richie Sambora.pgp")
    output_file = tmp_path / "io_preset.pgp"

    # Input adjustments
    assert hasattr(preset.input, "noise_gate")
    preset.input.noise_gate = True
    preset.input.threshold = -50.0
    preset.input.decay = 0.25

    assert preset.input.noise_gate is True
    assert preset.input.threshold == -50.0
    assert preset.input.decay == 0.25

    # Output adjustments
    assert hasattr(preset.output, "gain")
    preset.output.gain = 1.5
    preset.output.pan = 0.5

    assert preset.output.gain == 1.5
    assert preset.output.pan == 0.5

    # Test rejection of non-finite values
    with pytest.raises(ValueError, match="finite"):
        preset.input.threshold = float("nan")

    with pytest.raises(ValueError, match="finite"):
        preset.output.gain = float("inf")

    # Save and reload
    preset.save(output_file)
    reloaded = PresetEditor(output_file)

    assert reloaded.input.noise_gate is True
    assert reloaded.input.threshold == -50.0
    assert reloaded.output.gain == 1.5
    assert reloaded.output.pan == 0.5
