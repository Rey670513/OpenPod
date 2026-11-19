"""Build typed block editors from a JSON preset's DSP block mapping."""

from collections.abc import Mapping

from openpod.editor.amp import Amp
from openpod.editor.block import Block
from openpod.editor.cab import Cab


class BlockParser:
    """Map DSP block slots to the corresponding editor types."""

    def __init__(self, dsp_blocks: Mapping):
        self.dsp_blocks = dsp_blocks

    def parse(self) -> list[Block]:
        from openpod.editor.effects import IR
        parsed_blocks = []
        for key, block_data in self.dsp_blocks.items():
            if not key.startswith("block"):
                continue
            type_attr = block_data.get("@type") if isinstance(block_data, Mapping) else None
            model_attr = block_data.get("@model", "") if isinstance(block_data, Mapping) else ""
            if type_attr == 1:
                block_type = Amp
            elif type_attr == 2:
                block_type = Cab
            elif type_attr == 3 or (isinstance(model_attr, str) and model_attr.startswith("HD2_ImpulseResponse")):
                block_type = IR
            else:
                block_type = Block
            parsed_blocks.append(block_type(block_data))
        return parsed_blocks
