# OpenPod

OpenPod is a Python SDK for reading and editing Line 6 POD Go preset (`.pgp`) files.

## Requirements

- Python 3.12 or newer

## Install for development

From the repository root, install OpenPod in editable mode:

```bash
python -m pip install -e .
```

## Inspect and export from the command line

After installing OpenPod, inspect a preset to see its name, blocks, and
snapshots:

```bash
openpod inspect "input.pgp"
```

Export the preset data as formatted JSON while keeping the input file intact:

```bash
openpod export-json "input.pgp" "output.json"
```

Match a guitar tone from a 16-bit PCM `.wav` recording and synthesize a preset:

```bash
openpod match "reference.wav" -o "matched.pgp" -n "Matched Lead"
```

All commands report missing files and invalid inputs as command-line errors. The current editor and CLI read the JSON representation used by the included preset examples.

## Edit a preset

```python
from openpod.editor import PresetEditor

preset = PresetEditor("input.pgp")

preset.name = "Soul Blues"
preset.cab.level = -3.5
distortion = preset.find_model("HD2_DistScream808Mono")

preset.snapshots[0].set_parameter(preset.amp, "Drive", 0.2)
preset.snapshots[0].set_block_enabled(distortion, False)
preset.snapshots[0].name = "Clean"
preset.snapshots[1].set_parameter(preset.amp, "Drive", 0.3)
preset.snapshots[1].set_block_enabled(distortion, False)
preset.snapshots[1].name = "Rhythm"
preset.snapshots[2].set_parameter(preset.amp, "Drive", 0.4)
preset.snapshots[2].set_block_enabled(distortion, True)
preset.snapshots[2].name = "Crunch"
preset.snapshots[3].set_parameter(preset.amp, "Drive", 0.5)
preset.snapshots[3].set_block_enabled(distortion, True)
preset.snapshots[3].name = "Lead"

# Save a copy, keeping the input file unchanged.
preset.save("soul-blues.pgp")
```

`preset.snapshots` contains the four snapshots in order. The example assigns
and names every slot so all four snapshots are enabled in the output preset.
`snapshot.set_block_enabled(block, enabled)` stores a block's bypass state for
that snapshot without changing the block's shared base state.
Assigning to `preset.name` or a snapshot's `name` converts the value to a
string. Calling
`preset.save()` without a filename writes changes back to the file that was
loaded. Setting a value such as `preset.amp.drive` changes the block's shared
base value. Use `snapshot.set_parameter(block, name, value)` to assign a
parameter to the Snapshots controller and give that snapshot its own value.
Block parameter values use the numeric scale stored in the preset (for example,
Amp controls such as Drive are typically between `0.0` and `1.0`. The typed
`Amp` editor rejects non-finite or out-of-range values for its normalized
controls. Generic block parameters keep their model-specific native scales and
reject non-finite numbers; OpenPod does not guess undocumented parameter bounds.

## Work with blocks

The editor exposes typed `Amp` and `Cab` objects for their corresponding preset
slots. Other blocks use the generic `Block` API. All three types are available
from `openpod.editor`.

```python
from openpod.editor import Amp, Block, Cab, PresetEditor

preset = PresetEditor("input.pgp")
for block in preset.blocks:
    print(block.model, block.enabled)

amp = preset.find_model("HD2_AmpBrit2204")
assert isinstance(amp, Amp)

delay = preset.find_model("HD2_DelayElephantManStereo")
delay.parameter("Mix").value = 0.5
```

`find_model()` takes the exact model identifier stored in the preset and raises
`KeyError` if it is not found. A block's generic parameter API is available
through `parameters`, `get()`, `set()`, item access, and `parameter()`.

## Additional SDK features

- **Generators & Tone Matching:** `ModernRock()` and `ToneMatcher.match_audio(wav_path, name=...)` build presets from the bundled template; call `preset.save("output.pgp")` with an explicit output path.
- **IR, Input & Output blocks:** Access 3rd-party Impulse Response blocks via `preset.ir` (`preset.has_ir` / `preset.has_cab`), noise gate via `preset.input`, and output gain/pan via `preset.output`.
- **Hardware Controls & Tempo:** Read/assign footswitches with `preset.footswitch(block)` / `preset.assign_footswitch(...)`, map expression pedals with `preset.assign_expression(...)`, and adjust global or per-snapshot BPM (`20.0–300.0`) via `preset.tempo` and `snapshot.tempo`.
- **DSP Budget Guard:** Check POD Go block limits with `preset.check_dsp_allocation()` or `preset.validate(strict_dsp=True)`.
- **Audio Preview Simulator:** Render approximate local WAV previews of Amp Drive, 4-band EQ, and Cab/IR filters using `AudioPreviewEngine` and play asynchronously on Windows with `AudioPlayer`.
- **Live USB MIDI Controller:** Control a connected Line 6 POD Go in real time over native Windows USB MIDI (`PodGoMidiController` — Snapshots CC 69, Footswitches CC 49–54, Presets PC/Bank, EXP1/EXP2, Tap Tempo, Tuner, All Bypass).

## Desktop App (GUI)

Launch the native OpenPod Desktop editor directly:

```bash
openpod gui
# or open a preset directly:
openpod gui "Richie Sambora.pgp"
```

On Windows, you can also double-click `OpenPod.bat` (or drag a `.pgp` file onto it) to open the app without a console window. To build a standalone `dist\OpenPod.exe` with PyInstaller:

```powershell
.\scripts\build_exe.ps1
```

## Run tests

Install pytest and run the suite from the repository root:

```bash
python -m pip install pytest
python -m pytest
```
