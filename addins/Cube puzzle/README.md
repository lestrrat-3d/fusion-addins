# Cube puzzle

A Fusion add-in that builds adjacent corner, edge and center pieces from the lower (-Z) layer of the decad-gallery
Cube puzzle. Stock mode builds each piece with its removable -Z pocket support. At default piece dimensions,
`Sliding joints` builds the edge and corner as separate caps and carriers in their seated positions. The center
stays one piece with its removable pocket support in either mode.
The add-in also builds six tiles and the -Z center's sleeve, M2 x 18 bolt and M2 nut. Choose
`Sphere (K)` for both core halves, a seam key and an M2 x 25 joint bolt, or `Spider (S)` for a one-piece core.
The optional `Origin point` and `Axis direction` selections place the cube's center and set its +Z direction.

## Gallery revision

Gallery revision: 17e53a32806ed3e5398b2ea245c8b31944d8c288 (`GALLERY_REVISION` in `config.py`)

The add-in translates decad-gallery at this commit: `models/cubepuzzle`, and the M2 bolt and nut of `models/fastener`
that it builds from through `internal/m2fastener`.
The sliding joints use the [revision 5 edge](https://github.com/lestrrat-3d/decad-gallery/commit/64f2fa7a68021014d0b5b2c377186c130d19afa0)
and [revision 1 corner](https://github.com/lestrrat-3d/decad-gallery/commit/5c4b1a85571bb615b33f853f2b6bd6b5b14b7579).

## Install

See [../../README.md](../../README.md).

## Tests

From the `fusion-addins` root, run `python3 -m unittest discover -s "addins/Cube puzzle/tests"`. The tests cover the
pure geometry package `lib/gen/` (inputs, rules and messages, derived values of the gallery's representative cases,
junction end points, rotation tables, pocket poses, support fit and clearance, sketch profiles, body and container
lists, expected values, the placement frame) and, with Fusion mocked, the glue imports, the dialog, the edge searches,
each part's steps and fallbacks, the build order, the placement transform, the copy and move matrices and the build
checks. They need no Fusion.

## Build checks

After the build the add-in compares the bodies with expected volumes, bounds and point probes from `lib/gen/`.
The support volume and bounds use the dialog's support dimensions. The gallery regression volumes apply at the
default model inputs. At the default rounds the add-in also compares each raw block, right after its rounds, with
the gallery's raw block volume. Then it checks for 19 bodies with `Sphere (K)` or 16
with `Spider (S)`, and reads the component tree back to verify each body belongs to its expected component. A tile
copy whose centre of mass lands off its place stops the build with an `error` line.

Text Commands shows `cubepuzzle fingerprint <64 hex>` and `cubepuzzle gallery <40 hex>` when the
add-in starts, one `summary` line with `bodies`, `expected`, `pass`, `fail` and `seconds` after a build, a `fallback`
line when Fusion refuses a junction round (the junction stays sharp) or a raw block's inner round (the block is
rebuilt with sharp plan corners), and an `error` line when a step fails, including a teardrop roof chamfer whose cap
area matches neither closed form. A failed check adds one line with `result=FAIL` (`volume`, `body`, `bounds`,
`probes`, `probe`, `count`, `containers` or `container`); a passing check adds nothing. A `cut` line with
`result=FAIL` means a cut removed no material. In sliding mode, each `sliding_part` line reports the solid
status, shell count, volume and bounds of a cap or carrier. The add-in writes no log file.

## License

See the root [LICENSE](../../LICENSE) of `fusion-addins`. `deploy.py` copies it into the installed folder.
