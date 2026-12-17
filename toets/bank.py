"""Laadt en controleert de vragenbank uit de map vragen/."""
import json
from pathlib import Path

REQUIRED = ("id", "les", "kennis", "vraag", "opties", "uitleg")
POOL_FACTOR = 4  # de pool moet minstens zo vaak de toetsgrootte bevatten


def load_bank(questions_dir: Path) -> list[dict]:
    """Lees elk vak (een submap met vak.json) en al zijn vraagbestanden."""
    subjects = []
    for meta_file in sorted(questions_dir.glob("*/vak.json")):
        subject = json.loads(meta_file.read_text(encoding="utf-8"))
        subject["map"] = meta_file.parent
        subject["vragen"] = []
        for file in sorted(meta_file.parent.glob("*.json")):
            if file.name == "vak.json":
                continue
            for question in json.loads(file.read_text(encoding="utf-8")):
                question["vak"] = subject["code"]
                question["bestand"] = file.name
                subject["vragen"].append(question)
        subjects.append(subject)
    subjects.sort(key=lambda subject: subject.get("volgorde", 99))
    return subjects


def index_questions(subjects: list[dict]) -> dict[str, dict]:
    """Geef een dictionary terug waarmee je een vraag op id opzoekt."""
    index = {}
    for subject in subjects:
        for question in subject["vragen"]:
            if "id" in question:
                index[question["id"]] = question
    return index


def vault_note_names(vault: Path) -> set[str]:
    """Verzamel de namen (zonder .md) van alle notities in de vault."""
    return {path.stem for path in vault.rglob("*.md")}


def normalise(text: str) -> str:
    """Maak een vraagtekst vergelijkbaar: kleine letters, alleen letters en cijfers."""
    return "".join(char for char in text.lower() if char.isalnum())


def validate(subjects: list[dict], vault: Path) -> list[str]:
    """Controleer de bank tegen de criteria en geef de gevonden problemen terug."""
    problems = []
    notes = vault_note_names(vault) if vault.is_dir() else None
    if notes is None:
        problems.append(f"Vault niet gevonden: {vault}")
    seen_ids = {}
    seen_texts = {}
    for subject in subjects:
        code = subject["code"]
        pool = len(subject["vragen"])
        wanted = subject["aantal"] * POOL_FACTOR
        if pool < wanted:
            problems.append(f"[{code}] pool is {pool}, moet minstens {wanted} zijn "
                            f"({POOL_FACTOR} x {subject['aantal']})")
        for question in subject["vragen"]:
            label = f"[{code}] {question.get('id', '(geen id)')} in {question['bestand']}"
            for field in REQUIRED:
                if not question.get(field):
                    problems.append(f"{label}: veld '{field}' ontbreekt of is leeg")
            question_id = question.get("id")
            if question_id:
                if not question_id.startswith(code + "-"):
                    problems.append(f"{label}: id begint niet met '{code}-'")
                if question_id in seen_ids:
                    problems.append(f"{label}: id komt ook voor in {seen_ids[question_id]}")
                seen_ids[question_id] = question["bestand"]
            options = question.get("opties", [])
            if len(options) != 4:
                problems.append(f"{label}: {len(options)} opties in plaats van 4")
            if len(set(options)) != len(options):
                problems.append(f"{label}: dubbele optie")
            text = normalise(question.get("vraag", "") + (question.get("code") or "")
                             + (question.get("beeld") or ""))
            if text in seen_texts:
                problems.append(f"{label}: zelfde vraagstelling als {seen_texts[text]}")
            seen_texts[text] = question_id
            if notes is not None:
                for note in question.get("kennis", []):
                    if note not in notes:
                        problems.append(f"{label}: kennisnotitie '{note}' bestaat niet")
            image = question.get("beeld")
            if image and not (subject["map"] / "beeld" / image).is_file():
                problems.append(f"{label}: beeld '{image}' ontbreekt")
    return problems
