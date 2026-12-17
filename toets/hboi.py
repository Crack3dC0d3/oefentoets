"""Beoordeelt toetsen volgens het HBO-i-model: architectuurlaag x activiteit.

De architectuurlaag is het vak. De activiteit staat per vraag in het veld `activiteit`.
Deze module telt per cel van die matrix hoe het ging, in één toets en over alle
opgeslagen toetsen, en schrijft dat als sectie en als notitie naar de vault.
"""
import json
import random
from datetime import datetime
from pathlib import Path

from toets import notities, selectie

ACTIVITIES = ["Analyseren", "Adviseren", "Ontwerpen", "Realiseren", "Manage & control"]
EMPTY_LAYERS = ["Hardware interfacing"]  # laag uit het model waar de bank geen vragen voor heeft
PROFILE_NAME = "Beroepstakenprofiel"
MIN_SEEN = 3        # onder dit aantal vragen zegt een percentage te weinig
PASS, GOOD = 55, 80  # grenzen voor rood / oranje / groen

# Wat de beroepstaak op niveau 1 inhoudt, kort en in eigen woorden (bron: HBO-i 2024).
TASKS = {
    "gi": {
        "Analyseren": "Behoeften van opdrachtgever en eindgebruiker in kaart brengen.",
        "Adviseren": "Adviseren over interactie op basis van behoeften of een bruikbaarheidsanalyse.",
        "Ontwerpen": "Een interactieontwerp en een test maken met een prototypingtechniek.",
        "Realiseren": "Een interactief product bouwen en testen met gebruikers.",
        "Manage & control": "Beslissingen en inzichten vastleggen in een iteratief proces.",
    },
    "org": {
        "Analyseren": "Een organisatie, proces en gegevensstromen analyseren; knelpunten vinden.",
        "Adviseren": "Adviseren over verbeteringen in organisatie, processen en data.",
        "Ontwerpen": "Een proces of gegevensstroom modelleren; implementatieplan.",
        "Realiseren": "Werkinstructies, rollen en procedures opstellen en toetsen.",
        "Manage & control": "Procesdocumentatie onderhouden; processen meten en bewaken.",
    },
    "infra": {
        "Analyseren": "Een infrastructuur doorgronden en toetsen aan kwaliteitseisen.",
        "Adviseren": "Aanbevelingen doen over opzet of aanpassing van een infrastructuur.",
        "Ontwerpen": "Specificaties opstellen: functioneel en technisch ontwerp, adresplan.",
        "Realiseren": "Een infrastructuur inrichten, configureren en testen.",
        "Manage & control": "Beheerprocessen en werkprocedures opzetten en documenteren.",
    },
    "sw": {
        "Analyseren": "Eisen verzamelen en valideren; een bestaand systeem analyseren.",
        "Adviseren": "Aanbevelingen doen over requirements op grond van onderzoek.",
        "Ontwerpen": "Een softwaresysteem en database ontwerpen met modelleertechnieken.",
        "Realiseren": "Gestructureerd bouwen, testen en beschikbaar stellen van software.",
        "Manage & control": "Versiebeheer en werkwijze inrichten voor ontwikkelen in een team.",
    },
}


def validate(subjects: list[dict]) -> list[str]:
    """Geef een melding voor elke vraag zonder geldige activiteit."""
    problems = []
    for subject in subjects:
        for question in subject["vragen"]:
            if question.get("activiteit") not in ACTIVITIES:
                problems.append(f"{question.get('id', '?')} ({question['bestand']}): "
                                f"activiteit ontbreekt of is ongeldig: {question.get('activiteit')!r}")
    return problems


def filter_activities(questions: list[dict], activities: list[str] | None) -> list[dict]:
    """Houd alleen de vragen van de gekozen activiteiten over; None of leeg betekent alles."""
    if not activities:
        return questions[:]
    return [question for question in questions if question.get("activiteit") in activities]


