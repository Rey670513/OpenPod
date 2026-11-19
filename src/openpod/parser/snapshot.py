"""Parse snapshot entries from a JSON preset's tone object."""

from collections.abc import Mapping

from openpod.editor.snapshot import Snapshot


class SnapshotParser:
    """Build four context-aware snapshot editors from the preset tone."""

    def __init__(self, tone: Mapping):
        self.tone = tone

    def parse(self) -> list[Snapshot]:
        snapshots = []
        for index in range(4):
            key = f"snapshot{index}"
            if key in self.tone and isinstance(self.tone[key], Mapping):
                snapshots.append(
                    Snapshot(
                        self.tone[key],
                        tone=self.tone,
                        key=key,
                    )
                )
        return snapshots
