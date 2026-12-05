# Torsion spring

This add-in builds a round-wire torsion spring with a close-wound coil and two tangent legs. Its create dialog accepts
the gallery model's wire and outer diameters, body turns, leg lengths, leg angle and winding hand.

## Gallery revision

The add-in translates `models/torsionspring` at gallery revision `2cf397e5f0a79ff995157b3abf1ba0a948e82257`.

## Install

See [the fusion-addins README](../../README.md).

## Tests

From the `fusion-addins` root, run `python3 -m unittest discover -s "addins/Torsion spring/tests"`. The tests cover
input validation, dialog unit conversion, derived pitch and helix endpoint handling without Fusion.

## Build checks

The build checks the helix winding, one solid with one lump and shell, and the swept wire's expected volume. Text
Commands prints `torsionspring fingerprint <64 hex>` and `torsionspring gallery <40 hex>` on load, and a
`torsionspring summary` line with the solid count, measured and expected volumes, and winding hand after a build.

## License

See the root [LICENSE](../../LICENSE) of `fusion-addins`.