def spread(count: int, sizes: dict[str, int]) -> dict[str, int]:
    """Verdeel `count` zo gelijk mogelijk over de activiteiten, begrensd op hun pool."""
    quota = {activity: 0 for activity in sizes}
    left = min(count, sum(sizes.values()))
    while left > 0:
        for activity in quota:
            if left > 0 and quota[activity] < sizes[activity]:
                quota[activity] += 1
                left -= 1
    return quota


def proportional(count: int, weights: dict[str, int], sizes: dict[str, int]) -> dict[str, int]:
    """Verdeel `count` over de activiteiten naar verhouding van `weights`, begrensd op de pool.

    Afronden gaat met de grootste rest eerst; wat een te kleine pool niet kan leveren,
    schuift door naar de activiteiten die nog ruimte hebben.
    """
    count = min(count, sum(sizes.values()))
    total = sum(weights.get(activity, 0) for activity in sizes)
    if not total:
        return spread(count, sizes)
    exact = {activity: count * weights.get(activity, 0) / total for activity in sizes}
    quota = {activity: min(int(exact[activity]), sizes[activity]) for activity in sizes}
    order = sorted(sizes, key=lambda activity: exact[activity] - int(exact[activity]), reverse=True)
    left = count - sum(quota.values())
    while left > 0:
        for activity in order:
            if left > 0 and quota[activity] < sizes[activity]:
                quota[activity] += 1
                left -= 1
    return quota


def load_school(path: Path) -> dict[str, dict]:
    """Tel de uitslagen van school op per laag en activiteit; leeg als het bestand ontbreekt."""
    totals = {}
    if not path.is_file():
        return totals
    for test in json.loads(path.read_text(encoding="utf-8"))["metingen"]:
        for code, cells in test["lagen"].items():
            for activity, (good, asked) in cells.items():
                entry = totals.setdefault(code, {}).setdefault(activity, {"goed": 0, "totaal": 0})
                entry["goed"] += good
                entry["totaal"] += asked
    return totals


def pick(questions: list[dict], count: int, history: dict[str, dict], rng: random.Random,
         activities: list[str] | None = None, balanced: bool = False,
         weights: dict[str, int] | None = None) -> list[dict]:
    """Kies vragen voor één vak, eventueel beperkt tot of gespreid over activiteiten.

    De voorrangsregels zelf komen onveranderd uit `selectie.pick_questions`; deze functie
    bepaalt alleen uit welke deelpool er getrokken wordt.
    """
    pool = filter_activities(questions, activities)
    if not balanced and not weights:
        return selectie.pick_questions(pool, count, history, rng)
    groups = {}
    for question in pool:
        groups.setdefault(question["activiteit"], []).append(question)
    sizes = {activity: len(group) for activity, group in groups.items()}
    quota = proportional(count, weights, sizes) if weights else spread(count, sizes)
    picked = []
    for activity, group in groups.items():
        picked += selectie.pick_questions(group, quota[activity], history, rng)
    rng.shuffle(picked)
    return picked


def score_matrix(rows: list[dict]) -> dict[str, dict]:
    """Tel per laag en activiteit de goede antwoorden in één toets."""
    matrix = {}
    for row in rows:
        question = row["vraag"]
        entry = matrix.setdefault(question["vak"], {}).setdefault(
            question["activiteit"], {"goed": 0, "totaal": 0, "fout_ids": []})
        entry["totaal"] += 1
        if row["uitslag"] == "goed":
            entry["goed"] += 1
        else:
            entry["fout_ids"].append(question["id"])
    return matrix


