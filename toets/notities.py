"""Schrijft toetsresultaten als notities in de vault en leest ze weer terug."""
import re
from datetime import datetime
from pathlib import Path

ROW = re.compile(r"^\| `([a-z0-9-]+)` \| (goed|fout|open) \|")


def parse_history(results_dir: Path) -> dict[str, dict]:
    """Lees alle resultaatnotities en tel per vraag-id hoe het ging.

    De notities worden op naam gelezen; die begint met datum en tijd, dus de laatste
    notitie waarin een vraag voorkomt bepaalt `last_asked` en `last_good`.
    """
    history = {}
    if not results_dir.is_dir():
        return history
    for note in sorted(results_dir.glob("*.md")):
        for line in note.read_text(encoding="utf-8").splitlines():
            match = ROW.match(line)
            if not match:
                continue
            entry = history.setdefault(match[1], {"asked": 0, "wrong": 0, "last_wrong": None,
                                                  "last_asked": "", "last_good": True})
            entry["asked"] += 1
            entry["last_asked"] = note.stem
            entry["last_good"] = match[2] == "goed"
            if match[2] != "goed":
                entry["wrong"] += 1
                entry["last_wrong"] = note.stem
    return history


def grade(answers: list[dict], index: dict[str, dict]) -> list[dict]:
    """Zet de ingestuurde antwoorden om in rijen met vraag, keuze en uitslag."""
    rows = []
    for answer in answers:
        question = index.get(answer.get("id"))
        if question is None:
            continue
        chosen = answer.get("gekozen")
        correct = question["opties"][0]
        if chosen is None:
            outcome = "open"
        elif chosen == correct:
            outcome = "goed"
        else:
            outcome = "fout"
        rows.append({"vraag": question, "gekozen": chosen, "uitslag": outcome})
    return rows


def attention(rows: list[dict]) -> list[dict]:
    """Tel per kennisnotitie de fouten in deze toets; de zwakste notitie eerst."""
    notes = {}
    for row in rows:
        for name in row["vraag"]["kennis"]:
            entry = notes.setdefault(name, {"notitie": name, "gevraagd": 0, "fout": 0})
            entry["gevraagd"] += 1
            if row["uitslag"] != "goed":
                entry["fout"] += 1
    weak = [entry for entry in notes.values() if entry["fout"] > 0]
    weak.sort(key=lambda entry: (-entry["fout"] / entry["gevraagd"], -entry["fout"], entry["notitie"]))
    return weak


def per_subject(rows: list[dict], subjects: list[dict]) -> list[dict]:
    """Geef per vak het aantal goede antwoorden en het aantal vragen."""
    totals = []
    for subject in subjects:
        own = [row for row in rows if row["vraag"]["vak"] == subject["code"]]
        if own:
            good = sum(1 for row in own if row["uitslag"] == "goed")
            totals.append({"naam": subject["naam"], "goed": good, "totaal": len(own)})
    return totals


def percentage(part: int, whole: int) -> int:
    """Rond een deel van een geheel af op hele procenten."""
    return int(100 * part / whole + 0.5) if whole else 0


def cell(text: str) -> str:
    """Maak tekst veilig voor een tabelcel in Markdown."""
    return text.replace("|", "\\|").replace("\n", " ")


def links(names: list[str]) -> str:
    """Zet namen van kennisnotities om in wikilinks."""
    return " · ".join(f"[[{name}]]" for name in names)


