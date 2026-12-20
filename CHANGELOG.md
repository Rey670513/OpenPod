# Changelog

## [Unreleased]

### Added
- Dynamic block parser mapping based on `@type` attribute (independent of slot numbering)
- Dynamic Amp and Cab resolution in `PresetEditor`
- Integrated `metadata` model accessor and preset structure validation
- Snapshot editing API (`copy_from`, `has_parameter`, `revert_parameter`)
- Typed effect editors (`Distortion`, `Delay`, `Wah`, `Volume`, `EQ`) with parameter validation
- Input noise gate and Output routing controls in preset editor
- `BinaryWriter` serialization utility supporting little-endian primitives
- End-to-end `ModernRock` preset generator and comprehensive roundtrip test suite
- Parser that builds context-aware snapshot editors from JSON preset data
- Parser that maps JSON DSP slots to typed block editors
- Parser for metadata fields in JSON-formatted presets
- CLI inspection of preset names, blocks, and snapshots
- CLI JSON export that preserves the input file

### Documentation
- Added CLI examples and clarified that binary preset parsing and writing remain planned

## [0.1.0-alpha] - 2026-07

### Added
- BinaryReader
- Preset loader
- Header model
- Header parser
- Metadata model
- Public API
- CLI entry point

### Tests
- 11 unit tests passing
