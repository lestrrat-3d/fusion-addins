from __future__ import annotations

import os

# Autodesk template flag read by addinkit.general_utils (console logging).
DEBUG = False

# Full commit ID of decad-gallery that this add-in was generated from. Set by the generator on every regeneration.
GALLERY_REVISION = "17e53a32806ed3e5398b2ea245c8b31944d8c288"

ADDIN_NAME = os.path.basename(os.path.dirname(__file__))
KIT_TRIAL_ADDIN_NAME = "Cube puzzle Kit Trial"
IS_KIT_TRIAL = ADDIN_NAME == KIT_TRIAL_ADDIN_NAME
COMPANY_NAME = "lestrrat3d"
CMD_ID = f"{COMPANY_NAME}_cubepuzzle_kit_trial" if IS_KIT_TRIAL else f"{COMPANY_NAME}_cubepuzzle_create"
CMD_NAME = KIT_TRIAL_ADDIN_NAME if IS_KIT_TRIAL else "Cube puzzle"
CMD_DESCRIPTION = "Builds a lower-layer sample of the decad-gallery Cube puzzle with the selected core."
WORKSPACE_ID = "FusionSolidEnvironment"
PANEL_ID = "SolidCreatePanel"
# Empty: the button goes at the end of the Create panel.
COMMAND_BESIDE_ID = ""