def profile(subjects: list[dict], history: dict[str, dict]) -> dict[str, dict]:
    """Tel per laag en activiteit de stand over alle opgeslagen toetsen.

    `gezien` is het aantal verschillende vragen dat ooit gesteld is, `beheerst` het aantal
    daarvan dat de laatste keer goed ging. Een vraag die eerst fout en later goed ging, telt
    dus als beheerst: het profiel laat zien waar je nu staat, niet wat er ooit misging.
    """
    matrix = {}
    for subject in subjects:
        cells = {activity: {"pool": 0, "gezien": 0, "beheerst": 0} for activity in ACTIVITIES}
        for question in subject["vragen"]:
            entry = cells.get(question.get("activiteit"))
            if entry is None:
                continue
            entry["pool"] += 1
            past = history.get(question["id"])
            if past is not None:
                entry["gezien"] += 1
                entry["beheerst"] += 1 if past["last_good"] else 0
        matrix[subject["code"]] = cells
    return matrix


def weakest(matrix: dict[str, dict], subjects: list[dict], part: str, whole: str,
            minimum: int = MIN_SEEN) -> list[dict]:
    """Zet de cellen met fouten op volgorde, de zwakste eerst.

    `part` en `whole` zijn de sleutels van teller en noemer (`goed`/`totaal` voor één
    toets, `beheerst`/`gezien` voor het profiel). Cellen met minder dan `minimum`
    vragen komen achteraan: daar is het percentage nog toeval.
    """
    cells = []
    for subject in subjects:
        for activity in ACTIVITIES:
            entry = matrix.get(subject["code"], {}).get(activity)
            if not entry or entry[whole] == 0 or entry[part] == entry[whole]:
                continue
            cells.append({"vak": subject["code"], "laag": subject["naam"], "activiteit": activity,
                          "goed": entry[part], "totaal": entry[whole],
                          "percentage": notities.percentage(entry[part], entry[whole]),
                          "taak": TASKS.get(subject["code"], {}).get(activity, "")})
    cells.sort(key=lambda cell: (cell["totaal"] < minimum, cell["percentage"], -cell["totaal"]))
    return cells


def table(matrix: dict[str, dict], subjects: list[dict], part: str, whole: str) -> list[str]:
    """Bouw de Markdown-tabel laag x activiteit."""
    out = ["| Architectuurlaag | " + " | ".join(ACTIVITIES) + " |",
           "|---|" + "---|" * len(ACTIVITIES)]
    for subject in subjects:
        cells = []
        for activity in ACTIVITIES:
            entry = matrix.get(subject["code"], {}).get(activity)
            if not entry or entry[whole] == 0:
                cells.append("–")
            else:
                cells.append(f"{entry[part]}/{entry[whole]} "
                             f"({notities.percentage(entry[part], entry[whole])}%)")
        out.append(f"| {subject['naam']} | " + " | ".join(cells) + " |")
    return out


def render_section(rows: list[dict], subjects: list[dict]) -> str:
    """Bouw de sectie *Score per beroepstaak* voor één resultaatnotitie."""
    matrix = score_matrix(rows)
    out = ["## Score per beroepstaak", "",
           "Goed/gevraagd per architectuurlaag en activiteit (HBO-i). Overzicht over alle "
           f"toetsen: [[{PROFILE_NAME}]]", ""]
    asked = [subject for subject in subjects if subject["code"] in matrix]
    out += table(matrix, asked, "goed", "totaal")
    weak = weakest(matrix, asked, "goed", "totaal", minimum=1)
    if weak:
        out += ["", "Waar het misging, de zwakste beroepstaak eerst:", ""]
        for cell in weak:
            ids = ", ".join(f"`{question_id}`"
                            for question_id in matrix[cell["vak"]][cell["activiteit"]]["fout_ids"])
            out.append(f"- **{cell['laag']} · {cell['activiteit']}** — "
                       f"{cell['totaal'] - cell['goed']} van {cell['totaal']} fout: {ids}")
    return "\n".join(out) + "\n"


def render_result(rows: list[dict], subjects: list[dict], moment: datetime, minutes: int) -> str:
    """Bouw de gewone resultaatnotitie en voeg de sectie per beroepstaak toe."""
    text = notities.render_result(rows, subjects, moment, minutes)
    marker = "## Meer aandacht nodig"
    return text.replace(marker, render_section(rows, subjects) + "\n" + marker, 1)


