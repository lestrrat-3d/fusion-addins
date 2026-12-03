# Cube puzzle

A Fusion add-in that rebuilds the decad-gallery model `cubepuzzle`: a 3 x 3 twisty cube puzzle, 57 mm across, with 8
corner, 12 edge and 6 center pieces, 54 press-in tiles, six sleeves with M2 x 18 bolts and nuts, and one of two cores.
The `Sphere (K)` core is two hemispheres, two keys and two M2 x 25 joint bolts and nuts (106 bodies). The `Spider (S)`
core is one printed spider (99 bodies). The dialog takes the `Core` and the gallery's eight lengths, with its defaults
and input rules, and disables OK with the gallery's message while an input breaks a rule. The two optional selections
`Origin point` and `Axis direction` place the whole cube: the cube's center goes to the point and its +Z face axis
along the axis. With both empty the cube is built at the design origin in the gallery's pose. The bodies are built in
a `Cube puzzle` component, whose sub-components are the gallery's containers.

## Gallery revision

Gallery revision: 63769a5c8ac4e261b91ee4cfb66a587226af0c4f (`GALLERY_REVISION` in `config.py`)

The add-in translates decad-gallery at this commit: `models/cubepuzzle`, and the M2 bolt and nut of `models/fastener`
that it builds from through `internal/m2fastener`.

## Install

See [../../README.md](../../README.md).

## Tests

From the `fusion-addins` root, run `python3 -m unittest discover -s "addins/Cube puzzle/tests"`. The tests cover the
pure geometry package `lib/gen/` (inputs, rules and messages, derived values of the gallery's representative cases,
junction end points, rotation tables, pocket poses, sketch profiles, body and container lists, expected values, the
placement frame) and, with Fusion mocked, the glue imports, the dialog and its placement selections, the edge searches,
each part's steps and fallbacks, the build order, the placement transform, the copy and move matrices and the build
checks. They need no Fusion.

## Build checks

After the build the add-in compares each body with the expected values from `lib/gen/`: volume at the default inputs
(the gallery's regression pins), bounding box and point probes. At the default rounds it also compares each raw block,
right after its rounds, with the gallery's raw block volume. Then it counts the bodies and reads the component tree
back, which stands in for the gallery's `VerifyContainers`. A copy whose centre of mass lands off its place stops the
build with an `error` line.

Text Commands shows only these lines: `cubepuzzle fingerprint <64 hex>` and `cubepuzzle gallery <40 hex>` when the
add-in starts, one `summary` line with `bodies`, `expected`, `pass`, `fail` and `seconds` after a build, a `fallback`
line when Fusion refuses a junction round (the junction stays sharp) or a raw block's inner round (the block is
rebuilt with sharp plan corners), and an `error` line when a step fails, including a teardrop roof chamfer whose cap
area matches neither closed form. A failed check adds one line with `result=FAIL` (`volume`, `body`, `bounds`,
`probes`, `probe`, `count`, `containers` or `container`); a passing check adds nothing. A `cut` line with
`result=FAIL` means a cut removed no material. The add-in writes no log file.

## License

See the root [LICENSE](../../LICENSE) of `fusion-addins`. `deploy.py` copies it into the installed folder.
