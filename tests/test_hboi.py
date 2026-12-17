"""Tests voor de beoordeling per beroepstaak (architectuurlaag x activiteit)."""
import random
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

import app_hboi  # noqa: E402
from app import QUESTIONS_DIR  # noqa: E402
from toets import bank, hboi, notities  # noqa: E402


def load():
    """Laad de echte bank met zijn index."""
    subjects = bank.load_bank(QUESTIONS_DIR)
    return subjects, bank.index_questions(subjects)


def answers_for(questions, wrong_ids=()):
    """Maak antwoorden: alles goed, behalve de vragen in `wrong_ids`."""
    return [{"id": question["id"],
             "gekozen": question["opties"][1 if question["id"] in wrong_ids else 0]}
            for question in questions]


def test_every_question_has_a_valid_activity():
    """Elke vraag in de echte bank heeft één van de vijf activiteiten."""
    subjects, _ = load()
    assert hboi.validate(subjects) == []


def test_spread_is_even_and_respects_pool():
    """Gelijk verdelen geeft elke activiteit evenveel, tot haar pool op is."""
    assert hboi.spread(10, {"a": 50, "b": 50}) == {"a": 5, "b": 5}
    assert hboi.spread(10, {"a": 1, "b": 50, "c": 50}) == {"a": 1, "b": 5, "c": 4}
    assert hboi.spread(10, {"a": 2, "b": 3}) == {"a": 2, "b": 3}


def test_filtered_draw_only_contains_chosen_activity():
    """Een toets op één activiteit bevat alleen vragen van die activiteit."""
    subjects, index = load()
    drawn = app_hboi.draw_test(subjects, {"aantallen": {"infra": 10}, "activiteiten": ["Ontwerpen"]},
                               {}, random.Random(3))
    assert len(drawn) == 10
    assert {question["activiteit"] for question in drawn} == {"Ontwerpen"}
    for question in drawn:
        assert question["opties"][question["juist"]] == index[question["id"]]["opties"][0]


def test_draw_is_clamped_to_filtered_pool():
    """Er worden nooit meer vragen getrokken dan de gekozen cel bevat."""
    subjects, _ = load()
    size = sum(1 for question in subjects[0]["vragen"] if question["activiteit"] == "Realiseren")
    code = subjects[0]["code"]
    drawn = app_hboi.draw_test(subjects, {"aantallen": {code: 999}, "activiteiten": ["Realiseren"]},
                               {}, random.Random(4))
    assert len(drawn) == size


def test_balanced_draw_covers_every_activity():
    """Gelijk verdeeld komt elke activiteit met vragen in de toets voor."""
    subjects, _ = load()
    drawn = app_hboi.draw_test(subjects, {"aantallen": {"gi": 20}, "gelijk": True}, {}, random.Random(5))
    per_activity = {}
    for question in drawn:
        per_activity[question["activiteit"]] = per_activity.get(question["activiteit"], 0) + 1
    assert len(drawn) == 20
    assert per_activity == {activity: 4 for activity in hboi.ACTIVITIES}


def test_score_matrix_counts_per_cell():
    """De matrix telt goed en fout in de juiste cel."""
    subjects, index = load()
    questions = [q for q in subjects[0]["vragen"] if q["activiteit"] == "Analyseren"][:3]
    rows = notities.grade(answers_for(questions, {questions[0]["id"]}), index)
    cell = hboi.score_matrix(rows)[subjects[0]["code"]]["Analyseren"]
    assert (cell["goed"], cell["totaal"], cell["fout_ids"]) == (2, 3, [questions[0]["id"]])


def test_result_note_is_shared_with_the_plain_app(tmp_path):
    """De notitie van de HBO-i-versie wordt door de gewone app gewoon teruggelezen."""
    subjects, index = load()
    questions = subjects[0]["vragen"][:4]
    rows = notities.grade(answers_for(questions, {questions[1]["id"]}), index)
    results = tmp_path / "Resultaten"
    note, profile_file = hboi.save_result(rows, subjects, index, results, tmp_path / "Aandachtspunten.md",
                                          datetime(2026, 12, 6, 20, 0), 5)
    text = note.read_text(encoding="utf-8")
    assert "## Score per beroepstaak" in text and "## Alle vragen" in text
    assert text.index("## Score per beroepstaak") < text.index("## Meer aandacht nodig")
    history = notities.parse_history(results)
    assert set(history) == {question["id"] for question in questions}
    assert history[questions[1]["id"]]["last_good"] is False
    assert profile_file.name == "Beroepstakenprofiel.md" and (tmp_path / "Aandachtspunten.md").exists()


def test_profile_reflects_latest_outcome(tmp_path):
    """Een vraag die eerst fout en daarna goed ging, telt in het profiel als beheerst."""
    subjects, index = load()
    question = subjects[0]["vragen"][0]
    code, activity = subjects[0]["code"], question["activiteit"]
    results = tmp_path / "Resultaten"
    for minute, wrong in ((0, {question["id"]}), (1, set())):
        rows = notities.grade(answers_for([question], wrong), index)
        hboi.save_result(rows, subjects, index, results, tmp_path / "A.md",
                         datetime(2026, 12, 6, 20, minute), 1)
    cell = hboi.profile(subjects, notities.parse_history(results))[code][activity]
    assert (cell["gezien"], cell["beheerst"]) == (1, 1)
    assert hboi.weakest({code: {activity: cell}}, subjects, "beheerst", "gezien") == []


def test_proportional_follows_weights_and_pool():
    """De schoolverdeling volgt de verhouding en schuift door als een pool te klein is."""
    assert hboi.proportional(20, {"a": 3, "b": 1}, {"a": 50, "b": 50}) == {"a": 15, "b": 5}
    quota = hboi.proportional(20, {"a": 1, "b": 1}, {"a": 2, "b": 50})
    assert quota == {"a": 2, "b": 18}
    assert sum(hboi.proportional(7, {"a": 1, "b": 1, "c": 1}, {"a": 9, "b": 9, "c": 9}).values()) == 7


def test_school_mix_draw_matches_school_ratio():
    """Een toets 'zoals de kennismeting' volgt per laag de verhouding van school."""
    subjects, _ = load()
    drawn = app_hboi.draw_test(subjects, {"aantallen": {"sw": 20, "infra": 10}, "verdeling": "school"},
                               {}, random.Random(6))
    software = [question["activiteit"] for question in drawn if question["vak"] == "sw"]
    assert len(drawn) == 30 and len(software) == 20
    assert software.count("Realiseren") in (11, 12)  # 34 van de 60 softwarevragen op school
