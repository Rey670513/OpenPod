from pathlib import Path
import tkinter as tk
import pytest

from openpod import PresetEditor
from openpod.__main__ import main as cli_main
from openpod.editor import Amp, Block, Cab, IR
from openpod.gui.theme import classify_block, short_model_name


def test_classify_block_and_short_model_name():
    assert classify_block(Amp({"@model": "HD2_AmpBrit2204"}))[0] == "AMP"
    assert classify_block(Cab({"@model": "HD2_Cab4x12Blackback30"}))[0] == "CAB"
    assert classify_block(IR({"@model": "HD2_ImpulseResponse1024"}))[0] == "IR"
    assert classify_block(Block({"@model": "HD2_DistScream808Mono"}))[0] == "DIST"
    assert classify_block(Block({"@model": "HD2_DelayElephantManStereo"}))[0] == "DELAY"
    assert classify_block(Block({"@model": "VIC_ReverbShimmer"}))[0] == "REVERB"
    assert classify_block(Block({"@model": "HD2_CompressorDeluxeComp"}))[0] == "DYN"
    assert classify_block(Block({"@model": "HD2_LooperOneSwitch"}))[0] == "LOOPER"

    assert short_model_name("HD2_AmpBrit2204") == "Brit2204"
    assert short_model_name("HD2_DistScream808Mono") == "Scream808"
    assert short_model_name("HD2_DelayElephantManStereo") == "ElephantMan"
    assert short_model_name("VIC_ReverbShimmer") == "Shimmer"
    assert short_model_name(None) == "Unknown"


def test_cli_gui_dispatches_to_launch_gui(monkeypatch):
    called = []

    def fake_launch(initial_file=None):
        called.append(initial_file)

    import openpod.gui as gui_mod

    monkeypatch.setattr(gui_mod, "launch_gui", fake_launch)
    monkeypatch.setattr("sys.argv", ["openpod", "gui", "demo.pgp"])

    cli_main()

    assert called == ["demo.pgp"]


def test_openpod_app_loads_edits_and_matches_audio(tmp_path, sample_preset_path, make_wav):
    from openpod.gui import OpenPodApp

    try:
        app = OpenPodApp(initial_file=sample_preset_path)
    except tk.TclError:
        pytest.skip("Tk display not available in headless environment")

    try:
        app.withdraw()
        app.update_idletasks()

        assert app.preset is not None
        assert app.preset.name == "Richie Sambora"
        assert "DSP OK" in app.dsp_badge_var.get()

        # Edit preset name and tempo via UI variables
        app.name_var.set("Studio Rock")
        app._apply_preset_name()
        app.tempo_var.set("132.5")
        app._apply_global_tempo()
        assert app.preset.name == "Studio Rock"
        assert app.preset.tempo == 132.5
        assert app._dirty is True

        # Switch blocks and snapshots without errors
        app._select_block(1)
        app._select_snapshot(2)
        app.update_idletasks()

        # Run tone matcher end-to-end inside the GUI
        wav = make_wav("gui_match.wav", frequency=950.0, duration=0.2)
        app._last_matched_wav = wav
        app.match_name_var.set("GUI Matched Lead")
        assert app._run_tone_match() is True
        assert app.preset.name == "GUI Matched Lead"
        assert app.preset.filename is None

        # Save to temp path and reload
        out = tmp_path / "gui_saved.pgp"
        app.preset.save(out)
        reloaded = PresetEditor(out)
        assert reloaded.validate() is True
        assert reloaded.name == "GUI Matched Lead"
    finally:
        app.destroy()


def test_openpod_app_audio_preview_and_live_midi_tab(sample_preset_path):
    from openpod.gui import OpenPodApp
    from openpod.midi import CC_SNAPSHOT, MidiDeviceInfo, MockMidiBackend

    class SilentTestPlayer:
        def __init__(self):
            self.played_bytes = []
            self.stopped = 0

        def play_wav_bytes(self, wav_bytes: bytes) -> None:
            self.played_bytes.append(wav_bytes)

        def stop(self) -> None:
            self.stopped += 1

    player = SilentTestPlayer()
    backend = MockMidiBackend([MidiDeviceInfo(index=0, name="Line 6 POD Go")])

    try:
        app = OpenPodApp(
            initial_file=sample_preset_path,
            midi_backend=backend,
            audio_player=player,
        )
    except tk.TclError:
        pytest.skip("Tk display not available in headless environment")

    try:
        app.withdraw()
        app.update_idletasks()

        # Audio preview button plays rendered WAV bytes through player
        assert app.play_audio_preview() is True
        assert len(player.played_bytes) == 1
        assert player.played_bytes[0].startswith(b"RIFF")
        app.stop_audio_preview()
        assert player.stopped == 1

        # Live USB MIDI connect + send snapshot message
        assert app.toggle_midi_connection() is True
        assert app.midi.is_connected is True
        app._midi_action(lambda: app.midi.select_snapshot(1), "Live Snapshot 2")
        assert (0xB0, CC_SNAPSHOT, 1) in backend.sent_messages

        assert app.toggle_midi_connection() is False
        assert app.midi.is_connected is False
    finally:
        app.destroy()
