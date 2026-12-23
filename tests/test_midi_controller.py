import pytest

from openpod.midi import (
    CC_ALL_BYPASS,
    CC_BANK_LSB,
    CC_EXP1,
    CC_EXP2,
    CC_EXP_TOE,
    CC_SNAPSHOT,
    CC_TAP_TEMPO,
    CC_TUNER,
    FOOTSWITCH_CCS,
    MidiDeviceInfo,
    MockMidiBackend,
    PodGoMidiController,
)


def test_midi_controller_auto_detects_pod_go_and_sends_messages():
    backend = MockMidiBackend(
        devices=[
            MidiDeviceInfo(index=0, name="Microsoft GS Wavetable Synth"),
            MidiDeviceInfo(index=1, name="Line 6 POD Go"),
        ]
    )
    ctrl = PodGoMidiController(channel=1, backend=backend)

    found = ctrl.find_pod_go_device()
    assert found is not None and found.index == 1

    with ctrl:
        assert ctrl.is_connected is True
        assert ctrl.connected_device_name == "Line 6 POD Go"

        ctrl.select_preset(program=15, setlist=1)
        ctrl.select_snapshot(2)
        ctrl.trigger_footswitch(4)
        ctrl.set_expression(1, 0.5)
        ctrl.set_expression(2, 1.0)
        ctrl.toggle_exp_toe_switch()
        ctrl.tap_tempo()
        ctrl.set_tuner(True)
        ctrl.set_tuner(False)
        ctrl.set_all_bypass(True)
        ctrl.set_all_bypass(False)

    assert ctrl.is_connected is False
    assert backend.sent_messages == [
        (0xB0, CC_BANK_LSB, 1),
        (0xC0, 15, 0),
        (0xB0, CC_SNAPSHOT, 2),
        (0xB0, FOOTSWITCH_CCS[4], 127),
        (0xB0, CC_EXP1, 64),
        (0xB0, CC_EXP2, 127),
        (0xB0, CC_EXP_TOE, 127),
        (0xB0, CC_TAP_TEMPO, 127),
        (0xB0, CC_TUNER, 127),
        (0xB0, CC_TUNER, 0),
        (0xB0, CC_ALL_BYPASS, 0),
        (0xB0, CC_ALL_BYPASS, 127),
    ]


def test_midi_controller_channel_encoding_and_validation():
    backend = MockMidiBackend([MidiDeviceInfo(index=0, name="POD Go USB")])
    ctrl = PodGoMidiController(channel=4, backend=backend)
    ctrl.connect(0)

    ctrl.select_snapshot(3)
    ctrl.send_program_change(7)
    assert backend.sent_messages == [
        (0xB3, CC_SNAPSHOT, 3),
        (0xC3, 7, 0),
    ]

    with pytest.raises(ValueError, match="channel"):
        ctrl.channel = 17
    with pytest.raises(ValueError, match="channel"):
        ctrl.channel = True
    with pytest.raises(ValueError, match="snapshot"):
        ctrl.select_snapshot(4)
    with pytest.raises(ValueError, match="fs_number"):
        ctrl.trigger_footswitch(7)
    with pytest.raises(ValueError, match="value"):
        ctrl.set_expression(1, float("nan"))
    with pytest.raises(ValueError, match="value"):
        ctrl.set_expression(1, True)

    ctrl.disconnect()
    with pytest.raises(RuntimeError, match="not connected"):
        ctrl.tap_tempo()


def test_midi_controller_raises_when_pod_go_not_found():
    backend = MockMidiBackend([MidiDeviceInfo(index=0, name="Generic Synth")])
    ctrl = PodGoMidiController(backend=backend)
    with pytest.raises(RuntimeError, match="POD Go tidak ditemukan"):
        ctrl.connect()
