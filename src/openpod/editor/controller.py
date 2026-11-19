"""
Footswitch and hardware expression controller mapping for Line 6 POD Go.
"""


class FootswitchAssignment:
    """Editor for block footswitch assignments."""

    def __init__(self, data: dict):
        self._data = data

    @property
    def index(self) -> int:
        return self._data.get("@fs_index", 0)

    @index.setter
    def index(self, value: int):
        self._data["@fs_index"] = int(value)

    @property
    def enabled(self) -> bool:
        return bool(self._data.get("@fs_enabled", True))

    @enabled.setter
    def enabled(self, value: bool):
        self._data["@fs_enabled"] = bool(value)

    @property
    def label(self) -> str:
        return self._data.get("@fs_label", "")

    @label.setter
    def label(self, value: str):
        self._data["@fs_label"] = str(value)

    @property
    def led_color(self) -> int:
        return self._data.get("@fs_ledcolor", 0)

    @led_color.setter
    def led_color(self, value: int):
        self._data["@fs_ledcolor"] = int(value)

    @property
    def momentary(self) -> bool:
        return bool(self._data.get("@fs_momentary", False))

    @momentary.setter
    def momentary(self, value: bool):
        self._data["@fs_momentary"] = bool(value)
