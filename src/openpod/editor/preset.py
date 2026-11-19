import json
import tempfile
from pathlib import Path

from .amp import Amp
from .cab import Cab


class PresetEditor:
    """
    Editor for POD Go preset (.pgp) files.
    """

    def __init__(self, filename):
        self.filename = Path(filename)
        self.data = json.loads(self.filename.read_text())
        self._validate_structure()

    def _validate_structure(self):
        if not isinstance(self.data, dict) or "data" not in self.data:
            raise ValueError("struktur preset tidak valid: root 'data' tidak ditemukan")
        root = self.data["data"]
        if not isinstance(root, dict) or "meta" not in root:
            raise ValueError("struktur preset tidak valid: 'meta' tidak ditemukan")

    def validate(self) -> bool:
        """Validate that the preset contains complete tone and dsp0 structures."""
        self._validate_structure()
        root = self.data["data"]
        if "tone" not in root or not isinstance(root["tone"], dict):
            raise ValueError("struktur preset tidak valid: 'tone' tidak ditemukan")
        if "dsp0" not in root["tone"] or not isinstance(root["tone"]["dsp0"], dict):
            raise ValueError("struktur preset tidak valid: 'dsp0' tidak ditemukan")
        return True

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
        import math
        from numbers import Real
        if not isinstance(value, Real) or not math.isfinite(value):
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
        fs_dsp0 = (
            self.data.setdefault("data", {})
            .setdefault("tone", {})
            .setdefault("footswitch", {})
            .setdefault("dsp0", {})
        )
        entry = fs_dsp0.setdefault(key, {})
        return FootswitchAssignment(entry)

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
        if isinstance(identifier, int):
            return snapshots[identifier]
        for s in snapshots:
            if s.name == identifier:
                return s
        raise KeyError(identifier)

    def save(self, filename=None):
        target = self.filename if filename is None else Path(filename)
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
                json.dump(self.data, temp_file, indent=1)
                temp_file.flush()

            temp_path.replace(target)
        finally:
            if temp_path is not None:
                temp_path.unlink(missing_ok=True)
