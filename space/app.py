"""The Hugging Face Space's entry point: the web chat, reachable by the Space's proxy.

The Space runs `python app.py` from its root, where `homerag deploy-files` put the package's
source under `src/` (the project itself is not pip-installed: requirements.txt holds only its
dependencies). The chat's settings come from the Space's secrets (ADR 0014): the API key and
the HOMERAG_* limits, with HOMERAG_TRUSTED_PROXIES=1 for the Space's proxy.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "src"))

from homerag.interfaces.cli import app

if __name__ == "__main__":
    app(["chat", "--host", "0.0.0.0"])
