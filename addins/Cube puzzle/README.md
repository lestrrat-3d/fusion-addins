# Cube puzzle

A Fusion add-in that rebuilds the decad-gallery model `cubepuzzle`: a 3 x 3 twisty cube puzzle, 57 mm across, with 8
corner, 12 edge and 6 center pieces, 54 press-in tiles, six sleeves with M2 x 18 bolts and nuts, and one of two cores.
The `Sphere (K)` core is two hemispheres, two keys and two M2 x 25 joint bolts and nuts (106 bodies). The `Spider (S)`
core is one printed spider (99 bodies). The dialog takes the `Core` and the gallery's eight lengths, with its defaults
and input rules, and disables OK with the gallery's message while an input breaks a rule. The cube is built at the
design origin in a `Cube puzzle` component, whose sub-components are the gallery's containers.

## Gallery revision

Gallery revision: 63769a5c8ac4e261b91ee4cfb66a587226af0c4f (`GALLERY_REVISION` in `config.py`)

The add-in translates decad-gallery at this commit: `models/cubepuzzle`, and the M2 bolt and nut of `models/fastener`
that it builds from through `internal/m2fastener`.

## Install

See [../../README.md](../../README.md).

## Tests

From the `fusion-addins` root, run `python3 -m unittest discover -s "addins/Cube puzzle/tests"`. The tests cover the
pure geometry package `lib/gen/` (inputs, rules and messages, derived values of the gallery's representative cases,
junction end points, rotation tables, pocket poses, sketch profiles, body and container lists, expected values) and,
with Fusion mocked, the glue imports and the dialog. They need no Fusion.

## Build checks

The geometry builders are not in this version yet: OK prints one `error` line, `message="cubepuzzle: not built yet"`,
and builds nothing. Text Commands also shows `cubepuzzle fingerprint <64 hex>` and `cubepuzzle gallery <40 hex>` when
the add-in starts. The add-in writes no log file.

## License

See the root [LICENSE](../../LICENSE) of `fusion-addins`. `deploy.py` copies it into the installed folder.
