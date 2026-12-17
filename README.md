# Oefentoets

Lokale app om meerkeuzetoetsen te maken over de blokken van HBO-ICT jaar 1. De app trekt
een toets uit een vragenbank, laat hem in de browser maken en schrijft het resultaat als
notitie in de Obsidian-vault.

## Draaien

```bash
python3 app.py
```

Of dubbelklik `start.command`. De app opent op <http://127.0.0.1:8770/>. Stoppen met Ctrl+C.
Er is niets te installeren: alleen de standaardbibliotheek van Python. Voor de tests is
`pytest` nodig (`python3 -m pytest`).

## HBO-i-versie: score per beroepstaak

```bash
python3 app_hboi.py
```

Of dubbelklik `start-hboi.command`. Deze versie draait op <http://127.0.0.1:8771/>, naast de
gewone app, en beoordeelt volgens het HBO-i-model: **architectuurlaag × activiteit**. De
laag is het vak; de activiteit (`Analyseren`, `Adviseren`, `Ontwerpen`, `Realiseren`,
`Manage & control`) staat per vraag in het veld `activiteit`.

- Het startscherm toont het profiel over alle opgeslagen toetsen: per cel het aandeel
  vragen dat de laatste keer goed ging. Een klik op een cel zet de toets op die beroepstaak.
- Je kunt activiteiten aan- en uitzetten en de verdeling kiezen: zoals de pool, gelijk over de
  activiteiten, of zoals de kennismeting. Die laatste volgt per laag de verhouding uit
  `school.json`, waarin de uitslagen van school staan (per cel `[goed, aantal vragen]`); vul
  dat bestand aan na elke kennismeting.
  Welke vragen er binnen die keuze komen, bepaalt nog steeds `toets/selectie.py`.
- De uitslag en de resultaatnotitie krijgen een sectie *Score per beroepstaak*; daarnaast
  schrijft de app `Oefentoetsen/Beroepstakenprofiel.md` (elke keer overschreven).
- Beide versies schrijven dezelfde resultaatnotities in dezelfde map. De geschiedenis is dus
  gedeeld en je kunt ze door elkaar gebruiken.
- `python3 controleer_hboi.py` toont de verdeling van de pool over de matrix en meldt vragen
  zonder geldige activiteit.

De indeling in activiteiten is door AI gemaakt op basis van de HBO-i domeinbeschrijving, niet
door de opleiding; de gebruikte rubriek staat in `INDELING-ACTIVITEITEN.md`. Klopt een vraag niet, pas dan het veld `activiteit` aan; het profiel
rekent bij de volgende start met de nieuwe waarde, ook voor oude toetsen.

**Overstappen** (de HBO-i-versie de standaard maken): zet in `start.command` `app_hboi.py` in
plaats van `app.py`, en zet eventueel `"poort_hboi": 8770` in `config.json`. Terug kan
altijd; `app.py` en `static/` zijn niet gewijzigd.

## Eigen gegevens buiten git

`config.json` (pad naar je vault) en `school.json` (je eigen uitslagen) staan in
`.gitignore`. Zonder `config.json` gebruikt de app `config.voorbeeld.json`; kopieer die naar
`config.json` en zet bij `vault` het pad naar je eigen Obsidian-vault. Zonder vault: start met
`python3 start_klas.py`, dan komen de resultaten in `Mijn resultaten` naast de projectmap.

## Delen met een klasgenoot

```bash
python3 bouw_klasversie.py
```

Schrijft in `dist/` een export van alle vragen (`vragen-export.json` en `.csv`) en
`Oefentoets-Windows.zip`: de HBO-i-versie met een meegeleverde Python van python.org, te
starten met `Oefentoets.exe` of `Start oefentoets.bat`. Resultaten komen daar in de map
`Mijn resultaten` in plaats van in een vault (`start_klas.py`). `school.json` en
`config.json` gaan niet mee. De exe is een kleine starter die met mingw in Docker wordt
gebouwd; draait Docker niet, dan bevat het pakket alleen het `.bat`-bestand.

## Wat er gebeurt

1. Je kiest per architectuurlaag (vak) hoeveel vragen je wilt; 0 slaat het vak over. De
   standaard staat in `vak.json`.
2. `toets/selectie.py` kiest de vragen uit de pool, in deze volgorde van voorrang:
   1. nooit gesteld, en een andere vraag over hetzelfde onderwerp ging fout
   2. nooit gesteld
   3. wel gesteld, de laatste keer fout — langst geleden eerst
   4. wel gesteld, de laatste keer goed — langst geleden eerst

   "Hetzelfde onderwerp" betekent: dezelfde kennisnotitie. Daarna husselt `app.py` de
   vragen en de antwoorden.
