"""Lokale oefentoets-app.

Start met `python3 app.py`. De app trekt een toets uit de vragenbank in vragen/,
laat hem in de browser maken en schrijft het resultaat als notitie in de vault.
"""
import json
import mimetypes
import os
import random
import sys
import webbrowser
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import quote, unquote, urlparse

from toets import bank, notities, selectie

ROOT = Path(__file__).parent
QUESTIONS_DIR = ROOT / "vragen"
STATIC_DIR = ROOT / "static"


def load_config() -> dict:
    """Lees config.json, of config.voorbeeld.json als die ontbreekt.

    OEFENTOETS_VAULT overschrijft het pad naar de vault.
    """
    path = ROOT / "config.json"
    if not path.is_file():
        path = ROOT / "config.voorbeeld.json"
    config = json.loads(path.read_text(encoding="utf-8"))
    if os.environ.get("OEFENTOETS_VAULT"):
        config["vault"] = os.environ["OEFENTOETS_VAULT"]
    return config


def obsidian_url(path: Path) -> str:
    """Maak een link die een bestand in Obsidian opent."""
    return "obsidian://open?path=" + quote(str(path), safe="")


def subject_overview(subjects: list[dict], history: dict[str, dict]) -> list[dict]:
    """Vat per vak samen hoe groot de pool is en hoeveel vragen nog nieuw zijn."""
    overview = []
    for subject in subjects:
        fresh = sum(1 for question in subject["vragen"] if question["id"] not in history)
        overview.append({"code": subject["code"], "naam": subject["naam"],
                         "aantal": subject["aantal"], "pool": len(subject["vragen"]),
                         "nieuw": fresh})
    return overview


def requested_counts(payload: dict, subjects: list[dict]) -> dict[str, int]:
    """Bepaal per vak hoeveel vragen gevraagd zijn, begrensd op de grootte van de pool."""
    wanted = payload.get("aantallen")
    if wanted is None:  # oude vorm: alleen een lijst met vakcodes
        wanted = {code: None for code in payload.get("vakken", [])}
    counts = {}
    for subject in subjects:
        if subject["code"] not in wanted:
            continue
        amount = wanted[subject["code"]]
        if amount is None:
            amount = subject["aantal"]
        try:
            amount = int(amount)
        except (TypeError, ValueError):
            amount = 0
        amount = max(0, min(amount, len(subject["vragen"])))
        if amount:
            counts[subject["code"]] = amount
    return counts


def draw_test(subjects: list[dict], counts: dict[str, int], history: dict[str, dict],
              rng: random.Random) -> list[dict]:
    """Trek voor elk gekozen vak het gevraagde aantal vragen en hussel de opties."""
    drawn = []
    for subject in subjects:
        if subject["code"] not in counts:
            continue
        for question in selectie.pick_questions(subject["vragen"], counts[subject["code"]], history, rng):
            options = question["opties"][:]
            rng.shuffle(options)
            image = question.get("beeld")
            drawn.append({
                "id": question["id"], "vak": subject["code"], "vaknaam": subject["naam"],
                "vraag": question["vraag"], "code": question.get("code"),
                "beeld": f"/beeld/{subject['code']}/{quote(image)}" if image else None,
                "opties": options, "juist": options.index(question["opties"][0]),
                "uitleg": question["uitleg"], "bron": question.get("bron", ""),
                "kennis": question["kennis"],
            })
    return drawn


class Handler(BaseHTTPRequestHandler):
    """Handelt de pagina, de beelden en de drie API-routes af."""

    config: dict = {}

    def log_message(self, format, *args):
        """Houd de terminal rustig: alleen fouten worden gelogd."""
        if args and str(args[1]).startswith(("4", "5")):
            super().log_message(format, *args)

    def paths(self) -> tuple[Path, Path, Path]:
        """Geef de vault, de resultatenmap en het bestand Aandachtspunten."""
        vault = Path(self.config["vault"])
        return vault, vault / self.config["resultaten"], vault / self.config["aandachtspunten"]

    def send_json(self, data, status: int = 200):
        """Stuur een Python-waarde terug als JSON."""
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def send_file(self, base: Path, relative: str):
        """Stuur een bestand uit `base`; paden buiten die map worden geweigerd."""
        target = (base / relative).resolve()
        if base.resolve() not in target.parents or not target.is_file():
            self.send_error(404)
            return
        body = target.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", mimetypes.guess_type(target.name)[0] or "application/octet-stream")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = unquote(urlparse(self.path).path)
        if path == "/":
            self.send_file(STATIC_DIR, "index.html")
        elif path.startswith("/static/"):
            self.send_file(STATIC_DIR, path[len("/static/"):])
        elif path.startswith("/beeld/"):
            code, _, name = path[len("/beeld/"):].partition("/")
            self.send_file(QUESTIONS_DIR, f"{code}/beeld/{name}")
        elif path == "/api/vakken":
            vault, results_dir, _ = self.paths()
            subjects = bank.load_bank(QUESTIONS_DIR)
            history = notities.parse_history(results_dir)
            self.send_json({"vakken": subject_overview(subjects, history),
                            "vault_ok": vault.is_dir(), "resultaten": str(results_dir)})
        else:
            self.send_error(404)

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        try:
            payload = json.loads(self.rfile.read(length) or b"{}")
        except json.JSONDecodeError:
            self.send_json({"fout": "Ongeldige JSON"}, 400)
            return
        vault, results_dir, attention_file = self.paths()
        subjects = bank.load_bank(QUESTIONS_DIR)
        if self.path == "/api/toets":
            history = notities.parse_history(results_dir)
            counts = requested_counts(payload, subjects)
            if not counts:
                self.send_json({"fout": "Kies bij minstens één vak een aantal groter dan 0"}, 400)
                return
            self.send_json({"vragen": draw_test(subjects, counts, history, random.Random())})
        elif self.path == "/api/resultaat":
            if not vault.is_dir():
                self.send_json({"fout": f"Vault niet gevonden: {vault}"}, 500)
                return
            index = bank.index_questions(subjects)
            rows = notities.grade(payload.get("antwoorden", []), index)
            if not rows:
                self.send_json({"fout": "Geen antwoorden ontvangen"}, 400)
                return
            note = notities.save_result(rows, subjects, index, results_dir, attention_file,
                                        datetime.now(), int(payload.get("minuten", 0)))
            good = sum(1 for row in rows if row["uitslag"] == "goed")
            note_paths = {path.stem: path for path in vault.rglob("*.md")}
            weak = notities.attention(rows)
            for entry in weak:
                if entry["notitie"] in note_paths:
                    entry["url"] = obsidian_url(note_paths[entry["notitie"]])
            self.send_json({
                "goed": good, "totaal": len(rows),
                "per_vak": notities.per_subject(rows, subjects), "aandacht": weak,
                "notitie": note.stem, "url": obsidian_url(note),
                "overzicht_url": obsidian_url(attention_file),
            })
        else:
            self.send_error(404)


def main():
    """Controleer de bank, start de server en open de browser."""
    config = load_config()
    Handler.config = config
    problems = bank.validate(bank.load_bank(QUESTIONS_DIR), Path(config["vault"]))
    if problems:
        print(f"Let op: {len(problems)} probleem/problemen in de vragenbank. "
              "Draai `python3 controleer.py` voor de lijst.")
    port = int(os.environ.get("PORT", config["poort"]))
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    url = f"http://127.0.0.1:{port}/"
    print(f"Oefentoets draait op {url} (stoppen met Ctrl+C)")
    if "--geen-browser" not in sys.argv:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nGestopt.")


if __name__ == "__main__":
    main()
