from openpod.editor import Amp, Block, Cab, PresetEditor
from openpod.parser.block import BlockParser


def test_block_parser_maps_preset_slots_to_typed_editors():
    preset = PresetEditor("Richie Sambora.pgp")
    parser = BlockParser(preset.data["data"]["tone"]["dsp0"])

    blocks = parser.parse()

    assert len(blocks) == len(preset.blocks)
    assert isinstance(blocks[0], Block)
    assert isinstance(blocks[3], Amp)
    assert isinstance(blocks[4], Cab)
    assert blocks[3].model == preset.amp.model
    assert blocks[4].model == preset.cab.model


def test_block_parser_skips_non_block_dsp_entries():
    blocks = BlockParser(
        {
            "tempo": 120,
            "block0": {"@model": "Delay", "@enabled": True},
            "metadata": {"name": "test"},
        }
    ).parse()

    assert len(blocks) == 1
    assert blocks[0].model == "Delay"


def test_block_parser_maps_blocks_by_type_attribute_regardless_of_slot():
    dsp_data = {
        "block1": {"@model": "HD2_AmpCustom", "@type": 1, "@position": 1, "Drive": 0.5},
        "block2": {"@model": "HD2_CabCustom", "@type": 2, "@position": 2, "Level": 0.0},
        "block3": {"@model": "HD2_DistCustom", "@type": 0, "@position": 3},
        "block4": {"@model": "HD2_DelayCustom", "@type": 5, "@position": 4},
    }
    blocks = BlockParser(dsp_data).parse()

    assert len(blocks) == 4
    assert isinstance(blocks[0], Amp)
    assert isinstance(blocks[1], Cab)
    assert type(blocks[2]) is Block
    assert type(blocks[3]) is Block


def test_block_parser_returns_empty_list_for_empty_dsp():
    assert BlockParser({}).parse() == []

