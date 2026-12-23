"""
Cab editor.
"""

from .block import Block


class Cab(Block):
    def __init__(self, block):
        super().__init__(block)

    def _resolve_key(self, *candidates: str) -> str:
        for key in candidates:
            if key in self._block:
                return key
        return candidates[0]

    @property
    def low_cut(self):
        return self._block[self._resolve_key("LowCut", "Low Cut")]

    @low_cut.setter
    def low_cut(self, value):
        self.set(self._resolve_key("LowCut", "Low Cut"), float(value))

    @property
    def high_cut(self):
        return self._block[self._resolve_key("HighCut", "High Cut")]

    @high_cut.setter
    def high_cut(self, value):
        self.set(self._resolve_key("HighCut", "High Cut"), float(value))

    @property
    def distance(self):
        return self._block["Distance"]

    @distance.setter
    def distance(self, value):
        self.set("Distance", float(value))

    @property
    def level(self):
        return self._block["Level"]

    @level.setter
    def level(self, value):
        self.set("Level", float(value))

