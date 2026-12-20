import json
import math
from numbers import Real
import tempfile
from pathlib import Path

from .amp import Amp
from .cab import Cab


class PresetEditor:
    """
    Editor for POD Go preset (.pgp) files.
    """

    def __init__(self, filename=None, *, data=None):
        if data is not None:
            self.filename = Path(filename) if filename is not None else None
            self.data = data
        elif filename is not None:
            self.filename = Path(filename)
            self.data = json.loads(self.filename.read_text(encoding="utf-8"))
        else:
            raise ValueError("filename or data is required")
        self._validate_structure()

    def _validate_structure(self):
        if not isinstance(self.data, dict) or "data" not in self.data:
            raise ValueError("struktur preset tidak valid: root 'data' tidak ditemukan")
        root = self.data["data"]
        if not isinstance(root, dict) or "meta" not in root:
            raise ValueError("struktur preset tidak valid: 'meta' tidak ditemukan")

    def validate(self, strict_dsp: bool = False) -> bool:
        """Validate that the preset contains complete tone and dsp0 structures."""
        self._validate_structure()
        root = self.data["data"]
        if "tone" not in root or not isinstance(root["tone"], dict):
            raise ValueError("struktur preset tidak valid: 'tone' tidak ditemukan")
        if "dsp0" not in root["tone"] or not isinstance(root["tone"]["dsp0"], dict):
            raise ValueError("struktur preset tidak valid: 'dsp0' tidak ditemukan")
        if strict_dsp:
            alloc = self.check_dsp_allocation()
            if not alloc["valid"]:
                raise ValueError(f"DSP limit exceeded: {', '.join(alloc['errors'])}")
        return True

    def check_dsp_allocation(self) -> dict:
        """Verify POD Go hardware DSP limits (fixed blocks and max 4 assignable User FX)."""
        dsp0 = self.data.get("data", {}).get("tone", {}).get("dsp0", {})
        amp_count = 0
        cab_ir_count = 0
        wah_count = 0
        vol_count = 0
        fx_loop_count = 0
        eq_count = 0
        user_fx_count = 0

        for key, block in dsp0.items():
            if not key.startswith("block") or not isinstance(block, dict):
                continue
            model = str(block.get("@model", ""))
            type_attr = block.get("@type")

            if type_attr == 1 or model.startswith("HD2_Amp"):
                amp_count += 1
            elif type_attr in (2, 3) or model.startswith("HD2_Cab") or model.startswith("HD2_ImpulseResponse"):
                cab_ir_count += 1
            elif model.startswith("HD2_Wah"):
                wah_count += 1
            elif model.startswith("HD2_VolPan"):
                vol_count += 1
            elif model.startswith("HD2_FXLoop"):
                fx_loop_count += 1
            elif model.startswith("HD2_EQ"):
                eq_count += 1
            else:
                user_fx_count += 1

        errors = []
        if amp_count > 1:
            errors.append(f"Amp limit exceeded ({amp_count}/1)")
        if cab_ir_count > 1:
            errors.append(f"Cab/IR limit exceeded ({cab_ir_count}/1)")
        if wah_count > 1:
            errors.append(f"Wah limit exceeded ({wah_count}/1)")
        if vol_count > 1:
            errors.append(f"Volume limit exceeded ({vol_count}/1)")
        if fx_loop_count > 1:
            errors.append(f"FX Loop limit exceeded ({fx_loop_count}/1)")
        if eq_count > 1:
            errors.append(f"EQ limit exceeded ({eq_count}/1)")
        if user_fx_count > 4:
            errors.append(f"User FX limit exceeded ({user_fx_count}/4)")

        return {
            "amp_count": amp_count,
            "cab_ir_count": cab_ir_count,
            "wah_count": wah_count,
            "vol_count": vol_count,
            "fx_loop_count": fx_loop_count,
            "eq_count": eq_count,
            "user_fx_count": user_fx_count,
            "valid": len(errors) == 0,
            "errors": errors,
        }

    @property
    def metadata(self):
        from openpod.parser.metadata import MetadataParser

        return MetadataParser(self.data["data"]["meta"]).parse()

    @property
    def name(self):
        return self.data["data"]["meta"]["name"]

    @name.setter
    def name(self, value):
        self.data["data"]["meta"]["name"] = str(value)

    @property
    def tempo(self) -> float:
        global_params = self.data.get("data", {}).get("tone", {}).get("global", {})
        return float(global_params.get("@tempo", 120.0))

    @tempo.setter
    def tempo(self, value: float):
        if isinstance(value, bool) or not isinstance(value, Real) or not math.isfinite(value):
            raise ValueError("tempo must be a finite number")
        val = float(value)
        if not 20.0 <= val <= 300.0:
            raise ValueError("tempo must be between 20.0 and 300.0")
        global_params = self.data.setdefault("data", {}).setdefault("tone", {}).setdefault("global", {})
        global_params["@tempo"] = val

    @property
    def amp(self):
        for block in self.blocks:
            if isinstance(block, Amp):
                return block
        raise KeyError("Amp")

    @property
    def has_cab(self) -> bool:
        return any(isinstance(b, Cab) for b in self.blocks)

    @property
    def has_ir(self) -> bool:
        from .effects import IR
        return any(isinstance(b, IR) for b in self.blocks)

    @property
    def ir(self):
        from .effects import IR
        for block in self.blocks:
            if isinstance(block, IR):
                return block
        raise KeyError("IR")

    @property
    def cab(self):
        for block in self.blocks:
            if isinstance(block, Cab):
                return block
        if self.has_ir:
            raise KeyError("Cab block not found; preset uses an IR block (accessible via preset.ir)")
        raise KeyError("Cab")

    @property
    def input(self):
        dsp0 = self.data["data"]["tone"]["dsp0"]
        if "input" not in dsp0:
            raise KeyError("input")
        from .effects import InputBlock
        return InputBlock(dsp0["input"])

    @property
    def output(self):
        dsp0 = self.data["data"]["tone"]["dsp0"]
        if "output" not in dsp0:
            raise KeyError("output")
        from .effects import OutputBlock
        return OutputBlock(dsp0["output"])

    @property
    def blocks(self):
        dsp0 = self.data["data"]["tone"]["dsp0"]
        from openpod.parser.block import BlockParser

        return BlockParser(dsp0).parse()

    def find_model(self, model):
        for block in self.blocks:
            if block.model == model:
                return block

        raise KeyError(model)

    def _block_key(self, block) -> str:
        dsp0 = self.data.get("data", {}).get("tone", {}).get("dsp0", {})
        for key, data in dsp0.items():
            if data is block.data:
                return key
        raise ValueError("block does not belong to this preset")

    def footswitch(self, block):
        from .controller import FootswitchAssignment
        key = self._block_key(block)
        existing = (
            self.data.get("data", {})
            .get("tone", {})
            .get("footswitch", {})
            .get("dsp0", {})
            .get(key)
        )
        if isinstance(existing, dict):
            return FootswitchAssignment(existing)

        def _attach(entry: dict) -> None:
            fs_dsp0 = (
                self.data.setdefault("data", {})
                .setdefault("tone", {})
                .setdefault("footswitch", {})
                .setdefault("dsp0", {})
            )
            fs_dsp0[key] = entry

        return FootswitchAssignment({}, on_mutate=_attach)

    def assign_footswitch(
        self,
        block,
        index: int,
        label: str = None,
        led_color: int = None,
        momentary: bool = False,
    ):
        fs = self.footswitch(block)
        fs.index = index
        fs.enabled = True
        fs.momentary = momentary
        if label is not None:
            fs.label = label
        if led_color is not None:
            fs.led_color = led_color

    def assign_expression(
        self,
        block,
        parameter: str = "Pedal",
        controller: int = 1,
        min_val: float = 0.0,
        max_val: float = 1.0,
    ):
        if isinstance(controller, bool) or not isinstance(controller, int):
            raise ValueError("controller must be an integer")
        if (
            isinstance(min_val, bool)
            or not isinstance(min_val, Real)
            or not math.isfinite(min_val)
        ):
            raise ValueError("min_val must be a finite number")
        if (
            isinstance(max_val, bool)
            or not isinstance(max_val, Real)
            or not math.isfinite(max_val)
        ):
            raise ValueError("max_val must be a finite number")
        key = self._block_key(block)
        controllers = (
            self.data.setdefault("data", {})
            .setdefault("tone", {})
            .setdefault("controller", {})
            .setdefault("dsp0", {})
            .setdefault(key, {})
        )
        controllers[parameter] = {
            "@controller": int(controller),
            "@min": float(min_val),
            "@max": float(max_val),
        }

    @property
    def snapshots(self):
        tone = self.data["data"]["tone"]
        from openpod.parser.snapshot import SnapshotParser

        return SnapshotParser(tone).parse()

    def snapshot(self, identifier):
        snapshots = self.snapshots
        if isinstance(identifier, int) and not isinstance(identifier, bool):
            return snapshots[identifier]
        for s in snapshots:
            if s.name == identifier:
                return s
        raise KeyError(identifier)

    def save(self, filename=None):
        if filename is None:
            if self.filename is None:
                raise ValueError(
                    "filename is required when saving an unsaved or generated preset"
                )
            target = self.filename
        else:
            target = Path(filename)
        temp_path = None

        try:
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                dir=target.parent,
                prefix=f".{target.name}.",
                suffix=".tmp",
                delete=False,
            ) as temp_file:
                temp_path = Path(temp_file.name)
                json.dump(self.data, temp_file, indent=1, allow_nan=False)
                temp_file.flush()

            temp_path.replace(target)
        finally:
            if temp_path is not None:
                temp_path.unlink(missing_ok=True)
