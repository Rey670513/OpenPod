"""
Tone matcher engine: synthesizes Line 6 POD Go presets from audio features.
"""

from importlib.resources import files
import json
from pathlib import Path

from openpod.editor import PresetEditor
from .analyzer import AudioAnalyzer, AudioFeatures


class ToneMatcher:
    """Match and synthesize Line 6 POD Go presets from audio characteristics."""

    @classmethod
    def from_features(
        cls,
        features: AudioFeatures,
        name: str = "Matched Tone",
        template_name: str = "richie_sambora.pgp",
    ) -> PresetEditor:
        template_text = (
            files("openpod.templates")
            .joinpath(template_name)
            .read_text(encoding="utf-8")
        )
        preset = PresetEditor(data=json.loads(template_text))

        preset.name = name

        # Map tone spectral features to Amp parameters
        amp = preset.amp
        amp.bass = max(0.1, min(0.95, features.bass_energy))
        amp.mid = max(0.1, min(0.95, features.mid_energy))
        amp.treble = max(0.1, min(0.95, features.treble_energy))
        amp.presence = max(0.1, min(0.95, features.presence_energy))
        amp.drive = max(0.05, min(0.95, features.drive_estimate))

        # Adjust Cab HighCut & LowCut to contour the matched frequency profile
        if preset.has_cab:
            cab = preset.cab
            # High presence -> open up high cut, otherwise tame harsh fizz
            cab.high_cut = round(5000.0 + (features.presence_energy * 3000.0), 1)
            # High bass -> raise low cut to prevent mud
            cab.low_cut = round(80.0 + (features.bass_energy * 40.0), 1)

        # Distortions / Overdrive block logic
        try:
            dist = preset.find_model("HD2_DistScream808Mono")
            if features.drive_estimate >= 0.6:
                dist.enabled = True
                dist.set("Gain", float(round(features.drive_estimate, 2)))
            else:
                dist.enabled = False
        except KeyError:
            pass

        return preset

    @classmethod
    def match_audio(
        cls,
        audio_path: str | Path,
        name: str = "Matched Tone",
        template_name: str = "richie_sambora.pgp",
    ) -> PresetEditor:
        features = AudioAnalyzer.analyze_wav(audio_path)
        return cls.from_features(features, name=name, template_name=template_name)