def render_result(rows: list[dict], subjects: list[dict], moment: datetime,
                  minutes: int) -> str:
    """Bouw de Markdown van één resultaatnotitie."""
    good = sum(1 for row in rows if row["uitslag"] == "goed")
    total = len(rows)
    totals = per_subject(rows, subjects)
    out = [
        "---",
        "type: toetsresultaat",
        f"datum: {moment:%Y-%m-%d}",
        f'tijd: "{moment:%H:%M}"',
        f"score: {good}",
        f"totaal: {total}",
        f"percentage: {percentage(good, total)}",
        "vakken: [" + ", ".join(item["naam"] for item in totals) + "]",
        "tags: [oefentoets, toetsresultaat]",
        "related:",
        '  - "[[Aandachtspunten]]"',
        "---",
        f"# Toetsresultaat {moment:%Y-%m-%d %H:%M}",
        "",
        f"**{good} van {total} goed ({percentage(good, total)}%)** · duur {minutes} min · "
        "overzicht over alle toetsen: [[Aandachtspunten]]",
        "",
        "## Score per vak",
        "",
        "| Vak | Goed | Vragen | % |",
        "|---|---|---|---|",
    ]
    for item in totals:
        out.append(f"| {item['naam']} | {item['goed']} | {item['totaal']} | "
                   f"{percentage(item['goed'], item['totaal'])}% |")
    out += ["", "## Meer aandacht nodig", ""]
    weak = attention(rows)
    if weak:
        out += ["Kennisnotities waar het in deze toets misging, de zwakste eerst.", "",
                "| Kennisnotitie | Fout | Gevraagd |", "|---|---|---|"]
        for entry in weak:
            out.append(f"| [[{entry['notitie']}]] | {entry['fout']} | {entry['gevraagd']} |")
    else:
        out.append("Geen fouten in deze toets.")
    wrong = [row for row in rows if row["uitslag"] != "goed"]
    if wrong:
        out += ["", "## Fout of niet beantwoord", ""]
        for row in wrong:
            question = row["vraag"]
            out += [
                f"### `{question['id']}` · {question.get('bron', '')}",
                "",
                f"**{question['vraag']}**",
                "",
            ]
            if question.get("code"):
                out += ["```", question["code"], "```", ""]
            out += [
                f"- Jouw antwoord: {row['gekozen'] if row['gekozen'] is not None else '(niet beantwoord)'}",
                f"- Juist: {question['opties'][0]}",
                f"- Uitleg: {question['uitleg']}",
                f"- Kennis: {links(question['kennis'])}",
                "",
            ]
    out += ["", "## Alle vragen", "",
            "De app leest deze tabel terug om te weten welke vragen al gesteld zijn. "
            "Pas hem niet met de hand aan.", "",
            "| Vraag | Uitslag | Kennisnotitie |", "|---|---|---|"]
    for row in rows:
        question = row["vraag"]
        out.append(f"| `{question['id']}` | {row['uitslag']} | {cell(links(question['kennis']))} |")
    return "\n".join(out) + "\n"


def render_attention(history: dict[str, dict], index: dict[str, dict], moment: datetime) -> str:
    """Bouw het overzicht per kennisnotitie over alle opgeslagen toetsen."""
    notes = {}
    for question_id, entry in history.items():
        question = index.get(question_id)
        if question is None:
            continue
        for name in question["kennis"]:
            total = notes.setdefault(name, {"asked": 0, "wrong": 0, "last_wrong": None})
            total["asked"] += entry["asked"]
            total["wrong"] += entry["wrong"]
            if entry["last_wrong"] and (total["last_wrong"] is None
                                         or entry["last_wrong"] > total["last_wrong"]):
                total["last_wrong"] = entry["last_wrong"]
    ordered = sorted(notes.items(),
                     key=lambda item: (-item[1]["wrong"] / item[1]["asked"], -item[1]["wrong"], item[0]))
    out = [
        "---",
        "type: toetsoverzicht",
        f"datum: {moment:%Y-%m-%d}",
        "tags: [oefentoets]",
        "---",
        "# Aandachtspunten",
        "",
        "> [!info] Gegenereerd door de oefentoets-app",
        f"> Bijgewerkt op {moment:%Y-%m-%d %H:%M}, opgeteld over alle notities in `Resultaten/`. "
        "Dit bestand wordt na elke toets overschreven.",
        "",
        "| Kennisnotitie | Fout | Gevraagd | % goed | Laatst fout in |",
        "|---|---|---|---|---|",
    ]
    for name, total in ordered:
        last = f"[[{total['last_wrong']}]]" if total["last_wrong"] else ""
        out.append(f"| [[{name}]] | {total['wrong']} | {total['asked']} | "
                   f"{percentage(total['asked'] - total['wrong'], total['asked'])}% | {last} |")
    return "\n".join(out) + "\n"


def save_result(rows: list[dict], subjects: list[dict], index: dict[str, dict],
                results_dir: Path, attention_file: Path, moment: datetime,
                minutes: int) -> Path:
    """Schrijf de resultaatnotitie en werk het overzicht Aandachtspunten bij."""
    results_dir.mkdir(parents=True, exist_ok=True)
    note = results_dir / f"Toetsresultaat {moment:%Y-%m-%d %H%M}.md"
    number = 2
    while note.exists():
        note = results_dir / f"Toetsresultaat {moment:%Y-%m-%d %H%M} ({number}).md"
        number += 1
    note.write_text(render_result(rows, subjects, moment, minutes), encoding="utf-8")
    history = parse_history(results_dir)
    attention_file.write_text(render_attention(history, index, moment), encoding="utf-8")
    return note
