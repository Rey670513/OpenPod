"""
Effect block editors for POD Go DSP blocks.
"""

from .block import Block


class Distortion(Block):
    """Editor for distortion, overdrive, and fuzz blocks."""

    @property
    def gain(self):
        return self._block["Gain"]

    @gain.setter
    def gain(self, value):
        self.set("Gain", float(value))

    @property
    def tone(self):
        return self._block["Tone"]

    @tone.setter
    def tone(self, value):
        self.set("Tone", float(value))

    @property
    def level(self):
        return self._block["Level"]

    @level.setter
    def level(self, value):
        self.set("Level", float(value))


class Delay(Block):
    """Editor for delay blocks."""

    @property
    def time(self):
        return self._block["Time"]

    @time.setter
    def time(self, value):
        self.set("Time", float(value))

    @property
    def feedback(self):
        return self._block["Feedback"]

    @feedback.setter
    def feedback(self, value):
        self.set("Feedback", float(value))

    @property
    def mix(self):
        return self._block["Mix"]

    @mix.setter
    def mix(self, value):
        self.set("Mix", float(value))

    @property
    def depth(self):
        return self._block.get("Depth")

    @depth.setter
    def depth(self, value):
        self.set("Depth", float(value))

    @property
    def level(self):
        return self._block["Level"]

    @level.setter
    def level(self, value):
        self.set("Level", float(value))


class Wah(Block):
    """Editor for wah blocks."""

    @property
    def pedal(self):
        return self._block["Pedal"]

    @pedal.setter
    def pedal(self, value):
        self.set("Pedal", float(value))

    @property
    def mix(self):
        return self._block.get("Mix")

    @mix.setter
    def mix(self, value):
        self.set("Mix", float(value))

    @property
    def level(self):
        return self._block.get("Level")

    @level.setter
    def level(self, value):
        self.set("Level", float(value))


class Volume(Block):
    """Editor for volume/pan blocks."""

    @property
    def pedal(self):
        return self._block["Pedal"]

    @pedal.setter
    def pedal(self, value):
        self.set("Pedal", float(value))

    @property
    def volume_taper(self):
        return self._block.get("VolumeTaper")

    @volume_taper.setter
    def volume_taper(self, value):
        self.set("VolumeTaper", bool(value))


class EQ(Block):
    """Editor for equalizer blocks."""

    @property
    def center_freq(self):
        return self._block.get("CenterFreq")

    @center_freq.setter
    def center_freq(self, value):
        self.set("CenterFreq", float(value))

    @property
    def tilt(self):
        return self._block.get("Tilt")

    @tilt.setter
    def tilt(self, value):
        self.set("Tilt", float(value))

    @property
    def level(self):
        return self._block["Level"]

    @level.setter
    def level(self, value):
        self.set("Level", float(value))


class InputBlock(Block):
    """Editor for input routing and noise gate."""

    @property
    def noise_gate(self):
        return bool(self._block.get("noiseGate", False))

    @noise_gate.setter
    def noise_gate(self, value):
        self.set("noiseGate", bool(value))

    @property
    def threshold(self):
        return self._block.get("threshold")

    @threshold.setter
    def threshold(self, value):
        self.set("threshold", float(value))

    @property
    def decay(self):
        return self._block.get("decay")

    @decay.setter
    def decay(self, value):
        self.set("decay", float(value))


class OutputBlock(Block):
    """Editor for output routing, gain, and pan."""

    @property
    def gain(self):
        return self._block.get("gain")

    @gain.setter
    def gain(self, value):
        self.set("gain", float(value))

    @property
    def pan(self):
        return self._block.get("pan")

    @pan.setter
    def pan(self, value):
        self.set("pan", float(value))


class IR(Block):
    """Editor for 3rd-party Impulse Response (IR) blocks."""

    @property
    def index(self) -> int:
        return int(self._block.get("Index", 1))

    @index.setter
    def index(self, value: int):
        self.set("Index", int(value))

    @property
    def low_cut(self) -> float:
        return float(self._block.get("LowCut", 0.0))

    @low_cut.setter
    def low_cut(self, value: float):
        self.set("LowCut", float(value))

    @property
    def high_cut(self) -> float:
        return float(self._block.get("HighCut", 20000.0))

    @high_cut.setter
    def high_cut(self, value: float):
        self.set("HighCut", float(value))

    @property
    def mix(self) -> float:
        return float(self._block.get("Mix", 1.0))

    @mix.setter
    def mix(self, value: float):
        self.set("Mix", float(value))

    @property
    def level(self) -> float:
        return float(self._block.get("Level", 0.0))

    @level.setter
    def level(self, value: float):
        self.set("Level", float(value))
