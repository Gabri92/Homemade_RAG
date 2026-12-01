"""The Hugging Face Space's entry point: the web chat, reachable by the Space's proxy.

The Space runs `python app.py` from its root, where `homerag deploy-files` put the package's
source under `src/` (the project itself is not pip-installed: requirements.txt holds only its
dependencies). The chat's settings come from the Space's secrets (ADR 0014): the API key and
the HOMERAG_* limits, with HOMERAG_TRUSTED_PROXIES=1 for the Space's proxy.

The Space runs on ZeroGPU, which stops an app that declares no `@spaces.GPU` function. The chat
never needs the GPU (bge-m3 embeds the question on the CPU, the API answers), so it declares one
that is never called: no visitor's GPU quota is spent (ADR 0014, update).
"""

import os
import sys
from pathlib import Path

try:
    import spaces  # installed by the Space's build on ZeroGPU only
except ImportError:  # anywhere else: nothing to declare
    spaces = None

sys.path.insert(0, str(Path(__file__).parent / "src"))

from homerag.interfaces.cli import app

if spaces is not None:

    @spaces.GPU  # type: ignore[untyped-decorator]
    def _never_called() -> None:
        """Declared only so ZeroGPU starts the app; never called."""


# The privacy notice is the Space's README, section "Privacy"; Hugging Face sets SPACE_ID.
SPACE_ID = os.environ.get("SPACE_ID")
PRIVACY = (
    []
    if SPACE_ID is None
    else ["--privacy-url", f"https://huggingface.co/spaces/{SPACE_ID}/blob/main/README.md#privacy"]
)

if __name__ == "__main__":
    app(["chat", "--host", "0.0.0.0", *PRIVACY])
