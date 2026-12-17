"""Bouwt wat je met een klasgenoot kunt delen: een export van de vragen en een Windows-pakket.

    python3 bouw_klasversie.py

Schrijft in dist/:
  vragen-export.json / .csv   alle vragen in één bestand
  Oefentoets-Windows.zip      de app met een meegeleverde Python; uitpakken en starten

Het Windows-pakket bevat de officiële 'embeddable' Python van python.org. De app gebruikt
alleen de standaardbibliotheek, dus installeren is niet nodig. `school.json` (eigen
uitslagen) en `config.json` (eigen pad naar de vault) gaan niet mee.
"""
import csv
import json
import shutil
import subprocess
import urllib.request
import zipfile
from pathlib import Path

from app import QUESTIONS_DIR, ROOT
from toets import bank

DIST = ROOT / "dist"
PACKAGE = DIST / "Oefentoets-Windows"
PYTHON_VERSION = "3.12.10"
PYTHON_URL = (f"https://www.python.org/ftp/python/{PYTHON_VERSION}/"
              f"python-{PYTHON_VERSION}-embed-amd64.zip")
APP_FILES = ["app.py", "app_hboi.py", "start_klas.py"]
APP_DIRS = ["toets", "static_hboi", "vragen"]

BAT = """@echo off
cd /d "%~dp0"
title Oefentoets
if not exist python\\python.exe (
  echo Pak eerst de hele zip uit en start daarna opnieuw.
  pause
  exit /b 1
)
python\\python.exe app\\start_klas.py
pause
"""

README = """OEFENTOETS HBO-ICT jaar 1
=========================

Starten
  1. Pak de hele zip uit (rechtermuisknop > Alles uitpakken). Starten vanuit de zip werkt niet.
  2. Dubbelklik {starter}.
     Windows kan waarschuwen dat het bestand onbekend is: kies "Meer informatie" > "Toch uitvoeren".
  3. Er opent een zwart venster en daarna je browser op http://127.0.0.1:8771/
     Laat het zwarte venster open zolang je oefent; sluit het om te stoppen.

Er wordt niets geinstalleerd. De map bevat een eigen Python (python.org, versie {version}).
De app werkt alleen op je eigen computer en heeft geen internet nodig.

Wat je ziet
  - {count} meerkeuzevragen over Gebruikersinteractie, Software, Organisatieprocessen en
    Infrastructuur, gebaseerd op de readers.
  - Een matrix architectuurlaag x activiteit (HBO-i): waar ga je de fout in?
    Klik een cel om precies dat onderdeel te oefenen.
  - Vragen die je fout had of nog niet gezien hebt, komen het eerst terug.

Je resultaten
  Staan als tekstbestanden (.md) in de map "Mijn resultaten". De app leest ze terug om te
  weten wat je al gehad hebt. Gooi je die map weg, dan begin je opnieuw.

Goed om te weten
  - De vragen zijn voor een groot deel met AI geschreven op basis van de readers en zijn
    niet door een docent nagekeken. Twijfel je aan een antwoord, dan geldt de reader.
  - De indeling in activiteiten (Analyseren, Adviseren, ...) is ook met AI gemaakt en wijkt
    op punten af van hoe school indeelt. Gebruik haar als richting, niet als uitslag.
  - "Kennisnotitie" bij een vraag is de naam van het onderwerp.
  - Hardware Interfacing zit er niet in.
"""

LAUNCHER_C = r"""
#include <windows.h>
#include <wchar.h>

/* Start de meegeleverde Python met de app, vanuit de map waar deze exe staat. */
int main(void) {
    wchar_t dir[MAX_PATH];
    GetModuleFileNameW(NULL, dir, MAX_PATH);
    wchar_t *slash = wcsrchr(dir, L'\\');
    if (slash) *slash = 0;
    SetCurrentDirectoryW(dir);
    SetConsoleTitleW(L"Oefentoets");
    wchar_t command[] = L"python\\python.exe app\\start_klas.py";
    STARTUPINFOW startup = { sizeof startup };
    PROCESS_INFORMATION process;
    if (!CreateProcessW(NULL, command, NULL, NULL, TRUE, 0, NULL, NULL, &startup, &process)) {
        MessageBoxW(NULL, L"python\\python.exe is niet gevonden.\nPak eerst de hele zip uit en start daarna opnieuw.",
                    L"Oefentoets", MB_ICONERROR);
        return 1;
    }
    WaitForSingleObject(process.hProcess, INFINITE);
    return 0;
}
"""