def render_profile(subjects: list[dict], history: dict[str, dict], moment: datetime,
                   school: dict[str, dict] | None = None) -> str:
    """Bouw de notitie met het profiel over alle opgeslagen toetsen."""
    matrix = profile(subjects, history)
    out = [
        "---",
        "type: toetsoverzicht",
        f"datum: {moment:%Y-%m-%d}",
        "tags: [oefentoets]",
        "related:",
        '  - "[[Aandachtspunten]]"',
        "---",
        f"# {PROFILE_NAME}",
        "",
        "> [!info] Gegenereerd door de oefentoets-app (HBO-i-versie)",
        f"> Bijgewerkt op {moment:%Y-%m-%d %H:%M}, opgeteld over alle notities in `Resultaten/`. "
        "Dit bestand wordt na elke toets overschreven.",
        "",
        "Per cel: vragen die de laatste keer goed gingen / verschillende vragen die gesteld zijn.",
        "",
    ]
    out += table(matrix, subjects, "beheerst", "gezien")
    out += ["", "## Zwakste beroepstaken", ""]
    weak = weakest(matrix, subjects, "beheerst", "gezien")
    if weak:
        out += ["| Beroepstaak | Beheerst | Gezien | % | Wat het inhoudt |", "|---|---|---|---|---|"]
        for cell in weak:
            out.append(f"| {cell['laag']} · {cell['activiteit']} | {cell['goed']} | {cell['totaal']} | "
                       f"{cell['percentage']}% | {cell['taak']} |")
    else:
        out.append("Nog geen fouten, of nog geen toetsen gemaakt.")
    out += ["", "## Dekking van de vragenbank", "",
            "Vragen die al eens gesteld zijn / vragen in de pool.", ""]
    out += table(matrix, subjects, "gezien", "pool")
    if school:
        out += ["", "## Uitslag op school", "",
                "Goed/gevraagd in de kennismetingen, opgeteld (bron: `school.json` in de repo).", ""]
        out += table(school, [subject for subject in subjects if subject["code"] in school],
                     "goed", "totaal")
    out += ["", "> [!warning] De indeling in activiteiten is niet van school",
            "> Elke vraag is door AI aan één activiteit gekoppeld op basis van de HBO-i "
            "domeinbeschrijving. De opleiding kan vragen anders indelen. Per kennisnotitie "
            "kijken blijft dus nodig: [[Aandachtspunten]]."]
    return "\n".join(out) + "\n"


def save_result(rows: list[dict], subjects: list[dict], index: dict[str, dict],
                results_dir: Path, attention_file: Path, moment: datetime,
                minutes: int, school: dict[str, dict] | None = None) -> tuple[Path, Path]:
    """Schrijf de resultaatnotitie en werk Aandachtspunten en het profiel bij.

    De resultaatnotitie heeft dezelfde naam en dezelfde tabel *Alle vragen* als die van de
    gewone app, zodat beide versies dezelfde geschiedenis lezen.
    """
    results_dir.mkdir(parents=True, exist_ok=True)
    note = results_dir / f"Toetsresultaat {moment:%Y-%m-%d %H%M}.md"
    number = 2
    while note.exists():
        note = results_dir / f"Toetsresultaat {moment:%Y-%m-%d %H%M} ({number}).md"
        number += 1
    note.write_text(render_result(rows, subjects, moment, minutes), encoding="utf-8")
    history = notities.parse_history(results_dir)
    attention_file.write_text(notities.render_attention(history, index, moment), encoding="utf-8")
    profile_file = attention_file.parent / f"{PROFILE_NAME}.md"
    profile_file.write_text(render_profile(subjects, history, moment, school), encoding="utf-8")
    return note, profile_file
