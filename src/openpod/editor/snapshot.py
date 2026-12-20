"""
Snapshot editor.
"""

from .block import Block


SNAPSHOT_CONTROLLER = 11


class Snapshot:
    def __init__(self, data, tone=None, key=None):
        self._data = data
        self._tone = tone
        self._key = key

    @property
    def name(self):
        return self._data["@name"]

    @name.setter
    def name(self, value):
        self._data["@name"] = str(value)

    @property
    def valid(self):
        return bool(self._data.get("@valid", False))

    @property
    def index(self):
        return self._index()

    @property
    def tempo(self) -> float:
        return float(self._data.get("@tempo", 120.0))

    @tempo.setter
    def tempo(self, value: float):
        import math
        from numbers import Real
        if isinstance(value, bool) or not isinstance(value, Real) or not math.isfinite(value):
            raise ValueError("tempo must be a finite number")
        val = float(value)
        if not 20.0 <= val <= 300.0:
            raise ValueError("tempo must be between 20.0 and 300.0")
        self._data["@tempo"] = val

    def get_parameter(self, block, name):
        self._validate_parameter(block, name)
        block_key = self._block_key(block)
        value = (
            self._data.get("controllers", {})
            .get("dsp0", {})
            .get(block_key, {})
            .get(name)
        )

        if value is not None and "@value" in value:
            return value["@value"]

        return block.get(name)

    def has_parameter(self, block, name):
        self._validate_parameter(block, name)
        block_key = self._block_key(block)
        controllers = self._data.get("controllers", {}).get("dsp0", {}).get(block_key, {})
        return name in controllers and "@value" in controllers[name]

    def revert_parameter(self, block, name):
        self._validate_parameter(block, name)
        block_key = self._block_key(block)
        controllers = self._data.get("controllers", {}).get("dsp0", {}).get(block_key, {})
        if name in controllers:
            del controllers[name]
        self._sync_snapshot_controller(block_key, name)

    def copy_from(self, source):
        if not isinstance(source, Snapshot):
            raise TypeError("source must be a Snapshot instance")
        import copy
        self.name = source.name
        self._data["@valid"] = source.valid
        if "@tempo" in source._data:
            self._data["@tempo"] = source._data["@tempo"]
        else:
            self._data.pop("@tempo", None)
        if "blocks" in source._data:
            self._data["blocks"] = copy.deepcopy(source._data["blocks"])
        else:
            self._data.pop("blocks", None)
        if "controllers" in source._data:
            self._data["controllers"] = copy.deepcopy(source._data["controllers"])
        else:
            self._data.pop("controllers", None)

    def get_block_enabled(self, block):
        self._validate_block(block)
        block_key = self._block_key(block)

        if not self._data.get("@valid", False):
            return block.enabled

        return (
            self._data.get("blocks", {})
            .get("dsp0", {})
            .get(block_key, block.enabled)
        )

    def set_block_enabled(self, block, enabled):
        self._validate_block(block)
        block_key = self._block_key(block)
        self._initialize_block_states()

        snapshot_blocks = self._data.setdefault("blocks", {}).setdefault("dsp0", {})
        snapshot_blocks[block_key] = bool(enabled)
        self._data["@valid"] = True

    def set_parameter(self, block, name, value):
        self._validate_parameter(block, name)
        block.validate_parameter_value(name, value)
        block_key = self._block_key(block)
        self._initialize_block_states()

        # A parameter assigned to snapshots needs a value entry in every existing slot.
        # Unset slots inherit the block's current value until explicitly changed.
        snapshot_values = []
        for index in range(4):
            snapshot_key = f"snapshot{index}"
            snapshot = self._tone.get(snapshot_key)
            if not isinstance(snapshot, dict):
                continue
            controllers = snapshot.setdefault("controllers", {}).setdefault("dsp0", {})
            block_controllers = controllers.setdefault(block_key, {})
            parameter = block_controllers.setdefault(
                name,
                {"@fs_enabled": False, "@value": block.get(name)},
            )
            if "@value" not in parameter:
                parameter["@value"] = block.get(name)
            parameter.setdefault("@fs_enabled", False)
            if snapshot is self._data:
                parameter["@value"] = value
            snapshot_values.append(parameter["@value"])

        target_parameter = (
            self._data.setdefault("controllers", {})
            .setdefault("dsp0", {})
            .setdefault(block_key, {})
            .setdefault(name, {"@fs_enabled": False, "@value": value})
        )
        target_parameter["@value"] = value
        self._data["@valid"] = True
        if not snapshot_values:
            snapshot_values.append(value)

        assignment = (
            self._tone.setdefault("controller", {})
            .setdefault("dsp0", {})
            .setdefault(block_key, {})
        )
        assignment[name] = {
            "@min": min(snapshot_values),
            "@max": max(snapshot_values),
            "@controller": SNAPSHOT_CONTROLLER,
        }

    def _sync_snapshot_controller(self, block_key, name):
        if self._tone is None:
            return
        controller_dsp0 = self._tone.get("controller", {}).get("dsp0", {})
        block_assignments = controller_dsp0.get(block_key)
        if not isinstance(block_assignments, dict):
            return
        assignment = block_assignments.get(name)
        if not isinstance(assignment, dict) or assignment.get("@controller") != SNAPSHOT_CONTROLLER:
            return

        remaining_values = []
        for index in range(4):
            snapshot = self._tone.get(f"snapshot{index}")
            if not isinstance(snapshot, dict):
                continue
            param = (
                snapshot.get("controllers", {})
                .get("dsp0", {})
                .get(block_key, {})
                .get(name)
            )
            if isinstance(param, dict) and "@value" in param:
                remaining_values.append(param["@value"])

        if not remaining_values:
            del block_assignments[name]
            if not block_assignments:
                del controller_dsp0[block_key]
        else:
            assignment["@min"] = min(remaining_values)
            assignment["@max"] = max(remaining_values)

    def _validate_parameter(self, block, name):
        self._validate_block(block)
        if name not in block.parameters:
            raise KeyError(name)

    def _validate_block(self, block):
        if not isinstance(block, Block):
            raise TypeError("block must be a Block instance")

    def _initialize_block_states(self):
        if self._data.get("@valid", False):
            return

        snapshot_blocks = self._data.setdefault("blocks", {}).setdefault("dsp0", {})
        for key, block_data in self._tone["dsp0"].items():
            if key.startswith("block") and "@enabled" in block_data:
                snapshot_blocks[key] = block_data["@enabled"]

    def _block_key(self, block):
        if self._tone is None:
            raise RuntimeError("snapshot parameter access requires a preset context")

        for key, data in self._tone["dsp0"].items():
            if key.startswith("block") and data is block.data:
                return key

        raise ValueError("block does not belong to this preset")

    def _index(self):
        if self._tone is None or self._key is None:
            raise RuntimeError("snapshot parameter access requires a preset context")
        return int(self._key.removeprefix("snapshot"))
