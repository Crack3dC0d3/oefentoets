"""Tests voor de vragenbank, de selectie en de resultaatnotities."""
import random
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from app import QUESTIONS_DIR, draw_test, load_config, requested_counts  # noqa: E402
from toets import bank, notities, selectie  # noqa: E402


def test_bank_meets_criteria():
    """De echte vragenbank voldoet aan alle criteria."""
    subjects = bank.load_bank(QUESTIONS_DIR)
    assert bank.validate(subjects, Path(load_config()["vault"])) == []


def test_pick_returns_unique_questions_of_requested_size():
    """De selectie geeft het gevraagde aantal vragen, zonder dubbelen."""
    subject = bank.load_bank(QUESTIONS_DIR)[0]
    picked = selectie.pick_questions(subject["vragen"], subject["aantal"], {}, random.Random(1))
    ids = [question["id"] for question in picked]
    assert len(ids) == subject["aantal"]
    assert len(set(ids)) == len(ids)


def test_draw_keeps_correct_option_after_shuffle():
    """Na het husselen wijst `juist` nog steeds het goede antwoord aan."""
    subjects = bank.load_bank(QUESTIONS_DIR)
    index = bank.index_questions(subjects)
    for drawn in draw_test(subjects, {"gi": 20, "sw": 20, "org": 40}, {}, random.Random(2)):
        assert drawn["opties"][drawn["juist"]] == index[drawn["id"]]["opties"][0]


def test_result_note_round_trip(tmp_path):
    """Een opgeslagen resultaat wordt teruggelezen als geschiedenis."""
    subjects = bank.load_bank(QUESTIONS_DIR)
    index = bank.index_questions(subjects)
    questions = subjects[0]["vragen"][:3]
    answers = [
        {"id": questions[0]["id"], "gekozen": questions[0]["opties"][0]},
        {"id": questions[1]["id"], "gekozen": questions[1]["opties"][2]},
        {"id": questions[2]["id"], "gekozen": None},
    ]
    rows = notities.grade(answers, index)
    assert [row["uitslag"] for row in rows] == ["goed", "fout", "open"]
    results = tmp_path / "Resultaten"
    note = notities.save_result(rows, subjects, index, results, tmp_path / "Aandachtspunten.md",
                                datetime(2026, 11, 14, 14, 30), 12)
    text = note.read_text(encoding="utf-8")
    assert "**1 van 3 goed (33%)**" in text
    assert f"[[{questions[1]['kennis'][0]}]]" in text
    history = notities.parse_history(results)
    assert history[questions[0]["id"]] == {"asked": 1, "wrong": 0, "last_wrong": None,
                                           "last_asked": note.stem, "last_good": True}
    assert history[questions[1]["id"]]["wrong"] == 1
    assert history[questions[2]["id"]]["last_wrong"] == note.stem
    assert "| Kennisnotitie | Fout |" in (tmp_path / "Aandachtspunten.md").read_text(encoding="utf-8")


def test_second_result_same_minute_gets_own_file(tmp_path):
    """Twee toetsen in dezelfde minuut overschrijven elkaar niet."""
    subjects = bank.load_bank(QUESTIONS_DIR)
    index = bank.index_questions(subjects)
    question = subjects[0]["vragen"][0]
    rows = notities.grade([{"id": question["id"], "gekozen": question["opties"][0]}], index)
    moment = datetime(2026, 11, 14, 9, 0)
    first = notities.save_result(rows, subjects, index, tmp_path, tmp_path / "A.md", moment, 1)
    second = notities.save_result(rows, subjects, index, tmp_path, tmp_path / "A.md", moment, 1)
    assert first != second


def make_question(question_id, topic):
    """Maak een minimale vraag voor de selectietests."""
    return {"id": question_id, "kennis": [topic]}


def seen(note, good):
    """Maak een geschiedenisregel voor een vraag die één keer gesteld is."""
    return {"asked": 1, "wrong": 0 if good else 1, "last_asked": note, "last_good": good,
            "last_wrong": None if good else note}


def test_priority_order_of_selection():
    """De zes niveaus komen in de afgesproken volgorde aan de beurt."""
    questions = [
        make_question("t-1", "Knoster"),    # nooit gesteld, onderwerp eerder fout
        make_question("t-2", "Porter"),     # nooit gesteld
        make_question("t-3", "Knoster"),    # fout, lang geleden
        make_question("t-4", "Gateways"),   # fout, kort geleden
        make_question("t-5", "Events"),     # goed, lang geleden
        make_question("t-6", "Pools"),      # goed, kort geleden
    ]
    history = {
        "t-3": seen("Toetsresultaat 2026-11-01 0900", False),
        "t-4": seen("Toetsresultaat 2026-11-14 0900", False),
        "t-5": seen("Toetsresultaat 2026-11-01 0900", True),
        "t-6": seen("Toetsresultaat 2026-11-14 0900", True),
    }
    topics = selectie.weak_topics(questions, history)
    ordered = sorted(reversed(questions), key=lambda q: selectie.priority(q, history, topics))
    assert [question["id"] for question in ordered] == ["t-1", "t-2", "t-3", "t-4", "t-5", "t-6"]
    for size in range(1, 7):
        picked = selectie.pick_questions(questions, size, history, random.Random(size))
        assert {question["id"] for question in picked} == {f"t-{n}" for n in range(1, size + 1)}


def test_requested_counts_are_clamped_to_pool():
    """Een aantal boven de pool wordt de pool; 0 of onzin laat het vak weg."""
    subjects = bank.load_bank(QUESTIONS_DIR)
    pool = {subject["code"]: len(subject["vragen"]) for subject in subjects}
    counts = requested_counts({"aantallen": {"gi": 5, "sw": 9999, "org": 0}}, subjects)
    assert counts == {"gi": 5, "sw": pool["sw"]}
    assert requested_counts({"aantallen": {"gi": "abc"}}, subjects) == {}
    default = {subject["code"]: subject["aantal"] for subject in subjects}
    assert requested_counts({"vakken": ["org"]}, subjects) == {"org": default["org"]}


def test_last_answer_decides_the_group(tmp_path):
    """Goed na fout zakt naar 'eerder goed'; fout na goed gaat terug naar 'eerder fout'."""
    subjects = bank.load_bank(QUESTIONS_DIR)
    index = bank.index_questions(subjects)
    question = subjects[0]["vragen"][0]
    right, wrong = question["opties"][0], question["opties"][1]
    expected_groups = []
    for day, chosen in enumerate([wrong, right, wrong], start=1):
        rows = notities.grade([{"id": question["id"], "gekozen": chosen}], index)
        notities.save_result(rows, subjects, index, tmp_path, tmp_path / "A.md",
                             datetime(2026, 11, day, 9, 0), 1)
        history = notities.parse_history(tmp_path)
        expected_groups.append(selectie.priority(question, history, set())[0])
    assert expected_groups == [2, 3, 2]
    assert history[question["id"]]["asked"] == 3
