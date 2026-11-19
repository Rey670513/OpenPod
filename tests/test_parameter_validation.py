import pytest

import pytest

from openpod.editor import PresetEditor


def test_missing_parameter_raises_key_error():
    preset = PresetEditor("Richie Sambora.pgp")

    delay = preset.find_model("HD2_DelayElephantManStereo")

    with pytest.raises(KeyError):
        delay.parameter("DoesNotExist").value


def test_metadata_is_not_a_parameter():
    preset = PresetEditor("Richie Sambora.pgp")

    delay = preset.find_model("HD2_DelayElephantManStereo")

    with pytest.raises(KeyError):
        delay.parameter("@model")


def test_parameter_type_updates_after_value_change():
    preset = PresetEditor("Richie Sambora.pgp")

    delay = preset.find_model("HD2_DelayElephantManStereo")
    parameter = delay.parameter("Mix")

    assert parameter.type is float

    parameter.value = 1

    assert parameter.value == 1
    assert parameter.type is int


@pytest.mark.parametrize("value", [float("nan"), float("inf"), float("-inf")])
def test_block_rejects_non_finite_numeric_values(value):
    preset = PresetEditor("Richie Sambora.pgp")
    delay = preset.find_model("HD2_DelayElephantManStereo")
    original_mix = delay.get("Mix")

    with pytest.raises(ValueError, match="finite"):
        delay.set("Mix", value)

    assert delay.get("Mix") == original_mix


@pytest.mark.parametrize("value", [float("nan"), float("inf"), float("-inf")])
def test_cab_setters_reject_non_finite_values(value):
    preset = PresetEditor("Richie Sambora.pgp")
    cab = preset.cab

    with pytest.raises(ValueError, match="finite"):
        cab.low_cut = value

    with pytest.raises(ValueError, match="finite"):
        cab.high_cut = value

    with pytest.raises(ValueError, match="finite"):
        cab.distance = value

    with pytest.raises(ValueError, match="finite"):
        cab.level = value

