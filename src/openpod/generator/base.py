from importlib.resources import files
import json

from openpod.editor import PresetEditor


class BaseGenerator(PresetEditor):

    def __init__(self, template_name):
        template_text = (
            files("openpod.templates")
            .joinpath(template_name)
            .read_text(encoding="utf-8")
        )
        super().__init__(data=json.loads(template_text))
