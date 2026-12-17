"""Kiest welke vragen uit de pool in een toets komen.

Volgorde van voorrang:
  0  nooit gesteld, en een andere vraag over hetzelfde onderwerp ging fout
  1  nooit gesteld
  2  wel gesteld, de laatste keer fout   (langst geleden eerst)
  3  wel gesteld, de laatste keer goed   (langst geleden eerst)
"""
import random


def weak_topics(questions: list[dict], history: dict[str, dict]) -> set[str]:
    """Verzamel de kennisnotities waarvan een vraag de laatste keer fout ging."""
    topics = set()
    for question in questions:
        entry = history.get(question["id"])
        if entry is not None and not entry["last_good"]:
            topics.update(question["kennis"])
    return topics


def priority(question: dict, history: dict[str, dict], topics: set[str]) -> tuple[int, str]:
    """Geef de sorteersleutel van een vraag: eerst de groep, dan de laatste toets."""
    entry = history.get(question["id"])
    if entry is None:
        group = 0 if topics.intersection(question["kennis"]) else 1
        return (group, "")
    group = 3 if entry["last_good"] else 2
    return (group, entry["last_asked"])


def pick_questions(questions: list[dict], count: int, history: dict[str, dict],
                   rng: random.Random) -> list[dict]:
    """Kies `count` vragen uit `questions` voor één vak, volgens de voorrang hierboven.

    `history` vertelt per vraag-id hoe het ging, bijvoorbeeld
    {"org-012": {"asked": 2, "wrong": 1, "last_asked": "Toetsresultaat 2026-11-14 2342",
                 "last_good": False, "last_wrong": "Toetsresultaat 2026-11-14 2342"}}.
    Een vraag die nog nooit gesteld is, staat er niet in.
    """
    topics = weak_topics(questions, history)
    pool = questions[:]
    rng.shuffle(pool)  # gelijke vragen blijven zo in willekeurige volgorde
    pool.sort(key=lambda question: priority(question, history, topics))
    picked = pool[:max(0, count)]
    rng.shuffle(picked)  # de toets zelf loopt niet in volgorde van voorrang
    return picked
