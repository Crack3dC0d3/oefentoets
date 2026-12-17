"""Controleert de vragenbank en deelt ontbrekende id's uit.

    python3 controleer.py            alleen controleren
    python3 controleer.py --nummer   eerst vragen zonder id een id geven
"""
import json
import sys
from pathlib import Path

from app import QUESTIONS_DIR, load_config
from toets import bank


def assign_ids(questions_dir: Path) -> int:
    """Geef elke vraag zonder id het eerstvolgende nummer van zijn vak."""
    assigned = 0
    for meta_file in sorted(questions_dir.glob("*/vak.json")):
        code = json.loads(meta_file.read_text(encoding="utf-8"))["code"]
        files = [file for file in sorted(meta_file.parent.glob("*.json")) if file.name != "vak.json"]
        contents = {file: json.loads(file.read_text(encoding="utf-8")) for file in files}
        highest = 0
        for questions in contents.values():
            for question in questions:
                if question.get("id", "").startswith(code + "-"):
                    highest = max(highest, int(question["id"].split("-")[-1]))
        for file, questions in contents.items():
            changed = False
            for position, question in enumerate(questions):
                if not question.get("id"):
                    highest += 1
                    questions[position] = {"id": f"{code}-{highest:03d}", **question}
                    assigned += 1
                    changed = True
            if changed:
                file.write_text(json.dumps(questions, ensure_ascii=False, indent=2) + "\n",
                                encoding="utf-8")
    return assigned


def main():
    """Draai de controle en druk een samenvatting per vak af."""
    if "--nummer" in sys.argv:
        print(f"{assign_ids(QUESTIONS_DIR)} vragen kregen een id.")
    subjects = bank.load_bank(QUESTIONS_DIR)
    for subject in subjects:
        with_image = sum(1 for question in subject["vragen"] if question.get("beeld"))
        print(f"{subject['naam']}: {len(subject['vragen'])} vragen in de pool, "
              f"{subject['aantal']} per toets, {with_image} met beeld")
    problems = bank.validate(subjects, Path(load_config()["vault"]))
    for problem in problems:
        print(" -", problem)
    print("Geen problemen gevonden." if not problems else f"{len(problems)} probleem/problemen.")
    sys.exit(1 if problems else 0)


if __name__ == "__main__":
    main()
