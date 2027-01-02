# fusion-addins

Autodesk Fusion add-ins translated from [decad-gallery](https://github.com/lestrrat-3d/decad-gallery) models. Each
checked-in translation lives in its own folder under `addins/`. Update that translation and its tests together
when taking changes from the gallery. `lib/addinkit/` holds runtime code shared by every add-in. Its `general_utils.py` and `event_utils.py`
come from Autodesk's add-in template and keep Autodesk's copyright notice.

## Add-ins

<!-- addins:start -->
<!-- Generated with the add-ins. Do not edit by hand. -->

| Image | Add-in | Description |
|-------|--------|-------------|
| <a href="addins/Bearing%20dispenser"><img src="https://raw.githubusercontent.com/lestrrat-3d/decad-gallery/71a20eee810ef437fdfa4bbb257748e447f6b1a7/models/bearingdispenser/images/hero.png" alt="A blue two-lane bearing dispenser full of bearings, with an orange lever at its side" width="240"></a> | [Bearing dispenser](addins/Bearing%20dispenser) | A wall dispenser for two stacks of ball bearings. |
| <a href="addins/Crank%20Handle"><img src="https://raw.githubusercontent.com/lestrrat-3d/decad-gallery/a8114921f7302d1c3f862dcc8eca44f2dab108be/models/crankhandle/images/hero.png" alt="Crank handle for a 5 mm D-flat shaft: a red arm and a dark handle that turns on its pin" width="240"></a> | [Crank handle](addins/Crank%20Handle) | A printed hand crank for a D-flat shaft. |
| <a href="addins/Cube%20puzzle"><img src="https://raw.githubusercontent.com/lestrrat-3d/decad-gallery/17e53a32806ed3e5398b2ea245c8b31944d8c288/models/cubepuzzle/images/hero.png" alt="A 3 x 3 twisty cube puzzle with its top layer turned 30 degrees" width="240"></a> | [Cube puzzle](addins/Cube%20puzzle) | A 3 × 3 twisty cube puzzle, 57 mm across (19 mm per layer), printed in PLA. |
| <a href="addins/Graham%20escapement"><img src="https://raw.githubusercontent.com/lestrrat-3d/decad-gallery/45b58754b323ac486003e959ba344e5685260e0f/models/escapement/images/hero.png" alt="A Graham deadbeat escapement movement: a spring-driven great wheel and a 30-tooth escape wheel, an anchor, a crutch and a 180 mm pendulum in an open two-plate frame, seen from the front with the pendulum at rest and the mainspring in view" width="240"></a> | [Graham escapement](addins/Graham%20escapement) | A desk-clock-size Graham escapement. |
| <a href="addins/Mechanical%20NAND%20gate"><img src="https://raw.githubusercontent.com/lestrrat-3d/decad-gallery/73fcce7bcb23da65675889e37c2e45635b7f3ed0/models/nandgate/images/hero.png" alt="Three NAND gate modules joined in a tree, with four press-again buttons on the left: two gates side by side feed the third through turquoise links" width="240"></a> | [Mechanical NAND gate](addins/Mechanical%20NAND%20gate) | A NAND gate that computes with sliding parts. |
| <a href="addins/One-way%20clutch"><img src="https://raw.githubusercontent.com/lestrrat-3d/decad-gallery/a8114921f7302d1c3f862dcc8eca44f2dab108be/models/onewayclutch/images/hero.png" alt="A one-way clutch cut at the hub's mid-height: three pawl heads seated in the teeth of the ring, the arms behind them, the back plate below, and the ring's three bolt ears outside" width="240"></a> | [One-way clutch](addins/One-way%20clutch) | A printed one-way clutch for a D-flat shaft. |
| <a href="addins/Planetary%20gearbox"><img src="https://raw.githubusercontent.com/lestrrat-3d/decad-gallery/c2cbb770602f28d1ed797ecf747f9e5de6ca4220/models/planetarygearbox/images/hero.png" alt="The default two-stage planetary gearbox, fully assembled, with the ring gear and both end covers cut open to show the planets, carriers, shafts and bearings inside" width="240"></a> | [Planetary gearbox](addins/Planetary%20gearbox) | A compact planetary speed reducer. |
| <a href="addins/Plaque%20stand"><img src="https://raw.githubusercontent.com/lestrrat-3d/decad-gallery/b2200f3eb988273abd396d94c79a8bf671d2d9c6/models/plaquestand/images/hero.png" alt="A flat plaque leaning back in two blue brackets joined by a rail" width="240"></a> | [Plaque stand](addins/Plaque%20stand) | A desk or shelf stand for a flat, heavy rectangular plaque, built from separate printed parts to save plastic: two identical brackets joined by a printed rail, with two M2 bolts and nuts. |
| <a href="addins/Seven-segment%20display"><img src="https://raw.githubusercontent.com/lestrrat-3d/decad-gallery/63769a5c8ac4e261b91ee4cfb66a587226af0c4f/models/sevensegment/images/hero.png" alt="The display showing the digit 2: seven rotors turn in windows of the top plate, a yellow face toward the viewer where a segment is lit and black where it is off, on an open frame with a push button on the front" width="240"></a> | [Seven-segment display](addins/Seven-segment%20display) | A printed, mechanical digit 0 to 9. |
| <a href="addins/Torsion%20spring"><img src="https://raw.githubusercontent.com/lestrrat-3d/decad-gallery/2cf397e5f0a79ff995157b3abf1ba0a948e82257/models/torsionspring/images/hero.png" alt="Round-wire torsion spring with a close-wound coil and two long, straight legs" width="240"></a> | [Torsion spring](addins/Torsion%20spring) | A stainless round-wire torsion spring with a close-wound coil and two straight tangent legs. |
| <a href="addins/Turbine%20fan"><img src="https://raw.githubusercontent.com/lestrrat-3d/decad-gallery/a8114921f7302d1c3f862dcc8eca44f2dab108be/models/turbinefan/images/hero.png" alt="Three-blade turbine fan on a clamping hub, seen from the front and above" width="240"></a> | [Turbine fan](addins/Turbine%20fan) | A three-blade fan whose blades are shaped like small wind turbine blades: with a thick round root, a widest section near the hub, and a taper to a thin tip. |

<!-- addins:end -->

## Requirements

- Autodesk Fusion.
- Python 3.12 or newer to run `deploy.py`. It uses only the standard library. On native Windows, run it as
  `py deploy.py ...`.

## Install an add-in

`python3 deploy.py deploy <addin>` copies the add-in's runtime files into Fusion's AddIns folder. It also
adds the shared `lib/addinkit/` (copied to the same path in the installed folder) and `LICENSE`. Fusion does not load
add-ins from `\\wsl.localhost` paths, so the copy is required.

The script picks the destination folder from the first of these that applies:

1. The environment variable `FUSION_ADDIN_DIR`, set to the add-in's own folder (`<AddIns folder>/<addin>`).
2. A `.deploy.conf` file at the repository root. It is untracked, and each add-in deploys to
   `<addins_dir>/<addin>`:

   ```ini
   [deploy]
   addins_dir = /mnt/c/Users/<you>/AppData/Roaming/Autodesk/Autodesk Fusion 360/API/AddIns
   ```

3. The single standard AddIns folder that exists on the machine (WSL, Windows or macOS).

When it finds zero or several standard folders, it exits with code 2 and lists the options above.

Deploy deletes files in the destination that the add-in no longer ships. It keeps bytecode and any debug logs, and it
prints the fingerprint of what it installed.

After deploying, open Fusion's Scripts and Add-Ins dialog, select the add-in, and run it. After redeploying changed
code, stop the add-in and run it again in that dialog, because Fusion keeps the old Python modules loaded until then.

## Check a deployed copy

The fingerprint is a SHA-256 over the installed files: the add-in's files, `lib/addinkit/` and `LICENSE`.
`python3 deploy.py fingerprint <addin>` prints it without installing. Editing `lib/addinkit/` or `LICENSE` changes every
add-in's fingerprint, so redeploy every add-in.

`python3 deploy.py verify <addin>` prints `match` when the deployed
folder has the same fingerprint as this checkout. Otherwise it prints `mismatch` and the files that differ.

Inside Fusion, each command dialog shows a Build line with the first 12 characters of the fingerprint. Compare it
with the first 12 characters printed by `python3 deploy.py fingerprint <addin>`.

## Check an add-in

`python3 deploy.py check <addin>` builds the bundle that `deploy` would install into `.tmp/check/<addin>/` and reports
every problem it finds. It exits with 1 when there are problems and prints each one. It rejects:

- a missing manifest, entry `.py` file or `config.py`;
- an add-in folder that holds `LICENSE` or `lib/addinkit/`, because `deploy.py` adds those;
- files outside the shipped list;
- Python files that do not compile;
- a manifest without a lowercase UUID `id`, or with a non-empty `version`.

On success it prints the file counts and the fingerprint.

## Regenerate the Cube puzzle add-in

Use the [Cube puzzle gallery revisions](addins/Cube%20puzzle/README.md#gallery-revision) when updating the
translation. Carry forward `commands/cubepuzzle/parts_sliding.py`, the sliding and stock command paths,
and their tests. The root test suite checks the shipped module and runs both Cube puzzle mode regressions
even if regeneration replaces the add-in's own test folder.

## Tests

Run `python3 -m unittest discover` from the repository root. An add-in may carry its own tests in
`addins/<addin>/tests/`. Run them with `python3 -m unittest discover -s "addins/<addin>/tests"`. CI runs both on
Python 3.12 and 3.13, and runs the second command for every add-in that has a `tests/` folder.
Keep the root `lib/` free of an `__init__.py`: `addinkit/__init__.py` imports `adsk`, so discovery must not reach it.

## License

This software, including its source code, is licensed under the
[PolyForm Noncommercial License 1.0.0](LICENSE). The root `LICENSE` covers every add-in. Deploy copies it into each
installed folder.

Commercial use, including internal business use, requires a separate commercial license from the copyright holder,
unless the PolyForm Noncommercial License permits it.

Downloading, installing, or copying the software free of charge does not grant permission for commercial use.

To obtain a commercial license, contact the author on Bluesky:
[@lestrrat.bsky.social](https://bsky.app/profile/lestrrat.bsky.social).