def export_questions(subjects: list[dict]) -> int:
    """Schrijf alle vragen naar één JSON- en één CSV-bestand; geef het aantal terug."""
    rows = []
    for subject in subjects:
        for question in subject["vragen"]:
            rows.append({
                "id": question["id"], "laag": subject["naam"],
                "activiteit": question.get("activiteit", ""), "les": question["les"],
                "onderwerp": " · ".join(question["kennis"]), "vraag": question["vraag"],
                "code": question.get("code", ""), "juist": question["opties"][0],
                "afleider_1": question["opties"][1], "afleider_2": question["opties"][2],
                "afleider_3": question["opties"][3], "uitleg": question["uitleg"],
                "bron": question.get("bron", ""), "beeld": question.get("beeld", ""),
            })
    (DIST / "vragen-export.json").write_text(
        json.dumps(rows, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    # utf-8-sig en puntkomma: zo opent Excel op een Nederlandse computer het bestand goed
    with open(DIST / "vragen-export.csv", "w", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]), delimiter=";")
        writer.writeheader()
        writer.writerows(rows)
    return len(rows)


def fetch_python() -> Path:
    """Download de Windows-Python één keer en bewaar hem in dist/."""
    target = DIST / PYTHON_URL.rsplit("/", 1)[-1]
    if not target.exists():
        print("Download", PYTHON_URL)
        urllib.request.urlretrieve(PYTHON_URL, target)
    return target


def build_launcher() -> bool:
    """Compileer Oefentoets.exe met mingw in Docker; False als dat hier niet kan."""
    source = DIST / "launcher.c"
    source.write_text(LAUNCHER_C, encoding="utf-8")
    command = ["docker", "run", "--rm", "--platform", "linux/amd64", "-v", f"{DIST}:/work",
               "debian:stable-slim", "sh", "-c",
               "apt-get update -qq && apt-get install -y -qq gcc-mingw-w64-x86-64 >/dev/null && "
               "x86_64-w64-mingw32-gcc -O2 -s -static -o /work/Oefentoets.exe /work/launcher.c"]
    try:
        done = subprocess.run(command, capture_output=True, text=True, timeout=900)
    except (OSError, subprocess.TimeoutExpired) as error:
        print("Geen exe gebouwd:", error)
        return False
    if done.returncode != 0:
        print("Geen exe gebouwd:", done.stderr.strip().splitlines()[-1:] or done.returncode)
        return False
    shutil.move(DIST / "Oefentoets.exe", PACKAGE / "Oefentoets.exe")
    return True


def build_package(count: int) -> Path:
    """Zet de map voor Windows in elkaar en pak hem in als zip."""
    if PACKAGE.exists():
        shutil.rmtree(PACKAGE)
    app_dir = PACKAGE / "app"
    app_dir.mkdir(parents=True)
    for name in APP_FILES:
        shutil.copy2(ROOT / name, app_dir / name)
    for name in APP_DIRS:
        shutil.copytree(ROOT / name, app_dir / name,
                        ignore=shutil.ignore_patterns("__pycache__", ".DS_Store"))
    (app_dir / "config.json").write_text(json.dumps(
        {"vault": "", "resultaten": "Resultaten", "aandachtspunten": "Aandachtspunten.md",
         "poort": 8770}, indent=2) + "\n", encoding="utf-8")
    with zipfile.ZipFile(fetch_python()) as archive:
        archive.extractall(PACKAGE / "python")
    # de meegeleverde Python zoekt alleen in de mappen uit dit bestand; de app moet erbij
    for pth in (PACKAGE / "python").glob("python*._pth"):
        pth.write_text(pth.read_text(encoding="utf-8").rstrip() + "\n../app\n", encoding="utf-8")
    (PACKAGE / "Start oefentoets.bat").write_text(BAT, encoding="utf-8", newline="\r\n")
    has_exe = build_launcher()
    starter = "Oefentoets.exe (of 'Start oefentoets.bat')" if has_exe else "'Start oefentoets.bat'"
    (PACKAGE / "LEESMIJ.txt").write_text(
        README.format(starter=starter, version=PYTHON_VERSION, count=count),
        encoding="utf-8", newline="\r\n")
    archive = shutil.make_archive(str(PACKAGE), "zip", DIST, PACKAGE.name)
    return Path(archive)


def main():
    """Maak de export en het Windows-pakket."""
    DIST.mkdir(exist_ok=True)
    subjects = bank.load_bank(QUESTIONS_DIR)
    count = export_questions(subjects)
    print(f"{count} vragen geëxporteerd naar {DIST}")
    archive = build_package(count)
    print(f"Windows-pakket: {archive} ({archive.stat().st_size / 1e6:.1f} MB)")


if __name__ == "__main__":
    main()
