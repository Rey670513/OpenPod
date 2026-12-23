"""OpenPod Desktop Studio — Native Tkinter editor for Line 6 POD Go presets."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from openpod import (
    AudioAnalyzer,
    AudioPlayer,
    AudioPreviewEngine,
    ModernRock,
    PodGoMidiController,
    PresetEditor,
    ToneMatcher,
    __version__,
)
from openpod.editor import Amp, Cab, IR
from openpod.matcher import AudioFeatures
from openpod.midi import MidiBackend, MidiDeviceInfo

from .theme import PALETTE, apply_dark_theme, classify_block, short_model_name


AMP_CONTROLS = [
    ("Drive", "drive"),
    ("Bass", "bass"),
    ("Mid", "mid"),
    ("Treble", "treble"),
    ("Presence", "presence"),
    ("Master", "master"),
]


class OpenPodApp(tk.Tk):
    """Main desktop window for editing Line 6 POD Go (.pgp) presets."""

    def __init__(
        self,
        initial_file: str | Path | None = None,
        *,
        midi_backend: MidiBackend | None = None,
        audio_player: AudioPlayer | None = None,
    ):
        super().__init__()
        self.title(f"OpenPod Desktop v{__version__}")
        self.geometry("1160x760")
        self.minsize(960, 640)

        apply_dark_theme(self)

        self.preset: PresetEditor | None = None
        self._dirty: bool = False
        self._selected_block_index: int = 0
        self._selected_snapshot_index: int = 0
        self._last_matched_features: AudioFeatures | None = None
        self._last_matched_wav: Path | None = None
        self._preview_wav_path: Path | None = None
        self._syncing_ui: bool = False

        self.audio_player = audio_player if audio_player is not None else AudioPlayer()
        self.midi = PodGoMidiController(channel=1, backend=midi_backend)
        self._midi_devices: list[MidiDeviceInfo] = []

        self.name_var = tk.StringVar()
        self.tempo_var = tk.StringVar(value="120.0")
        self.dsp_badge_var = tk.StringVar(value="DSP: —")
        self.status_var = tk.StringVar(value="Siap.")

        self._build_menu()
        self._build_toolbar()
        self._build_signal_chain()
        self._build_workspace()
        self._build_statusbar()
        self._bind_shortcuts()

        self.protocol("WM_DELETE_WINDOW", self._on_close)

        if initial_file is not None:
            self.load_file(initial_file)
        else:
            self.new_from_modern_rock(confirm=False)

    # ------------------------------------------------------------------
    # Layout builders
    # ------------------------------------------------------------------

    def _build_menu(self) -> None:
        menubar = tk.Menu(self)

        file_menu = tk.Menu(menubar, tearoff=0)
        file_menu.add_command(label="Open Preset (.pgp)...", accelerator="Ctrl+O", command=self.open_file_dialog)
        file_menu.add_command(label="New from ModernRock", accelerator="Ctrl+N", command=self.new_from_modern_rock)
        file_menu.add_command(label="Tone Match from WAV...", command=self.tone_match_dialog)
        file_menu.add_separator()
        file_menu.add_command(label="Save", accelerator="Ctrl+S", command=self.save_preset)
        file_menu.add_command(label="Save As...", accelerator="Ctrl+Shift+S", command=self.save_preset_as)
        file_menu.add_command(label="Export JSON...", command=self.export_json_dialog)
        file_menu.add_separator()
        file_menu.add_command(label="Exit", command=self._on_close)
        menubar.add_cascade(label="File", menu=file_menu)

        help_menu = tk.Menu(menubar, tearoff=0)
        help_menu.add_command(label="About OpenPod", command=self._show_about)
        menubar.add_cascade(label="Help", menu=help_menu)

        self.config(menu=menubar)

    def _build_toolbar(self) -> None:
        bar = ttk.Frame(self, padding=(12, 6))
        bar.pack(fill="x")

        # Row 1: App title, file/preview actions, and DSP status badge
        row1 = ttk.Frame(bar)
        row1.pack(fill="x", pady=(0, 6))

        ttk.Label(row1, text="OPENPOD", style="Title.TLabel").pack(side="left", padx=(0, 12))

        ttk.Button(row1, text="Open .pgp", command=self.open_file_dialog).pack(side="left", padx=3)
        ttk.Button(row1, text="New ModernRock", command=self.new_from_modern_rock).pack(side="left", padx=3)
        ttk.Button(row1, text="Match .wav", command=self.tone_match_dialog).pack(side="left", padx=3)
        ttk.Button(row1, text="Save", style="Accent.TButton", command=self.save_preset).pack(side="left", padx=(8, 3))
        ttk.Button(row1, text="Save As", command=self.save_preset_as).pack(side="left", padx=3)
        ttk.Button(row1, text="▶ Preview", command=self.play_audio_preview).pack(side="left", padx=(10, 3))
        ttk.Button(row1, text="■ Stop", command=self.stop_audio_preview).pack(side="left", padx=3)

        self.dsp_badge = tk.Label(
            row1,
            textvariable=self.dsp_badge_var,
            bg=PALETTE["surface_alt"],
            fg=PALETTE["ok"],
            font=("Segoe UI Semibold", 9),
            padx=10,
            pady=4,
            relief="flat",
        )
        self.dsp_badge.pack(side="right")

        # Row 2: Preset name & global BPM (never clips on narrower screens)
        row2 = ttk.Frame(bar)
        row2.pack(fill="x")

        ttk.Label(row2, text="Preset:").pack(side="left", padx=(0, 4))
        name_entry = ttk.Entry(row2, textvariable=self.name_var, width=28)
        name_entry.pack(side="left", padx=(0, 14))
        name_entry.bind("<FocusOut>", lambda _e: self._apply_preset_name())
        name_entry.bind("<Return>", lambda _e: self._apply_preset_name())

        ttk.Label(row2, text="BPM:").pack(side="left", padx=(0, 4))
        tempo_spin = ttk.Spinbox(
            row2,
            from_=20.0,
            to=300.0,
            increment=1.0,
            textvariable=self.tempo_var,
            width=8,
            command=self._apply_global_tempo,
        )
        tempo_spin.pack(side="left")
        tempo_spin.bind("<FocusOut>", lambda _e: self._apply_global_tempo())
        tempo_spin.bind("<Return>", lambda _e: self._apply_global_tempo())

    def _build_signal_chain(self) -> None:
        container = ttk.LabelFrame(self, text=" SIGNAL CHAIN (Klik blok untuk edit · Double-click untuk ON/BYPASS) ", padding=(8, 6))
        container.pack(fill="x", padx=12, pady=(0, 8))

        self.chain_canvas = tk.Canvas(
            container,
            height=84,
            bg=PALETTE["surface"],
            highlightthickness=0,
        )
        chain_scroll = ttk.Scrollbar(container, orient="horizontal", command=self.chain_canvas.xview)
        self.chain_canvas.configure(xscrollcommand=chain_scroll.set)

        self.chain_inner = ttk.Frame(self.chain_canvas, style="Surface.TFrame")
        self.chain_window = self.chain_canvas.create_window((0, 0), window=self.chain_inner, anchor="nw")
        self.chain_inner.bind(
            "<Configure>",
            lambda _e: self.chain_canvas.configure(scrollregion=self.chain_canvas.bbox("all")),
        )

        self.chain_canvas.pack(fill="x", expand=True)
        chain_scroll.pack(fill="x")

    def _build_workspace(self) -> None:
        self.notebook = ttk.Notebook(self)
        self.notebook.pack(fill="both", expand=True, padx=12, pady=(0, 6))

        # Tab 1: Amp, Cab/IR & I/O
        self.tab_amp = ttk.Frame(self.notebook, style="Surface.TFrame", padding=12)
        self.notebook.add(self.tab_amp, text="  Amp & Cab / IR  ")
        self._build_amp_cab_tab()

        # Tab 2: Selected Block Inspector
        self.tab_block = ttk.Frame(self.notebook, style="Surface.TFrame", padding=12)
        self.notebook.add(self.tab_block, text="  Block Inspector  ")
        self._build_block_inspector_tab()

        # Tab 3: Snapshots
        self.tab_snapshots = ttk.Frame(self.notebook, style="Surface.TFrame", padding=12)
        self.notebook.add(self.tab_snapshots, text="  Snapshots (1–4)  ")
        self._build_snapshots_tab()

        # Tab 4: Tone Matcher
        self.tab_matcher = ttk.Frame(self.notebook, style="Surface.TFrame", padding=12)
        self.notebook.add(self.tab_matcher, text="  Tone Matcher (.wav)  ")
        self._build_matcher_tab()

        # Tab 5: Audio Preview & Live USB MIDI
        self.tab_live = ttk.Frame(self.notebook, style="Surface.TFrame", padding=12)
        self.notebook.add(self.tab_live, text="  Preview & Live USB  ")
        self._build_live_tab()

        # Tab 6: Info & JSON
        self.tab_info = ttk.Frame(self.notebook, style="Surface.TFrame", padding=12)
        self.notebook.add(self.tab_info, text="  Info & JSON  ")
        self._build_info_tab()

    def _build_amp_cab_tab(self) -> None:
        self.tab_amp.columnconfigure(0, weight=3)
        self.tab_amp.columnconfigure(1, weight=2)
        self.tab_amp.rowconfigure(0, weight=1)

        # Left column: Amp controls
        self.amp_frame = ttk.LabelFrame(self.tab_amp, text=" AMPLIFIER ", padding=12)
        self.amp_frame.grid(row=0, column=0, sticky="nsew", padx=(0, 10))

        self.amp_model_var = tk.StringVar(value="—")
        amp_top = ttk.Frame(self.amp_frame, style="Surface.TFrame")
        amp_top.pack(fill="x", pady=(0, 10))
        ttk.Label(amp_top, textvariable=self.amp_model_var, style="Heading.TLabel").pack(side="left")
        self.amp_enabled_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(
            amp_top,
            text="Enabled",
            variable=self.amp_enabled_var,
            command=self._on_amp_enabled_toggle,
        ).pack(side="right")

        self.amp_vars: dict[str, tk.DoubleVar] = {}
        self.amp_value_labels: dict[str, ttk.Label] = {}
        self.amp_scales: dict[str, ttk.Scale] = {}

        for label, attr in AMP_CONTROLS:
            row = ttk.Frame(self.amp_frame, style="Surface.TFrame")
            row.pack(fill="x", pady=6)
            ttk.Label(row, text=label, style="Surface.TLabel", width=11).pack(side="left")
            var = tk.DoubleVar(value=0.5)
            val_lbl = ttk.Label(row, text="0.50", style="Muted.TLabel", width=6, anchor="e")
            scale = ttk.Scale(
                row,
                from_=0.0,
                to=1.0,
                variable=var,
                orient="horizontal",
                command=lambda v, a=attr, lbl=val_lbl: self._on_amp_slider(a, float(v), lbl),
            )
            scale.pack(side="left", fill="x", expand=True, padx=8)
            val_lbl.pack(side="right")
            self.amp_vars[attr] = var
            self.amp_value_labels[attr] = val_lbl
            self.amp_scales[attr] = scale

        # Right column: Cab/IR + Input/Output
        right_col = ttk.Frame(self.tab_amp, style="Surface.TFrame")
        right_col.grid(row=0, column=1, sticky="nsew")
        right_col.columnconfigure(0, weight=1)

        self.cab_frame = ttk.LabelFrame(right_col, text=" CABINET / IR ", padding=12)
        self.cab_frame.pack(fill="x", pady=(0, 10))
        self.cab_content = ttk.Frame(self.cab_frame, style="Surface.TFrame")
        self.cab_content.pack(fill="x")

        self.io_frame = ttk.LabelFrame(right_col, text=" INPUT GATE & OUTPUT ", padding=12)
        self.io_frame.pack(fill="x")

        self.gate_enabled_var = tk.BooleanVar(value=False)
        self.gate_thresh_var = tk.StringVar(value="-48.0")
        self.gate_decay_var = tk.StringVar(value="0.5")
        self.out_gain_var = tk.StringVar(value="0.0")
        self.out_pan_var = tk.StringVar(value="0.5")

        ttk.Checkbutton(
            self.io_frame,
            text="Input Noise Gate Active",
            variable=self.gate_enabled_var,
            command=self._apply_io_controls,
        ).grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 6))

        io_fields = [
            ("Gate Threshold (dB):", self.gate_thresh_var),
            ("Gate Decay:", self.gate_decay_var),
            ("Output Gain (dB):", self.out_gain_var),
            ("Output Pan (0–1):", self.out_pan_var),
        ]
        for idx, (label, var) in enumerate(io_fields, start=1):
            ttk.Label(self.io_frame, text=label, style="Surface.TLabel").grid(row=idx, column=0, sticky="w", pady=3)
            ent = ttk.Entry(self.io_frame, textvariable=var, width=12)
            ent.grid(row=idx, column=1, sticky="e", pady=3, padx=(8, 0))
            ent.bind("<FocusOut>", lambda _e: self._apply_io_controls())
            ent.bind("<Return>", lambda _e: self._apply_io_controls())

    def _build_block_inspector_tab(self) -> None:
        self.tab_block.columnconfigure(0, weight=3)
        self.tab_block.columnconfigure(1, weight=2)
        self.tab_block.rowconfigure(1, weight=1)

        header = ttk.Frame(self.tab_block, style="Surface.TFrame")
        header.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 8))

        self.insp_title_var = tk.StringVar(value="Pilih blok di Signal Chain")
        ttk.Label(header, textvariable=self.insp_title_var, style="Heading.TLabel").pack(side="left")

        self.insp_enabled_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(
            header,
            text="Block Enabled (Base)",
            variable=self.insp_enabled_var,
            command=self._on_inspector_enabled_toggle,
        ).pack(side="right")

        # Scrollable parameters area
        param_box = ttk.LabelFrame(self.tab_block, text=" PARAMETERS ", padding=8)
        param_box.grid(row=1, column=0, sticky="nsew", padx=(0, 10))

        self.param_canvas = tk.Canvas(param_box, bg=PALETTE["surface"], highlightthickness=0)
        param_scroll = ttk.Scrollbar(param_box, orient="vertical", command=self.param_canvas.yview)
        self.param_canvas.configure(yscrollcommand=param_scroll.set)

        self.param_inner = ttk.Frame(self.param_canvas, style="Surface.TFrame")
        self.param_window = self.param_canvas.create_window((0, 0), window=self.param_inner, anchor="nw")
        self.param_inner.bind(
            "<Configure>",
            lambda _e: self.param_canvas.configure(scrollregion=self.param_canvas.bbox("all")),
        )
        self.param_canvas.bind(
            "<Configure>",
            lambda e: self.param_canvas.itemconfigure(self.param_window, width=e.width),
        )

        self.param_canvas.pack(side="left", fill="both", expand=True)
        param_scroll.pack(side="right", fill="y")

        # Footswitch assignment panel
        fs_box = ttk.LabelFrame(self.tab_block, text=" FOOTSWITCH ASSIGNMENT ", padding=12)
        fs_box.grid(row=1, column=1, sticky="nsew")

        self.fs_index_var = tk.StringVar(value="0")
        self.fs_label_var = tk.StringVar(value="")
        self.fs_momentary_var = tk.BooleanVar(value=False)

        ttk.Label(fs_box, text="Footswitch Index (1–9):", style="Surface.TLabel").pack(anchor="w")
        ttk.Entry(fs_box, textvariable=self.fs_index_var, width=16).pack(anchor="w", pady=(2, 8))

        ttk.Label(fs_box, text="Custom Label:", style="Surface.TLabel").pack(anchor="w")
        ttk.Entry(fs_box, textvariable=self.fs_label_var, width=22).pack(anchor="w", pady=(2, 8))

        ttk.Checkbutton(fs_box, text="Momentary Switch", variable=self.fs_momentary_var).pack(anchor="w", pady=(0, 10))
        ttk.Button(fs_box, text="Apply Footswitch", style="Accent.TButton", command=self._apply_footswitch).pack(anchor="w")

    def _build_snapshots_tab(self) -> None:
        top = ttk.Frame(self.tab_snapshots, style="Surface.TFrame")
        top.pack(fill="x", pady=(0, 10))

        self.snap_buttons: list[ttk.Button] = []
        for idx in range(4):
            btn = ttk.Button(top, text=f"Snapshot {idx + 1}", command=lambda i=idx: self._select_snapshot(i))
            btn.pack(side="left", padx=(0, 6))
            self.snap_buttons.append(btn)

        ttk.Label(top, text="Copy from:", style="Muted.TLabel").pack(side="left", padx=(16, 4))
        self.copy_from_var = tk.StringVar(value="Snapshot 1")
        copy_combo = ttk.Combobox(
            top,
            textvariable=self.copy_from_var,
            values=["Snapshot 1", "Snapshot 2", "Snapshot 3", "Snapshot 4"],
            state="readonly",
            width=12,
        )
        copy_combo.pack(side="left", padx=(0, 6))
        ttk.Button(top, text="Copy", command=self._copy_snapshot_from).pack(side="left")

        meta_bar = ttk.Frame(self.tab_snapshots, style="Surface.TFrame")
        meta_bar.pack(fill="x", pady=(0, 10))

        ttk.Label(meta_bar, text="Snapshot Name:", style="Surface.TLabel").pack(side="left", padx=(0, 6))
        self.snap_name_var = tk.StringVar()
        snap_name_entry = ttk.Entry(meta_bar, textvariable=self.snap_name_var, width=24)
        snap_name_entry.pack(side="left", padx=(0, 14))
        snap_name_entry.bind("<FocusOut>", lambda _e: self._apply_snapshot_meta())
        snap_name_entry.bind("<Return>", lambda _e: self._apply_snapshot_meta())

        ttk.Label(meta_bar, text="Tempo BPM:", style="Surface.TLabel").pack(side="left", padx=(0, 6))
        self.snap_tempo_var = tk.StringVar(value="120.0")
        snap_tempo_entry = ttk.Entry(meta_bar, textvariable=self.snap_tempo_var, width=8)
        snap_tempo_entry.pack(side="left", padx=(0, 14))
        snap_tempo_entry.bind("<FocusOut>", lambda _e: self._apply_snapshot_meta())
        snap_tempo_entry.bind("<Return>", lambda _e: self._apply_snapshot_meta())

        self.snap_valid_var = tk.StringVar(value="Status: —")
        ttk.Label(meta_bar, textvariable=self.snap_valid_var, style="Muted.TLabel").pack(side="left")

        body = ttk.Frame(self.tab_snapshots, style="Surface.TFrame")
        body.pack(fill="both", expand=True)
        body.columnconfigure(0, weight=1)
        body.columnconfigure(1, weight=1)
        body.rowconfigure(0, weight=1)

        self.snap_blocks_frame = ttk.LabelFrame(body, text=" PER-SNAPSHOT BLOCK BYPASS ", padding=10)
        self.snap_blocks_frame.grid(row=0, column=0, sticky="nsew", padx=(0, 10))

        self.snap_amp_frame = ttk.LabelFrame(body, text=" PER-SNAPSHOT AMP OVERRIDES ", padding=10)
        self.snap_amp_frame.grid(row=0, column=1, sticky="nsew")

    def _build_matcher_tab(self) -> None:
        header = ttk.Frame(self.tab_matcher, style="Surface.TFrame")
        header.pack(fill="x", pady=(0, 12))

        self.wav_path_var = tk.StringVar(value="Belum ada file .wav dipilih")
        self.match_name_var = tk.StringVar(value="Matched Tone")

        ttk.Button(header, text="Browse WAV (16-bit PCM)...", command=self._browse_wav).pack(side="left", padx=(0, 8))
        ttk.Label(header, textvariable=self.wav_path_var, style="Muted.TLabel").pack(side="left", fill="x", expand=True)

        controls = ttk.Frame(self.tab_matcher, style="Surface.TFrame")
        controls.pack(fill="x", pady=(0, 12))
        ttk.Label(controls, text="Nama Preset Hasil:", style="Surface.TLabel").pack(side="left", padx=(0, 6))
        ttk.Entry(controls, textvariable=self.match_name_var, width=26).pack(side="left", padx=(0, 10))
        ttk.Button(controls, text="Analyze & Load Preset", style="Accent.TButton", command=self._run_tone_match).pack(side="left", padx=(0, 6))
        ttk.Button(controls, text="Save Matched .pgp...", command=self._save_tone_match).pack(side="left")

        meters = ttk.LabelFrame(self.tab_matcher, text=" EXTRACTED AUDIO FEATURES ", padding=14)
        meters.pack(fill="x")

        self.feature_bars: dict[str, tuple[ttk.Progressbar, ttk.Label]] = {}
        for key, label in [
            ("bass_energy", "Bass (80–300 Hz)"),
            ("mid_energy", "Mid (300–2500 Hz)"),
            ("treble_energy", "Treble (2.5–6 kHz)"),
            ("presence_energy", "Presence (6–12 kHz)"),
            ("drive_estimate", "Drive Estimate (Crest)"),
        ]:
            row = ttk.Frame(meters, style="Surface.TFrame")
            row.pack(fill="x", pady=5)
            ttk.Label(row, text=label, style="Surface.TLabel", width=24).pack(side="left")
            bar = ttk.Progressbar(row, maximum=100.0, value=0.0, mode="determinate")
            bar.pack(side="left", fill="x", expand=True, padx=10)
            lbl = ttk.Label(row, text="0.000", style="Muted.TLabel", width=7, anchor="e")
            lbl.pack(side="right")
            self.feature_bars[key] = (bar, lbl)

    def _build_live_tab(self) -> None:
        self.tab_live.columnconfigure(0, weight=1)
        self.tab_live.columnconfigure(1, weight=1)
        self.tab_live.rowconfigure(0, weight=1)

        # Left panel: Local Audio Preview Simulator
        prev_box = ttk.LabelFrame(
            self.tab_live,
            text=" AUDIO PREVIEW SIMULATOR (DRIVE · EQ · CAB/IR) ",
            padding=12,
        )
        prev_box.grid(row=0, column=0, sticky="nsew", padx=(0, 10))

        self.preview_source_var = tk.StringVar(value="Sumber: Built-in Guitar Riff (Karplus-Strong)")
        ttk.Label(prev_box, textvariable=self.preview_source_var, style="Surface.TLabel").pack(anchor="w", pady=(0, 8))

        src_row = ttk.Frame(prev_box, style="Surface.TFrame")
        src_row.pack(fill="x", pady=(0, 10))
        ttk.Button(src_row, text="Load Custom WAV...", command=self._browse_preview_wav).pack(side="left", padx=(0, 6))
        ttk.Button(src_row, text="Use Built-in Riff", command=self._use_builtin_riff).pack(side="left")

        mode_row = ttk.Frame(prev_box, style="Surface.TFrame")
        mode_row.pack(fill="x", pady=(0, 12))
        ttk.Label(mode_row, text="Audition Target:", style="Surface.TLabel").pack(side="left", padx=(0, 8))
        self.preview_target_var = tk.StringVar(value="Base Preset")
        ttk.Combobox(
            mode_row,
            textvariable=self.preview_target_var,
            values=["Base Preset", "Snapshot 1", "Snapshot 2", "Snapshot 3", "Snapshot 4"],
            state="readonly",
            width=16,
        ).pack(side="left")

        play_row = ttk.Frame(prev_box, style="Surface.TFrame")
        play_row.pack(fill="x", pady=(0, 12))
        ttk.Button(
            play_row,
            text="▶ Play Preview (F5)",
            style="Accent.TButton",
            command=self.play_audio_preview,
        ).pack(side="left", padx=(0, 6))
        ttk.Button(play_row, text="■ Stop", command=self.stop_audio_preview).pack(side="left", padx=(0, 6))
        ttk.Button(play_row, text="Export Preview .wav...", command=self._export_preview_wav).pack(side="left")

        ttk.Label(
            prev_box,
            text=(
                "Catatan: Audio Preview adalah simulasi cepat lokal (Drive, 4-band EQ, "
                "dan Cab/IR LowCut–HighCut) untuk mendengar arah karakter tone saat menggeser "
                "slider. Modeling HX asli diproses langsung di hardware Line 6 POD Go."
            ),
            style="Muted.TLabel",
            wraplength=420,
            justify="left",
        ).pack(anchor="w", pady=(8, 0))

        # Right panel: Live USB MIDI Controller for Line 6 POD Go
        midi_box = ttk.LabelFrame(
            self.tab_live,
            text=" LIVE USB MIDI CONTROLLER (LINE 6 POD GO) ",
            padding=12,
        )
        midi_box.grid(row=0, column=1, sticky="nsew")

        dev_row = ttk.Frame(midi_box, style="Surface.TFrame")
        dev_row.pack(fill="x", pady=(0, 8))
        ttk.Label(dev_row, text="MIDI Port:", style="Surface.TLabel").pack(side="left", padx=(0, 6))
        self.midi_device_var = tk.StringVar(value="")
        self.midi_device_combo = ttk.Combobox(dev_row, textvariable=self.midi_device_var, state="readonly", width=26)
        self.midi_device_combo.pack(side="left", fill="x", expand=True, padx=(0, 6))
        ttk.Button(dev_row, text="Refresh", command=self.refresh_midi_devices).pack(side="left")

        conn_row = ttk.Frame(midi_box, style="Surface.TFrame")
        conn_row.pack(fill="x", pady=(0, 10))
        ttk.Label(conn_row, text="Ch:", style="Surface.TLabel").pack(side="left", padx=(0, 4))
        self.midi_channel_var = tk.StringVar(value="1")
        ch_spin = ttk.Spinbox(
            conn_row,
            from_=1,
            to=16,
            textvariable=self.midi_channel_var,
            width=4,
            command=self._apply_midi_channel,
        )
        ch_spin.pack(side="left", padx=(0, 8))
        ch_spin.bind("<FocusOut>", lambda _e: self._apply_midi_channel())
        ch_spin.bind("<Return>", lambda _e: self._apply_midi_channel())

        self.midi_connect_btn = ttk.Button(
            conn_row,
            text="Connect USB MIDI",
            style="Accent.TButton",
            command=self.toggle_midi_connection,
        )
        self.midi_connect_btn.pack(side="left", padx=(0, 8))

        self.midi_status_var = tk.StringVar(value="Disconnected")
        self.midi_status_lbl = tk.Label(
            conn_row,
            textvariable=self.midi_status_var,
            bg=PALETTE["surface"],
            fg=PALETTE["text_muted"],
            font=("Segoe UI Semibold", 9),
        )
        self.midi_status_lbl.pack(side="left")

        # Live Snapshots (CC 69)
        ttk.Label(midi_box, text="Live Snapshots (CC 69):", style="Muted.TLabel").pack(anchor="w")
        snap_row = ttk.Frame(midi_box, style="Surface.TFrame")
        snap_row.pack(fill="x", pady=(2, 8))
        for idx in range(4):
            ttk.Button(
                snap_row,
                text=f"Snap {idx + 1}",
                command=lambda i=idx: self._midi_action(lambda: self.midi.select_snapshot(i), f"Live Snapshot {i + 1}"),
            ).pack(side="left", expand=True, fill="x", padx=2)

        # Live Footswitches (CC 49-54)
        ttk.Label(midi_box, text="Live Footswitches (CC 49–54):", style="Muted.TLabel").pack(anchor="w")
        fs_row = ttk.Frame(midi_box, style="Surface.TFrame")
        fs_row.pack(fill="x", pady=(2, 8))
        for fs_num in range(1, 7):
            ttk.Button(
                fs_row,
                text=f"FS{fs_num}",
                command=lambda n=fs_num: self._midi_action(lambda: self.midi.trigger_footswitch(n), f"Trigger FS{n}"),
            ).pack(side="left", expand=True, fill="x", padx=2)

        # Live Preset Program Change
        pc_row = ttk.Frame(midi_box, style="Surface.TFrame")
        pc_row.pack(fill="x", pady=(2, 8))
        ttk.Label(pc_row, text="Setlist:", style="Surface.TLabel").pack(side="left", padx=(0, 4))
        self.midi_setlist_var = tk.StringVar(value="User (1)")
        ttk.Combobox(
            pc_row,
            textvariable=self.midi_setlist_var,
            values=["Factory (0)", "User (1)"],
            state="readonly",
            width=11,
        ).pack(side="left", padx=(0, 8))
        ttk.Label(pc_row, text="Preset (0–127):", style="Surface.TLabel").pack(side="left", padx=(0, 4))
        self.midi_program_var = tk.StringVar(value="0")
        ttk.Spinbox(pc_row, from_=0, to=127, textvariable=self.midi_program_var, width=5).pack(side="left", padx=(0, 8))
        ttk.Button(pc_row, text="Send Preset", command=self._midi_send_preset).pack(side="left")

        # Expression Pedals (CC 1 & CC 2)
        self.exp1_var = tk.DoubleVar(value=1.0)
        self.exp2_var = tk.DoubleVar(value=1.0)
        for pedal_num, var in [(1, self.exp1_var), (2, self.exp2_var)]:
            erow = ttk.Frame(midi_box, style="Surface.TFrame")
            erow.pack(fill="x", pady=2)
            ttk.Label(erow, text=f"EXP {pedal_num}:", style="Surface.TLabel", width=7).pack(side="left")
            ttk.Scale(
                erow,
                from_=0.0,
                to=1.0,
                variable=var,
                command=lambda v, p=pedal_num: self._midi_exp_changed(p, float(v)),
            ).pack(side="left", fill="x", expand=True, padx=6)

        # Utility buttons (Tap, Tuner, Toe Switch, Bypass)
        util_row = ttk.Frame(midi_box, style="Surface.TFrame")
        util_row.pack(fill="x", pady=(8, 0))
        ttk.Button(
            util_row,
            text="Tap Tempo",
            command=lambda: self._midi_action(self.midi.tap_tempo, "Tap Tempo"),
        ).pack(side="left", padx=2)
        ttk.Button(
            util_row,
            text="Tuner ON",
            command=lambda: self._midi_action(lambda: self.midi.set_tuner(True), "Tuner ON"),
        ).pack(side="left", padx=2)
        ttk.Button(
            util_row,
            text="Tuner OFF",
            command=lambda: self._midi_action(lambda: self.midi.set_tuner(False), "Tuner OFF"),
        ).pack(side="left", padx=2)
        ttk.Button(
            util_row,
            text="Toe Switch",
            command=lambda: self._midi_action(self.midi.toggle_exp_toe_switch, "EXP Toe Switch"),
        ).pack(side="left", padx=2)
        ttk.Button(
            util_row,
            text="All Bypass",
            command=lambda: self._midi_action(lambda: self.midi.set_all_bypass(True), "All Bypass"),
        ).pack(side="left", padx=2)
        ttk.Button(
            util_row,
            text="Active",
            command=lambda: self._midi_action(lambda: self.midi.set_all_bypass(False), "All Active"),
        ).pack(side="left", padx=2)

        self.refresh_midi_devices()

    def _build_info_tab(self) -> None:
        self.tab_info.columnconfigure(0, weight=1)
        self.tab_info.columnconfigure(1, weight=2)
        self.tab_info.rowconfigure(0, weight=1)

        left = ttk.LabelFrame(self.tab_info, text=" METADATA & DSP BUDGET ", padding=10)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 10))

        self.info_text = tk.Text(
            left,
            bg=PALETTE["bg"],
            fg=PALETTE["text"],
            insertbackground=PALETTE["text"],
            relief="flat",
            font=("Consolas", 10),
            wrap="word",
            state="disabled",
            width=34,
        )
        self.info_text.pack(fill="both", expand=True)

        right = ttk.LabelFrame(self.tab_info, text=" PRESET JSON PREVIEW ", padding=10)
        right.grid(row=0, column=1, sticky="nsew")

        btn_row = ttk.Frame(right, style="Surface.TFrame")
        btn_row.pack(fill="x", pady=(0, 6))
        ttk.Button(btn_row, text="Refresh JSON", command=self._refresh_info_tab).pack(side="left", padx=(0, 6))
        ttk.Button(btn_row, text="Copy JSON", command=self._copy_json).pack(side="left")

        json_container = ttk.Frame(right, style="Surface.TFrame")
        json_container.pack(fill="both", expand=True)
        self.json_text = tk.Text(
            json_container,
            bg=PALETTE["bg"],
            fg="#b9e3c6",
            relief="flat",
            font=("Consolas", 9),
            wrap="none",
            state="disabled",
        )
        y_scroll = ttk.Scrollbar(json_container, orient="vertical", command=self.json_text.yview)
        x_scroll = ttk.Scrollbar(right, orient="horizontal", command=self.json_text.xview)
        self.json_text.configure(yscrollcommand=y_scroll.set, xscrollcommand=x_scroll.set)
        self.json_text.pack(side="left", fill="both", expand=True)
        y_scroll.pack(side="right", fill="y")
        x_scroll.pack(fill="x")

    def _build_statusbar(self) -> None:
        bar = tk.Frame(self, bg=PALETTE["surface"], height=26)
        bar.pack(fill="x", side="bottom")
        tk.Label(
            bar,
            textvariable=self.status_var,
            bg=PALETTE["surface"],
            fg=PALETTE["text_muted"],
            font=("Segoe UI", 9),
            anchor="w",
            padx=12,
            pady=4,
        ).pack(fill="x")

    def _bind_shortcuts(self) -> None:
        self.bind("<Control-o>", lambda _e: self.open_file_dialog())
        self.bind("<Control-O>", lambda _e: self.open_file_dialog())
        self.bind("<Control-n>", lambda _e: self.new_from_modern_rock())
        self.bind("<Control-N>", lambda _e: self.new_from_modern_rock())
        self.bind("<Control-s>", lambda _e: self.save_preset())
        self.bind("<Control-S>", lambda _e: self.save_preset_as())
        self.bind("<F5>", lambda _e: self.play_audio_preview())
        self.bind("<Escape>", lambda _e: self.stop_audio_preview())

    # ------------------------------------------------------------------
    # State & file operations
    # ------------------------------------------------------------------

    def _mark_dirty(self, dirty: bool = True) -> None:
        self._dirty = dirty
        self._update_window_title()

    def _update_window_title(self) -> None:
        if self.preset is None:
            self.title(f"OpenPod Desktop v{__version__}")
            return
        file_label = self.preset.filename.name if self.preset.filename else "Unsaved Preset"
        star = " *" if self._dirty else ""
        self.title(f"OpenPod Desktop — {self.preset.name} ({file_label}){star}")

    def _confirm_discard_changes(self) -> bool:
        if not self._dirty:
            return True
        return messagebox.askyesno(
            "Perubahan Belum Disimpan",
            "Ada perubahan preset yang belum disimpan. Lanjutkan tanpa menyimpan?",
        )

    def load_file(self, path: str | Path) -> bool:
        try:
            preset = PresetEditor(path)
            preset.validate()
        except Exception as error:
            messagebox.showerror("Gagal Membuka Preset", f"Tidak bisa membuka file:\n{path}\n\n{error}")
            return False

        self.preset = preset
        self._selected_block_index = 0
        self._selected_snapshot_index = 0
        self._mark_dirty(False)
        self.refresh_all()
        self.status_var.set(f"Preset dimuat: {Path(path)}")
        return True

    def open_file_dialog(self) -> None:
        if not self._confirm_discard_changes():
            return
        path = filedialog.askopenfilename(
            title="Buka Preset Line 6 POD Go",
            filetypes=[("POD Go Presets", "*.pgp"), ("JSON Files", "*.json"), ("All Files", "*.*")],
        )
        if path:
            self.load_file(path)

    def new_from_modern_rock(self, confirm: bool = True) -> None:
        if confirm and not self._confirm_discard_changes():
            return
        self.preset = ModernRock()
        self._selected_block_index = 0
        self._selected_snapshot_index = 0
        self._mark_dirty(False)
        self.refresh_all()
        self.status_var.set("Template 'Modern Rock' dimuat — klik Save untuk menyimpan ke file .pgp baru.")

    def save_preset(self) -> bool:
        if self.preset is None:
            return False
        if self.preset.filename is None:
            return self.save_preset_as()
        try:
            self.preset.save()
        except Exception as error:
            messagebox.showerror("Gagal Menyimpan", str(error))
            return False
        self._mark_dirty(False)
        self.status_var.set(f"Tersimpan ke {self.preset.filename}")
        return True

    def save_preset_as(self) -> bool:
        if self.preset is None:
            return False
        initial_name = f"{self.preset.name}.pgp".replace("/", "_").replace("\\", "_")
        path = filedialog.asksaveasfilename(
            title="Simpan Preset Sebagai",
            defaultextension=".pgp",
            initialfile=initial_name,
            filetypes=[("POD Go Presets", "*.pgp"), ("All Files", "*.*")],
        )
        if not path:
            return False
        try:
            self.preset.save(path)
            self.preset.filename = Path(path)
        except Exception as error:
            messagebox.showerror("Gagal Menyimpan", str(error))
            return False
        self._mark_dirty(False)
        self.status_var.set(f"Preset disimpan ke {path}")
        return True

    def export_json_dialog(self) -> None:
        if self.preset is None:
            return
        path = filedialog.asksaveasfilename(
            title="Export Preset ke JSON",
            defaultextension=".json",
            initialfile=f"{self.preset.name}.json",
            filetypes=[("JSON Files", "*.json"), ("All Files", "*.*")],
        )
        if not path:
            return
        try:
            self.preset.save(path)
            self.status_var.set(f"JSON diekspor ke {path}")
        except Exception as error:
            messagebox.showerror("Gagal Export JSON", str(error))

    def tone_match_dialog(self) -> None:
        self.notebook.select(self.tab_matcher)
        self._browse_wav()

    def _on_close(self) -> None:
        if self._confirm_discard_changes():
            self.stop_audio_preview()
            self.midi.disconnect()
            self.destroy()

    def _show_about(self) -> None:
        messagebox.showinfo(
            "About OpenPod Desktop",
            f"OpenPod Desktop v{__version__}\n\n"
            "Open source SDK & Desktop Editor untuk preset Line 6 POD Go (.pgp).\n"
            "Mendukung editing Amp/Cab/IR, blok efek, 4 Snapshot, Footswitch, DSP Guard, dan Audio Tone Matching.",
        )

    # ------------------------------------------------------------------
    # UI refresh methods
    # ------------------------------------------------------------------

    def refresh_all(self) -> None:
        if self.preset is None:
            return
        self._syncing_ui = True
        try:
            self.name_var.set(self.preset.name)
            self.tempo_var.set(f"{self.preset.tempo:.1f}")
            self._refresh_dsp_badge()
            self._refresh_signal_chain()
            self._refresh_amp_cab_tab()
            self._refresh_block_inspector()
            self._refresh_snapshots_tab()
            self._refresh_info_tab()
            self._update_window_title()
        finally:
            self._syncing_ui = False

    def _refresh_dsp_badge(self) -> None:
        assert self.preset is not None
        alloc = self.preset.check_dsp_allocation()
        if alloc["valid"]:
            self.dsp_badge_var.set(f"DSP OK · FX {alloc['user_fx_count']}/4")
            self.dsp_badge.configure(fg=PALETTE["ok"])
        else:
            self.dsp_badge_var.set(f"DSP LIMIT! ({len(alloc['errors'])})")
            self.dsp_badge.configure(fg=PALETTE["error"])

    def _refresh_signal_chain(self) -> None:
        for child in self.chain_inner.winfo_children():
            child.destroy()

        assert self.preset is not None
        blocks = self.preset.blocks
        if not blocks:
            ttk.Label(self.chain_inner, text="Tidak ada blok DSP.", style="Muted.TLabel").pack(padx=12, pady=24)
            return

        if self._selected_block_index >= len(blocks):
            self._selected_block_index = 0

        for idx, block in enumerate(blocks):
            category, accent = classify_block(block)
            is_selected = idx == self._selected_block_index
            bg = PALETTE["card_selected"] if is_selected else PALETTE["card"]
            border_color = accent if is_selected else PALETTE["border"]

            card = tk.Frame(
                self.chain_inner,
                bg=bg,
                highlightbackground=border_color,
                highlightthickness=2 if is_selected else 1,
                width=116,
                height=68,
                cursor="hand2",
            )
            card.pack_propagate(False)
            card.pack(side="left", padx=4, pady=6)

            top_strip = tk.Frame(card, bg=accent if block.enabled else PALETTE["led_off"], height=5)
            top_strip.pack(fill="x")

            cat_row = tk.Frame(card, bg=bg)
            cat_row.pack(fill="x", padx=6, pady=(4, 0))
            tk.Label(
                cat_row,
                text=category,
                bg=bg,
                fg=accent if block.enabled else PALETTE["text_muted"],
                font=("Segoe UI Bold", 8),
            ).pack(side="left")

            state_text = "ON" if block.enabled else "OFF"
            state_color = PALETTE["ok"] if block.enabled else PALETTE["text_muted"]
            tk.Label(
                cat_row,
                text=state_text,
                bg=bg,
                fg=state_color,
                font=("Segoe UI Bold", 8),
            ).pack(side="right")

            name_lbl = tk.Label(
                card,
                text=short_model_name(block.model),
                bg=bg,
                fg=PALETTE["text"] if block.enabled else PALETTE["text_muted"],
                font=("Segoe UI", 9),
                anchor="w",
                padx=6,
            )
            name_lbl.pack(fill="x", pady=(4, 0))

            for widget in (card, top_strip, cat_row, name_lbl):
                widget.bind("<Button-1>", lambda _e, i=idx: self._select_block(i))
                widget.bind("<Double-Button-1>", lambda _e, i=idx: self._toggle_block_enabled(i))

    def _refresh_amp_cab_tab(self) -> None:
        assert self.preset is not None

        # Amp section
        try:
            amp = self.preset.amp
            self.amp_model_var.set(f"{amp.model or 'Amp'}")
            self.amp_enabled_var.set(amp.enabled)
            for _label, attr in AMP_CONTROLS:
                try:
                    val = float(getattr(amp, attr))
                except (KeyError, TypeError, ValueError):
                    val = 0.0
                self.amp_vars[attr].set(val)
                self.amp_value_labels[attr].configure(text=f"{val:.2f}")
                self.amp_scales[attr].configure(state="normal")
        except KeyError:
            self.amp_model_var.set("Tidak ada blok Amp di preset ini")
            for scale in self.amp_scales.values():
                scale.configure(state="disabled")

        # Cab / IR polymorphic section
        for child in self.cab_content.winfo_children():
            child.destroy()

        if self.preset.has_cab:
            cab = self.preset.cab
            self.cab_frame.configure(text=f" CABINET — {short_model_name(cab.model)} ")
            self._populate_numeric_fields(
                self.cab_content,
                cab,
                [
                    ("Low Cut (Hz):", "low_cut"),
                    ("High Cut (Hz):", "high_cut"),
                    ("Distance:", "distance"),
                    ("Level (dB):", "level"),
                ],
            )
        elif self.preset.has_ir:
            ir = self.preset.ir
            self.cab_frame.configure(text=f" IMPULSE RESPONSE — {short_model_name(ir.model)} ")
            self._populate_numeric_fields(
                self.cab_content,
                ir,
                [
                    ("IR Slot Index:", "index"),
                    ("Low Cut (Hz):", "low_cut"),
                    ("High Cut (Hz):", "high_cut"),
                    ("Mix (0–1):", "mix"),
                    ("Level (dB):", "level"),
                ],
                int_attrs={"index"},
            )
        else:
            self.cab_frame.configure(text=" CABINET / IR ")
            ttk.Label(self.cab_content, text="Preset tidak memiliki blok Cab maupun IR.", style="Muted.TLabel").pack(anchor="w")

        # Input / Output section
        try:
            inp = self.preset.input
            self.gate_enabled_var.set(inp.noise_gate)
            self.gate_thresh_var.set(str(inp.threshold if inp.threshold is not None else -48.0))
            self.gate_decay_var.set(str(inp.decay if inp.decay is not None else 0.5))
        except KeyError:
            pass

        try:
            out = self.preset.output
            self.out_gain_var.set(f"{float(out.gain):.2f}" if out.gain is not None else "0.0")
            self.out_pan_var.set(f"{float(out.pan):.2f}" if out.pan is not None else "0.5")
        except KeyError:
            pass

    def _populate_numeric_fields(
        self,
        parent: ttk.Frame,
        target,
        fields: list[tuple[str, str]],
        int_attrs: set[str] | None = None,
    ) -> None:
        int_attrs = int_attrs or set()
        for row_idx, (label, attr) in enumerate(fields):
            ttk.Label(parent, text=label, style="Surface.TLabel").grid(row=row_idx, column=0, sticky="w", pady=3)
            try:
                current = getattr(target, attr)
            except KeyError:
                current = 0
            var = tk.StringVar(value=str(current))
            entry = ttk.Entry(parent, textvariable=var, width=14)
            entry.grid(row=row_idx, column=1, sticky="e", pady=3, padx=(8, 0))

            def _commit(_e=None, obj=target, a=attr, v=var, is_int=(attr in int_attrs)):
                if self._syncing_ui:
                    return
                try:
                    parsed = int(v.get()) if is_int else float(v.get())
                    setattr(obj, a, parsed)
                    self._mark_dirty(True)
                    self.status_var.set(f"{a} diperbarui ke {parsed}")
                except ValueError as err:
                    self.status_var.set(f"Nilai {a} tidak valid: {err}")

            entry.bind("<FocusOut>", _commit)
            entry.bind("<Return>", _commit)

    def _refresh_block_inspector(self) -> None:
        for child in self.param_inner.winfo_children():
            child.destroy()

        assert self.preset is not None
        blocks = self.preset.blocks
        if not blocks or self._selected_block_index >= len(blocks):
            self.insp_title_var.set("Tidak ada blok terpilih")
            return

        block = blocks[self._selected_block_index]
        category, _ = classify_block(block)
        self.insp_title_var.set(f"[{category}] {block.model or 'Unknown Model'}")
        self.insp_enabled_var.set(block.enabled)

        # Read-only footswitch preview (does not mutate preset JSON)
        try:
            fs = self.preset.footswitch(block)
            self.fs_index_var.set(str(fs.index))
            self.fs_label_var.set(fs.label)
            self.fs_momentary_var.set(fs.momentary)
        except ValueError:
            self.fs_index_var.set("0")
            self.fs_label_var.set("")
            self.fs_momentary_var.set(False)

        params = block.parameters
        if not params:
            ttk.Label(self.param_inner, text="Blok ini tidak memiliki parameter.", style="Muted.TLabel").pack(anchor="w", padx=6, pady=6)
            return

        for param_name in params:
            val = block.get(param_name)
            row = ttk.Frame(self.param_inner, style="Surface.TFrame")
            row.pack(fill="x", pady=4, padx=4)
            ttk.Label(row, text=param_name, style="Surface.TLabel", width=18).pack(side="left")

            if isinstance(val, bool):
                bvar = tk.BooleanVar(value=val)

                def _on_bool(p=param_name, bv=bvar, blk=block):
                    if self._syncing_ui:
                        return
                    blk.set(p, bv.get())
                    self._mark_dirty(True)
                    self.status_var.set(f"{blk.model}.{p} = {bv.get()}")

                ttk.Checkbutton(row, variable=bvar, command=_on_bool).pack(side="left")
            elif isinstance(val, (int, float)):
                svar = tk.StringVar(value=f"{val:.4g}" if isinstance(val, float) else str(val))
                is_normalized = isinstance(block, Amp) and param_name in Amp.NORMALIZED_PARAMETERS

                if is_normalized:
                    dvar = tk.DoubleVar(value=float(val))
                    val_lbl = ttk.Label(row, text=f"{float(val):.2f}", style="Muted.TLabel", width=6, anchor="e")

                    def _on_norm(v_str, p=param_name, lbl=val_lbl, blk=block):
                        if self._syncing_ui:
                            return
                        v = round(float(v_str), 3)
                        try:
                            blk.set(p, v)
                            lbl.configure(text=f"{v:.2f}")
                            self._mark_dirty(True)
                        except ValueError as err:
                            self.status_var.set(str(err))

                    ttk.Scale(row, from_=0.0, to=1.0, variable=dvar, command=_on_norm).pack(
                        side="left", fill="x", expand=True, padx=6
                    )
                    val_lbl.pack(side="right")
                else:
                    entry = ttk.Entry(row, textvariable=svar, width=14)
                    entry.pack(side="left", padx=6)
                    orig_is_int = isinstance(val, int)

                    def _on_num(_e=None, p=param_name, sv=svar, blk=block, as_int=orig_is_int):
                        if self._syncing_ui:
                            return
                        try:
                            parsed = int(sv.get()) if as_int else float(sv.get())
                            blk.set(p, parsed)
                            self._mark_dirty(True)
                            self.status_var.set(f"{blk.model}.{p} = {parsed}")
                        except ValueError as err:
                            self.status_var.set(f"Nilai {p} tidak valid: {err}")

                    entry.bind("<FocusOut>", _on_num)
                    entry.bind("<Return>", _on_num)
            else:
                ttk.Label(row, text=str(val), style="Muted.TLabel").pack(side="left")

    def _refresh_snapshots_tab(self) -> None:
        assert self.preset is not None
        snapshots = self.preset.snapshots

        for idx, btn in enumerate(self.snap_buttons):
            if idx < len(snapshots):
                snap = snapshots[idx]
                prefix = "● " if idx == self._selected_snapshot_index else ""
                btn.configure(text=f"{prefix}{idx + 1}: {snap.name}", state="normal")
            else:
                btn.configure(text=f"{idx + 1}: (N/A)", state="disabled")

        for child in self.snap_blocks_frame.winfo_children():
            child.destroy()
        for child in self.snap_amp_frame.winfo_children():
            child.destroy()

        if not snapshots:
            self.snap_name_var.set("")
            self.snap_valid_var.set("Status: Tidak ada snapshot")
            return

        if self._selected_snapshot_index >= len(snapshots):
            self._selected_snapshot_index = 0

        snap = snapshots[self._selected_snapshot_index]
        self.snap_name_var.set(snap.name)
        self.snap_tempo_var.set(f"{snap.tempo:.1f}")
        self.snap_valid_var.set("Status: Active (@valid=True)" if snap.valid else "Status: Unused (@valid=False)")

        # Per-snapshot block bypass toggles
        for block in self.preset.blocks:
            enabled = snap.get_block_enabled(block)
            var = tk.BooleanVar(value=enabled)

            def _toggle_snap_block(v=var, blk=block, s=snap):
                if self._syncing_ui:
                    return
                s.set_block_enabled(blk, v.get())
                self._mark_dirty(True)
                self._refresh_snapshots_tab()
                self.status_var.set(f"{s.name}: {short_model_name(blk.model)} -> {'ON' if v.get() else 'BYPASS'}")

            cat, _ = classify_block(block)
            ttk.Checkbutton(
                self.snap_blocks_frame,
                text=f"[{cat}] {short_model_name(block.model)}",
                variable=var,
                command=_toggle_snap_block,
            ).pack(anchor="w", pady=2)

        # Per-snapshot Amp parameter overrides
        try:
            amp = self.preset.amp
            for param_name, _attr in AMP_CONTROLS:
                if param_name not in amp.parameters:
                    continue
                row = ttk.Frame(self.snap_amp_frame, style="Surface.TFrame")
                row.pack(fill="x", pady=4)
                has_ovr = snap.has_parameter(amp, param_name)
                cur_val = float(snap.get_parameter(amp, param_name))

                tag = f"{param_name} *" if has_ovr else param_name
                ttk.Label(row, text=tag, style="Surface.TLabel", width=11).pack(side="left")

                svar = tk.StringVar(value=f"{cur_val:.2f}")
                ent = ttk.Entry(row, textvariable=svar, width=8)
                ent.pack(side="left", padx=4)

                def _apply_override(_e=None, p=param_name, sv=svar, s=snap, a=amp):
                    if self._syncing_ui:
                        return
                    try:
                        val = float(sv.get())
                        s.set_parameter(a, p, val)
                        self._mark_dirty(True)
                        self._refresh_snapshots_tab()
                        self.status_var.set(f"{s.name}: Amp.{p} override = {val:.2f}")
                    except ValueError as err:
                        self.status_var.set(f"Override {p} ditolak: {err}")

                ent.bind("<Return>", _apply_override)
                ttk.Button(row, text="Set", width=5, command=_apply_override).pack(side="left", padx=2)

                if has_ovr:
                    def _revert(p=param_name, s=snap, a=amp):
                        s.revert_parameter(a, p)
                        self._mark_dirty(True)
                        self._refresh_snapshots_tab()
                        self.status_var.set(f"{s.name}: Amp.{p} dikembalikan ke base")

                    ttk.Button(row, text="Revert", width=7, command=_revert).pack(side="left", padx=2)
        except KeyError:
            ttk.Label(self.snap_amp_frame, text="Preset tidak memiliki blok Amp.", style="Muted.TLabel").pack(anchor="w")

    def _refresh_info_tab(self) -> None:
        if self.preset is None:
            return
        alloc = self.preset.check_dsp_allocation()
        lines = [f"Preset Name : {self.preset.name}"]
        try:
            meta = self.preset.metadata
            lines.extend(
                [
                    f"Application : {meta.application}",
                    f"App Version : {meta.app_version}",
                    f"Build SHA   : {meta.build_sha}",
                    f"Modified    : {meta.modified_date}",
                ]
            )
        except KeyError:
            lines.append("Metadata    : (partial)")

        lines.extend(
            [
                "",
                "--- DSP Allocation ---",
                f"Status      : {'VALID' if alloc['valid'] else 'OVER LIMIT'}",
                f"Amp         : {alloc['amp_count']}/1",
                f"Cab / IR    : {alloc['cab_ir_count']}/1",
                f"Wah         : {alloc['wah_count']}/1",
                f"Volume      : {alloc['vol_count']}/1",
                f"FX Loop     : {alloc['fx_loop_count']}/1",
                f"EQ          : {alloc['eq_count']}/1",
                f"User FX     : {alloc['user_fx_count']}/4",
            ]
        )
        if alloc["errors"]:
            lines.append("")
            lines.append("Errors:")
            for err in alloc["errors"]:
                lines.append(f"  - {err}")

        self.info_text.configure(state="normal")
        self.info_text.delete("1.0", "end")
        self.info_text.insert("1.0", "\n".join(lines))
        self.info_text.configure(state="disabled")

        formatted = json.dumps(self.preset.data, indent=2)
        self.json_text.configure(state="normal")
        self.json_text.delete("1.0", "end")
        self.json_text.insert("1.0", formatted)
        self.json_text.configure(state="disabled")

    # ------------------------------------------------------------------
    # Event handlers
    # ------------------------------------------------------------------

    def _apply_preset_name(self) -> None:
        if self._syncing_ui or self.preset is None:
            return
        new_name = self.name_var.get().strip()
        if new_name and new_name != self.preset.name:
            self.preset.name = new_name
            self._mark_dirty(True)
            self.status_var.set(f"Nama preset diubah menjadi '{new_name}'")

    def _apply_global_tempo(self) -> None:
        if self._syncing_ui or self.preset is None:
            return
        try:
            val = float(self.tempo_var.get())
            self.preset.tempo = val
            self._mark_dirty(True)
            self.status_var.set(f"Global tempo diatur ke {val:.1f} BPM")
        except ValueError as err:
            self.status_var.set(f"Tempo tidak valid: {err}")
            self.tempo_var.set(f"{self.preset.tempo:.1f}")

    def _select_block(self, index: int) -> None:
        self._selected_block_index = index
        self._syncing_ui = True
        try:
            self._refresh_signal_chain()
            self._refresh_block_inspector()
        finally:
            self._syncing_ui = False

    def _toggle_block_enabled(self, index: int) -> None:
        if self.preset is None:
            return
        blocks = self.preset.blocks
        if index < len(blocks):
            blocks[index].enabled = not blocks[index].enabled
            self._mark_dirty(True)
            self.refresh_all()
            state = "ON" if blocks[index].enabled else "BYPASS"
            self.status_var.set(f"{short_model_name(blocks[index].model)} -> {state}")

    def _on_amp_enabled_toggle(self) -> None:
        if self._syncing_ui or self.preset is None:
            return
        try:
            self.preset.amp.enabled = self.amp_enabled_var.get()
            self._mark_dirty(True)
            self._refresh_signal_chain()
        except KeyError:
            pass

    def _on_amp_slider(self, attr: str, value: float, label: ttk.Label) -> None:
        if self._syncing_ui or self.preset is None:
            return
        rounded = round(value, 3)
        try:
            setattr(self.preset.amp, attr, rounded)
            label.configure(text=f"{rounded:.2f}")
            self._mark_dirty(True)
        except (KeyError, ValueError) as err:
            self.status_var.set(str(err))

    def _apply_io_controls(self) -> None:
        if self._syncing_ui or self.preset is None:
            return
        try:
            inp = self.preset.input
            inp.noise_gate = self.gate_enabled_var.get()
            inp.threshold = float(self.gate_thresh_var.get())
            inp.decay = float(self.gate_decay_var.get())
        except (KeyError, ValueError) as err:
            self.status_var.set(f"Input gate tidak valid: {err}")
            return
        try:
            out = self.preset.output
            out.gain = float(self.out_gain_var.get())
            out.pan = float(self.out_pan_var.get())
        except (KeyError, ValueError) as err:
            self.status_var.set(f"Output tidak valid: {err}")
            return
        self._mark_dirty(True)
        self.status_var.set("Input gate & Output diperbarui.")

    def _on_inspector_enabled_toggle(self) -> None:
        if self._syncing_ui or self.preset is None:
            return
        blocks = self.preset.blocks
        if self._selected_block_index < len(blocks):
            blocks[self._selected_block_index].enabled = self.insp_enabled_var.get()
            self._mark_dirty(True)
            self.refresh_all()

    def _apply_footswitch(self) -> None:
        if self.preset is None:
            return
        blocks = self.preset.blocks
        if self._selected_block_index >= len(blocks):
            return
        try:
            idx = int(self.fs_index_var.get())
            label = self.fs_label_var.get().strip() or None
            self.preset.assign_footswitch(
                blocks[self._selected_block_index],
                index=idx,
                label=label,
                momentary=self.fs_momentary_var.get(),
            )
            self._mark_dirty(True)
            self.status_var.set(f"Footswitch FS{idx} berhasil di-assign.")
        except ValueError as err:
            messagebox.showerror("Footswitch Tidak Valid", str(err))

    def _select_snapshot(self, index: int) -> None:
        self._selected_snapshot_index = index
        self._syncing_ui = True
        try:
            self._refresh_snapshots_tab()
        finally:
            self._syncing_ui = False

    def _apply_snapshot_meta(self) -> None:
        if self._syncing_ui or self.preset is None:
            return
        snapshots = self.preset.snapshots
        if self._selected_snapshot_index >= len(snapshots):
            return
        snap = snapshots[self._selected_snapshot_index]
        snap.name = self.snap_name_var.get()
        try:
            snap.tempo = float(self.snap_tempo_var.get())
        except ValueError as err:
            self.status_var.set(f"Tempo snapshot tidak valid: {err}")
            self.snap_tempo_var.set(f"{snap.tempo:.1f}")
            return
        self._mark_dirty(True)
        self._refresh_snapshots_tab()
        self.status_var.set(f"Snapshot {self._selected_snapshot_index + 1} diperbarui.")

    def _copy_snapshot_from(self) -> None:
        if self.preset is None:
            return
        snapshots = self.preset.snapshots
        try:
            src_idx = int(self.copy_from_var.get().split()[-1]) - 1
        except (ValueError, IndexError):
            return
        if src_idx == self._selected_snapshot_index or src_idx >= len(snapshots):
            return
        snapshots[self._selected_snapshot_index].copy_from(snapshots[src_idx])
        self._mark_dirty(True)
        self._refresh_snapshots_tab()
        self.status_var.set(f"Snapshot {self._selected_snapshot_index + 1} disalin dari Snapshot {src_idx + 1}.")

    def _browse_wav(self) -> None:
        path = filedialog.askopenfilename(
            title="Pilih File Audio Referensi (.wav 16-bit PCM)",
            filetypes=[("WAV Audio", "*.wav"), ("All Files", "*.*")],
        )
        if path:
            self._last_matched_wav = Path(path)
            self.wav_path_var.set(str(self._last_matched_wav))

    def _run_tone_match(self) -> bool:
        if self._last_matched_wav is None:
            self._browse_wav()
            if self._last_matched_wav is None:
                return False
        try:
            features = AudioAnalyzer.analyze_wav(self._last_matched_wav)
            preset_name = self.match_name_var.get().strip() or "Matched Tone"
            matched = ToneMatcher.from_features(features, name=preset_name)
        except Exception as error:
            messagebox.showerror("Gagal Menganalisis Audio", str(error))
            return False

        self._last_matched_features = features
        for attr, (bar, lbl) in self.feature_bars.items():
            val = float(getattr(features, attr))
            bar.configure(value=val * 100.0)
            lbl.configure(text=f"{val:.3f}")

        self.preset = matched
        self._selected_block_index = 0
        self._selected_snapshot_index = 0
        self._mark_dirty(True)
        self.refresh_all()
        self.status_var.set(f"Tone matched dari '{self._last_matched_wav.name}' — siap diedit atau disimpan.")
        return True

    def _save_tone_match(self) -> None:
        if self._last_matched_features is None:
            if not self._run_tone_match():
                return
        self.save_preset_as()

    def _copy_json(self) -> None:
        if self.preset is None:
            return
        self.clipboard_clear()
        self.clipboard_append(json.dumps(self.preset.data, indent=2))
        self.status_var.set("JSON preset disalin ke clipboard.")

    # ------------------------------------------------------------------
    # Audio Preview & Live USB MIDI handlers
    # ------------------------------------------------------------------

    def _selected_preview_snapshot(self) -> int | None:
        target = self.preview_target_var.get()
        if target.startswith("Snapshot "):
            try:
                return int(target.split()[-1]) - 1
            except ValueError:
                return None
        return None

    def _browse_preview_wav(self) -> None:
        path = filedialog.askopenfilename(
            title="Pilih File Audio DI / Gitar (.wav 16-bit PCM)",
            filetypes=[("WAV Audio", "*.wav"), ("All Files", "*.*")],
        )
        if path:
            self._preview_wav_path = Path(path)
            self.preview_source_var.set(f"Sumber WAV: {self._preview_wav_path.name}")

    def _use_builtin_riff(self) -> None:
        self._preview_wav_path = None
        self.preview_source_var.set("Sumber: Built-in Guitar Riff (Karplus-Strong)")

    def play_audio_preview(self) -> bool:
        if self.preset is None:
            return False
        snap_idx = self._selected_preview_snapshot()
        try:
            wav_bytes = AudioPreviewEngine.render_wav_bytes(
                self.preset,
                source_wav=self._preview_wav_path,
                snapshot_index=snap_idx,
            )
            self.audio_player.play_wav_bytes(wav_bytes)
        except Exception as error:
            messagebox.showerror("Gagal Memutar Preview", str(error))
            return False
        target_label = self.preview_target_var.get()
        self.status_var.set(f"Memutar preview audio ({target_label})...")
        return True

    def stop_audio_preview(self) -> None:
        self.audio_player.stop()
        self.status_var.set("Preview audio dihentikan.")

    def _export_preview_wav(self) -> None:
        if self.preset is None:
            return
        path = filedialog.asksaveasfilename(
            title="Simpan Audio Preview (.wav)",
            defaultextension=".wav",
            initialfile=f"{self.preset.name}_preview.wav",
            filetypes=[("WAV Audio", "*.wav"), ("All Files", "*.*")],
        )
        if not path:
            return
        try:
            wav_bytes = AudioPreviewEngine.render_wav_bytes(
                self.preset,
                source_wav=self._preview_wav_path,
                snapshot_index=self._selected_preview_snapshot(),
            )
            Path(path).write_bytes(wav_bytes)
            self.status_var.set(f"Audio preview disimpan ke {path}")
        except Exception as error:
            messagebox.showerror("Gagal Export Preview WAV", str(error))

    def refresh_midi_devices(self) -> None:
        self._midi_devices = self.midi.list_devices()
        labels = [f"{d.index}: {d.name}" for d in self._midi_devices]
        self.midi_device_combo.configure(values=labels)
        if not labels:
            self.midi_device_var.set("(Tidak ada perangkat MIDI)")
            return
        pod_go = self.midi.find_pod_go_device()
        if pod_go is not None:
            self.midi_device_var.set(f"{pod_go.index}: {pod_go.name}")
        else:
            self.midi_device_var.set(labels[0])

    def _apply_midi_channel(self) -> None:
        try:
            self.midi.channel = int(self.midi_channel_var.get())
        except ValueError as err:
            self.status_var.set(f"MIDI channel tidak valid: {err}")
            self.midi_channel_var.set(str(self.midi.channel))

    def toggle_midi_connection(self) -> bool:
        if self.midi.is_connected:
            self.midi.disconnect()
            self.midi_connect_btn.configure(text="Connect USB MIDI")
            self.midi_status_var.set("Disconnected")
            self.midi_status_lbl.configure(fg=PALETTE["text_muted"])
            self.status_var.set("Koneksi USB MIDI diputuskan.")
            return False

        self._apply_midi_channel()
        selected = self.midi_device_var.get()
        device_idx: int | None = None
        if ":" in selected:
            try:
                device_idx = int(selected.split(":", 1)[0])
            except ValueError:
                device_idx = None

        try:
            dev = self.midi.connect(device_index=device_idx)
        except Exception as error:
            messagebox.showerror("Gagal Koneksi USB MIDI", str(error))
            return False

        self.midi_connect_btn.configure(text="Disconnect")
        self.midi_status_var.set(f"Connected: {dev.name}")
        self.midi_status_lbl.configure(fg=PALETTE["ok"])
        self.status_var.set(f"Terhubung ke USB MIDI: {dev.name} (Ch {self.midi.channel})")
        return True

    def _midi_action(self, fn, label: str) -> None:
        if not self.midi.is_connected:
            self.status_var.set("Belum terhubung ke USB MIDI — klik 'Connect USB MIDI' dulu.")
            return
        try:
            fn()
            self.status_var.set(f"MIDI terkirim: {label}")
        except Exception as error:
            self.status_var.set(f"MIDI error: {error}")

    def _midi_send_preset(self) -> None:
        try:
            setlist = 0 if "0" in self.midi_setlist_var.get() else 1
            program = int(self.midi_program_var.get())
        except ValueError:
            self.status_var.set("Nomor preset MIDI harus angka 0–127.")
            return
        self._midi_action(
            lambda: self.midi.select_preset(program=program, setlist=setlist),
            f"Setlist {setlist}, Preset {program}",
        )

    def _midi_exp_changed(self, pedal: int, value: float) -> None:
        if not self.midi.is_connected:
            return
        try:
            self.midi.set_expression(pedal, value)
        except Exception:
            pass


def launch_gui(initial_file: str | Path | None = None) -> None:
    """Launch the OpenPod Desktop GUI event loop."""
    app = OpenPodApp(initial_file=initial_file)
    app.mainloop()


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        prog="openpod-gui",
        description="Launch OpenPod Desktop GUI for Line 6 POD Go presets.",
    )
    parser.add_argument("filename", nargs="?", help="Optional .pgp preset file to open on startup.")
    args = parser.parse_args(argv)
    launch_gui(initial_file=args.filename)
