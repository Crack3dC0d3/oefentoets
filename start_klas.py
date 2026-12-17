"""Start de oefentoets voor iemand zonder Obsidian-vault (de gedeelde versie).

Resultaten komen in de map `Mijn resultaten` naast de app in plaats van in een vault.
`bouw_klasversie.py` zet dit bestand in het pakket voor Windows.
"""
import mimetypes
import os
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "Mijn resultaten"
DATA.mkdir(exist_ok=True)
os.environ["OEFENTOETS_VAULT"] = str(DATA)
os.environ["OEFENTOETS_KLAS"] = "1"
# Windows haalt bestandstypen uit het register; daar staat .js soms verkeerd in
mimetypes.add_type("text/javascript", ".js")
mimetypes.add_type("text/css", ".css")

import app_hboi  # noqa: E402  (pas importeren nadat de omgeving is gezet)

if __name__ == "__main__":
    app_hboi.main()
