"""Oefentoets-app met beoordeling volgens het HBO-i-model (laag x activiteit).

Start met `python3 app_hboi.py`. Draait naast de gewone app (`app.py`) op een eigen poort
en hergebruikt diens vragenbank, selectie en resultaatnotities. Beide versies lezen en
schrijven dezelfde map Resultaten, dus de geschiedenis is gedeeld.
"""
import json
import os
import random
import sys
import webbrowser
from datetime import datetime
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlparse

import app
from toets import bank, hboi, notities

STATIC_DIR = app.ROOT / "static_hboi"
DEFAULT_PORT = 8771
SCHOOL_FILE = app.ROOT / "school.json"
SHARED = bool(os.environ.get("OEFENTOETS_KLAS"))  # gedeelde versie: geen Obsidian-vault


def chosen_activities(payload: dict) -> list[str]:
    """Lees de gekozen activiteiten uit het verzoek; onbekende namen vallen weg."""
    wanted = payload.get("activiteiten") or []
    return [activity for activity in hboi.ACTIVITIES if activity in wanted]


def draw_test(subjects: list[dict], payload: dict, history: dict[str, dict],
              rng: random.Random) -> list[dict]:
    """Trek een toets, eventueel beperkt tot of gespreid over activiteiten."""
    activities = chosen_activities(payload)
    mode = payload.get("verdeling") or ("gelijk" if payload.get("gelijk") else "pool")
    school = hboi.load_school(SCHOOL_FILE) if mode == "school" else {}
    narrowed = [{**subject, "vragen": hboi.filter_activities(subject["vragen"], activities)}
                for subject in subjects]
    counts = app.requested_counts(payload, narrowed)
    picked = []
    for subject in narrowed:
        if subject["code"] in counts:
            weights = {activity: cell["totaal"]
                       for activity, cell in school.get(subject["code"], {}).items()}
            questions = hboi.pick(subject["vragen"], counts[subject["code"]], history, rng,
                                  balanced=mode == "gelijk", weights=weights)
            picked.append({**subject, "vragen": questions})
    # app.draw_test krijgt precies de gekozen vragen en hoeft alleen nog te husselen
    drawn = app.draw_test(picked, {subject["code"]: len(subject["vragen"]) for subject in picked},
                          history, rng)
    index = bank.index_questions(subjects)
    for question in drawn:
        question["activiteit"] = index[question["id"]]["activiteit"]
    return drawn


class Handler(app.Handler):
    """Zelfde routes als de gewone app, met de matrix laag x activiteit erbij."""

    def do_GET(self):
        path = unquote(urlparse(self.path).path)
        if path == "/":
            self.send_file(STATIC_DIR, "index.html")
        elif path.startswith("/static/"):
            self.send_file(STATIC_DIR, path[len("/static/"):])
        elif path == "/api/vakken":
            vault, results_dir, attention_file = self.paths()
            subjects = bank.load_bank(app.QUESTIONS_DIR)
            history = notities.parse_history(results_dir)
            matrix = hboi.profile(subjects, history)
            self.send_json({
                "vakken": app.subject_overview(subjects, history),
                "activiteiten": hboi.ACTIVITIES, "lege_lagen": hboi.EMPTY_LAYERS,
                "matrix": matrix, "taken": hboi.TASKS, "school": hboi.load_school(SCHOOL_FILE),
                "zwak": hboi.weakest(matrix, subjects, "beheerst", "gezien")[:4],
                "grenzen": {"voldoende": hboi.PASS, "goed": hboi.GOOD, "minimum": hboi.MIN_SEEN},
                "vault_ok": vault.is_dir(), "resultaten": str(results_dir), "klas": SHARED,
            })
        else:
            super().do_GET()

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        try:
            payload = json.loads(self.rfile.read(length) or b"{}")
        except json.JSONDecodeError:
            self.send_json({"fout": "Ongeldige JSON"}, 400)
            return
        vault, results_dir, attention_file = self.paths()
        subjects = bank.load_bank(app.QUESTIONS_DIR)
        if self.path == "/api/toets":
            history = notities.parse_history(results_dir)
            drawn = draw_test(subjects, payload, history, random.Random())
            if not drawn:
                self.send_json({"fout": "Deze keuze levert geen vragen op"}, 400)
                return
            self.send_json({"vragen": drawn})
        elif self.path == "/api/resultaat":
            if not vault.is_dir():
                self.send_json({"fout": f"Vault niet gevonden: {vault}"}, 500)
                return
            index = bank.index_questions(subjects)
            rows = notities.grade(payload.get("antwoorden", []), index)
            if not rows:
                self.send_json({"fout": "Geen antwoorden ontvangen"}, 400)
                return
            note, profile_file = hboi.save_result(rows, subjects, index, results_dir, attention_file,
                                                  datetime.now(), int(payload.get("minuten", 0)),
                                                  hboi.load_school(SCHOOL_FILE))
            note_paths = {path.stem: path for path in vault.rglob("*.md")}
            weak = notities.attention(rows)
            for entry in weak:
                if entry["notitie"] in note_paths:
                    entry["url"] = app.obsidian_url(note_paths[entry["notitie"]])
            matrix = hboi.score_matrix(rows)
            self.send_json({
                "goed": sum(1 for row in rows if row["uitslag"] == "goed"), "totaal": len(rows),
                "per_vak": notities.per_subject(rows, subjects), "aandacht": weak,
                "vakken": [{"code": subject["code"], "naam": subject["naam"]}
                           for subject in subjects if subject["code"] in matrix],
                "activiteiten": hboi.ACTIVITIES, "matrix": matrix, "taken": hboi.TASKS,
                "zwak": hboi.weakest(matrix, subjects, "goed", "totaal", minimum=1),
                "grenzen": {"voldoende": hboi.PASS, "goed": hboi.GOOD, "minimum": hboi.MIN_SEEN},
                "notitie": note.stem, "url": app.obsidian_url(note),
                "overzicht_url": app.obsidian_url(attention_file),
                "profiel_url": app.obsidian_url(profile_file),
                "klas": SHARED, "map": str(results_dir.parent),
            })
        else:
            self.send_error(404)


def main():
    """Controleer de bank, start de server en open de browser."""
    config = app.load_config()
    Handler.config = config
    subjects = bank.load_bank(app.QUESTIONS_DIR)
    problems = hboi.validate(subjects)
    if not SHARED:  # zonder vault bestaan de kennisnotities niet; die controle slaat dan nergens op
        problems += bank.validate(subjects, Path(config["vault"]))
    if problems:
        print(f"Let op: {len(problems)} probleem/problemen in de vragenbank. "
              "Draai `python3 controleer_hboi.py` voor de lijst.")
    port = int(os.environ.get("PORT", config.get("poort_hboi", DEFAULT_PORT)))
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    url = f"http://127.0.0.1:{port}/"
    print(f"Oefentoets (HBO-i) draait op {url} (stoppen met Ctrl+C)")
    if "--geen-browser" not in sys.argv:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nGestopt.")


if __name__ == "__main__":
    main()
