"""Controleert de vragenbank voor de HBO-i-versie en toont de verdeling per beroepstaak.

    python3 controleer_hboi.py
"""
import sys
from pathlib import Path

from app import QUESTIONS_DIR, load_config
from toets import bank, hboi


def main():
    """Druk de matrix laag x activiteit af en meld vragen zonder geldige activiteit."""
    subjects = bank.load_bank(QUESTIONS_DIR)
    matrix = hboi.profile(subjects, {})
    print(f"{'Vragen in de pool':<22}" + "".join(f"{activity:>18}" for activity in hboi.ACTIVITIES))
    for subject in subjects:
        cells = matrix[subject["code"]]
        print(f"{subject['naam']:<22}" + "".join(f"{cells[activity]['pool']:>18}"
                                                 for activity in hboi.ACTIVITIES))
    for subject in subjects:
        for activity in hboi.ACTIVITIES:
            pool = matrix[subject["code"]][activity]["pool"]
            if pool < hboi.MIN_SEEN:
                print(f"Let op: {subject['naam']} · {activity} heeft {pool} vraag/vragen; "
                      "die cel zegt in het profiel weinig.")
    problems = bank.validate(subjects, Path(load_config()["vault"])) + hboi.validate(subjects)
    for problem in problems:
        print(" -", problem)
    print("Geen problemen gevonden." if not problems else f"{len(problems)} probleem/problemen.")
    sys.exit(1 if problems else 0)


if __name__ == "__main__":
    main()