3. Na **Toets afronden en opslaan** schrijft de app twee dingen in de vault:
   - `Oefentoetsen/Resultaten/Toetsresultaat <datum> <tijd>.md` — score per vak, de
     kennisnotities die meer aandacht nodig hebben (als wikilinks), de foute vragen met
     uitleg, en een tabel met alle vraag-id's.
   - `Oefentoetsen/Aandachtspunten.md` — hetzelfde overzicht per kennisnotitie, opgeteld
     over alle toetsen. Dit bestand wordt elke keer overschreven.

De resultaatnotities zijn ook het geheugen van de app: de tabel *Alle vragen* wordt
teruggelezen om te weten welke vragen al gesteld en fout beantwoord zijn. Verwijder je een
resultaatnotitie, dan telt die toets niet meer mee.

## Indeling

```
app.py              server en routes
app_hboi.py         dezelfde server met de matrix laag x activiteit (poort 8771)
controleer_hboi.py  verdeling per beroepstaak, controle op het veld activiteit
controleer.py       controle van de vragenbank, deelt id's uit
config.json         pad naar de vault, mappen, poort
toets/bank.py       vragenbank laden en controleren
toets/selectie.py   welke vragen komen in de toets
toets/notities.py   resultaatnotities schrijven en teruglezen
toets/hboi.py       matrix per beroepstaak, profielnotitie, keuze op activiteit
static/             de pagina (HTML, CSS, JavaScript)
static_hboi/        de pagina van de HBO-i-versie
vragen/<vak>/       vak.json, vraagbestanden (*.json) en beeld/
tests/              pytest
```

## Een nieuw blok toevoegen

1. Maak `vragen/<code>/` met een `vak.json`:
   ```json
   { "code": "infra", "naam": "Infrastructuur", "aantal": 20, "volgorde": 4 }
   ```
2. Zet de vragen in één of meer `.json`-bestanden in die map (zie het formaat hieronder).
   Het `id` mag je weglaten.
3. Zet figuren in `vragen/<code>/beeld/`.
4. Draai `python3 controleer.py --nummer`. Dat deelt id's uit en controleert alle criteria.

Het vak verschijnt daarna vanzelf op het startscherm.

## Formaat van een vraag

```json
{
  "id": "org-064",
  "les": "2.2",
  "kennis": ["BPMN - Events"],
  "activiteit": "Ontwerpen",
  "vraag": "Op een taak zit een boundary event met een gestreepte rand. Wat betekent dat?",
  "beeld": "boundary-bericht.png",
  "opties": ["Het juiste antwoord", "Afleider", "Afleider", "Afleider"],
  "uitleg": "Waarom het juiste antwoord klopt.",
  "bron": "Reader, §2.2"
}
```

`beeld` en `code` (een codeblok onder de vraag) zijn optioneel. `activiteit` is de
HBO-i-activiteit; de gewone app negeert het veld, de HBO-i-versie heeft het nodig. **De eerste optie is altijd
het juiste antwoord**; de app husselt de volgorde bij elke toets.

## Criteria voor vragen

Elke vraag in de bank voldoet hieraan. `controleer.py` dwingt de punten met een ✔ af.

1. ✔ Meerkeuze met precies vier verschillende opties, waarvan één juist (de eerste).
2. ✔ Gekoppeld aan minstens één bestaande kennisnotitie in de vault (`kennis`).
3. ✔ De vraagstelling komt nog niet voor in de bank. Een vraag mag over hetzelfde
   onderwerp gaan als een andere, maar dan vanuit een andere hoek: definitie, scenario,
   omgekeerde richting (van gevolg naar oorzaak), een figuur lezen, of het verschil
   tussen twee begrippen.
4. ✔ De pool van een vak is minstens vier keer zo groot als het aantal vragen per toets.
5. ✔ Een beeld bestaat in `beeld/`.
6. De inhoud komt uit de reader of ander bronmateriaal van het vak; `les` en `bron`
   zeggen waar.
7. Geen opties als "alle bovenstaande" of "A en B": de volgorde wisselt.
8. Afleiders zijn geloofwaardig en komen bij voorkeur uit hetzelfde onderwerp
   (een ander gateway-type, een andere heuristiek).
9. De uitleg zegt waarom het antwoord klopt en noemt het verschil met de verleidelijkste
   afleider.
10. Een beeld komt uit het bronmateriaal, is bekeken voordat de vraag geschreven is, en de
    vraag heeft het beeld echt nodig. Het beeld mag het antwoord niet letterlijk bevatten.
