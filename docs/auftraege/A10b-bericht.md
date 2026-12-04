# Bericht A10b – Führungen: Kamerafahrt, Stationen, Sprache für Anfänger

Branch `auftrag/a10b-kamerafahrt` von `main` (`c53622c`). Nicht nach `main` gemergt.

## Was gemacht wurde

1. **Stationen** (`fuehrung.py`, `karte.js` Abschnitt 14): Ein Schritt hat optional `stationen`
   (1 bis 6 × `{ id, text, sprechtext? }`). Ablauf: Ansicht öffnen → „Überblick“ mit der
   Einleitung (`text` des Schritts, falls vorhanden) → Station für Station. „Weiter“ und „Zurück“
   gehen stationsweise, „Zurück“ am Anfang eines Schritts zur letzten Station des vorigen. Leiste
   „Schritt 3 von 11 · Station 2 von 4“, Adresse `#fuehrung=<name>&schritt=n&station=k`
   (`station=0` ist der Überblick). Station-Ids werden wie `hervorheben` geprüft und gehasht.
   Schritte ohne Stationen verhalten sich wie in A10; `schema` bleibt 1.
2. **Kamerafahrt** in drei Phasen zu je 600 ms: heraus (bis vom Start aus auch das Ziel mit Rand
   im Bild ist, mindestens auf vier Fünftel), hinüber (die Kante zwischen alter und neuer Station
   leuchtet, Klasse `fkante`), hinein. Ziel-Zoom: alles im Bild, wenn die Schrift dabei ≥ 14 px ist,
   sonst Zoom für 14 px um die Mitte. Ansichtswechsel: 220 ms ausblenden, neue Ansicht, einblenden,
   nur „hinein“. Station voll, direkte Nachbarn halb (0,55), Rest blass. „Weiter“ während der Fahrt
   springt ans Ziel. Schalter „Kamerafahrt“ (`localStorage` `daidalos-fahrt`) und
   `prefers-reduced-motion` schalten ab.
3. **Lesbarkeit:** Passen die Ids eines Schritts ohne Stationen nicht mit 14 px Schrift zusammen
   ins Bild, macht der Spieler daraus Überblick + Stationen ohne Text (Name und Beschreibung aus
   `deutung.json`, bei langem Text der erste Satz). Kästen der Modul- und Paketebene haben während
   einer Führung die Klasse `fname`: Name auf dem Bildschirm ≥ 13 px, wächst beim Herauszoomen mit.
4. **Skill:** Ablauf „Führung erstellen“ neu: `zielgruppe` (Standard `anfaenger`), Regeln für
   Anfänger (2 bis 5 Sätze je Station, Alltagsbild beim ersten Fachbegriff, erst was und warum,
   Codenamen nur mit Erklärung, keine Zahl ohne Einordnung, „im Zweifel lieber einen Satz mehr“),
   `begriffe`, `sprechtext`, Umgang mit den neuen Warnungen. Vorlage mit allen neuen Feldern.
5. **Vorlesen:** `sprechtext` je Station, Schritt und Begriff. Ohne ihn bereinigt der Spieler
   (`StrichEingabe.schreibe/5` → „Strich Eingabe, schreibe“). Aussprachetabelle: Standard im
   Programm (`STANDARD_AUSSPRACHE`, Liste in `datenformat.md`), ergänzt durch
   `[fuehrung.aussprache]` in `daidalos.toml`; nur ganze Wörter, nur beim Vorlesen. Stimmenwahl:
   gemerkte Stimme, sonst lokale Stimme mit „Natural“/„Neural“ im Namen, dann `de-DE`.
6. **Aus A10:** Module, Pakete und Ordner sind in Führungen nur ein Ort (kein Hash, nie veraltet;
   alte Gruppen-Hashes werden ignoriert). `fuehrung uebernehmen` warnt auf stderr (Exit 0), wenn
   eine Id in einer `weg=`-Ansicht nicht erreichbar ist (Breitensuche der Karte in Python
   nachgebaut, `fuehrung.weg_erreichbar`) oder auf der Ebene der Ansicht nicht vorkommt.

**Tests:** `tests/test_fuehrung_stationen.py` (24: Golden mit Stationen, Hash je Station, Modul ohne
Hash, 13 Fehlerfälle, Warnung im Wegmodus und für die Ebene, Breitensuche, A10-Golden bleibt
gültig und veraltet nicht durch Gruppen-Hashes, Einbettung, Aussprache aus `daidalos.toml`,
Standardtabelle steht im Datenformat), `tests/test_browser_stationen.py` (24: Station für Station
mit Weiter/Zurück und `&station=`, Hervorhebung voll/halb/blass, Fahrt in drei Phasen mit Zoom,
Mitte und 14 px, leuchtende Kante, Ansichtswechsel, Klick während der Fahrt, Schalter, reduzierte
Bewegung, automatische Stationen, Namen in Mindestgröße, „Worum es geht“ und „Begriffe“,
Sprechtext, Bereinigung, Aussprache auf ganzen Wörtern, Natural-Stimme nur lokal, Breitensuche
Python = Karte), `test_skill` für die neuen Regeln. Die zehn A10-Browserproben laufen unverändert.
Stand: `ruff check`, `ruff format --check`, `pytest`: 433 bestanden, 1 übersprungen.

## Abweichungen vom Auftrag, mit Grund

- **Überblick als eigene Position.** Mit Stationen und `text` steht die Einleitung als „Überblick“
  vor Station 1 (eigenes „Weiter“). So läuft der Ablauf „Übersicht der neuen Ansicht → auf die
  erste Station zoomen“ sichtbar ab, und die Einleitung wird an der Übersicht gelesen.
- **Mit Stationen sind `text` und `hervorheben` optional.** Sonst müsste der Skill die Ids doppelt
  schreiben. Ohne `text` gibt es keinen Überblick.
- **Hash je Station steht im `hashes` des Schritts**, nicht in der Station. So bleibt die
  Prüfung von veraltet/kaputt unverändert und alte Führungen lesbar.
- **„Worum es geht“** ist Position `schritt=0` in der Ansicht des ersten Schritts.
  `#fuehrung=<name>` beginnt dort, wenn es Begriffe gibt; `begriffe` hat auch `sprechtext`.
- **Pfade beim Vorlesen:** Die Ordner fallen weg, der Dateiname bleibt (sonst wüsste man beim
  Hören nicht, welche Datei gemeint ist). Die Aussprachetabelle ignoriert Groß- und Kleinschreibung.
- **Golden:** `mini_aufrufe.fuehrung.json` verliert die beiden Modul-Hashes (gewollte Änderung).
  Die unveränderte A10-Datei liegt als `mini_aufrufe.fuehrung-a10.json` daneben; ein Test prüft,
  dass sie gültig bleibt, gerendert wird und durch Gruppen-Hashes nicht veraltet.
- **Ebene-Prüfung bei Ansichten ohne `weg`:** „kommt vor“ heißt: Die Art der Id ist auf der Ebene
  ein eigener Kasten (Regel in `datenformat.md`). Eine Datei auf der Modulebene erscheint dort
  nur zusammengefasst und ergibt eine Warnung.
- **Ein Schritt ohne Stationen** behält den Ausschnitt der Ansicht, wenn alles darin mit 14 px
  lesbar ist; sonst wird er wie eine Station angefahren.
- **`Buffer` → `Bafer` statt `Baffer`:** Die Probe ergab für „Baffer“ etwa „Bäfö“ (siehe unten).
  `Baffer` steht nur noch als Beispiel für eigene Einträge in der Doku.

## Probe an Sketchorus

Klon aufgefrischt (Commit `041e35c`). Die A10-Führungen waren in 7 Schritten veraltet (Code
geändert); die alten liegen mit ihrem Generator in `lokal/A10-alt/`. Beide Führungen neu nach den
Regeln für Anfänger, nach erneutem Lesen der beteiligten Funktionen; Generator und Führungen unter
`lokal/ziele/sketchorus/daidalos/`.

| | Stift bis Strich | Markierungs-Kette | zusammen |
| --- | --- | --- | --- |
| Schritte | 11 | 6 | 17 |
| Stationen | 33 | 18 | 51 |
| erklärte Begriffe | 8 | 7 | 15 |
| Sprechtexte | 32 von 48 Texten | 18 von 27 | 50 von 75 |
| Warnungen bei `uebernehmen` | 0 | 0 | 0 |
| `fuehrung pruefen` | ok | ok | Exit 0 |

Fast jede Station nennt eine Funktion; deshalb brauchten zwei Drittel der Texte einen Sprechtext.
Beim Abspielen (1600 × 1000) fehlte keine Id, keine Konsolenfehler; die Fahrt zoomte je nach
Abstand bis 0,07 heraus (weit entfernte Dateien auf der Dateiebene).

**Aussprache der lokalen Stimmen.** Lokal installiert sind Hedda, Katja und Stefan (OneCore, von
Chromium genutzt) und „Microsoft Hedda Desktop“ (SAPI); eine „Natural“-Stimme gibt es auf diesem
Rechner nicht. Hören kann ich nicht; deshalb habe ich mit System.Speech die Phoneme abgefragt,
die Hedda Desktop für jede Schreibung erzeugt (SAPI-Phonkonverter, Deutsch). Katja und Stefan sind
über SAPI nicht erreichbar; ich nehme an, dass sie dieselbe deutsche Aussprache-Regelbasis nutzen.
Das muss die Hörprobe bestätigen.

| Wort | Stimme spricht | Wahl für die Tabelle | spricht dann |
| --- | --- | --- | --- |
| Thread | ts r eh d („Zred“) | Thräd | t r eh: t |
| Threads | ts r eh d z | Thräds | t r eh: t z |
| Buffer | b uh f ax r („Buffer“) | Bafer („Baffer“ ergibt b eh: f eu) | b a: f ax r |
| Queue | k eu („Kö“) | Kjuh | k y uw |
| Frame | f r a: m ax („Frame“ deutsch) | Freim | f r ay m |
| Touch | t oe ch | Tatsch | t a ch |
| Native | n a t iy v ax | Neitiw | n ay t iy v |
| Engine | eh n zh a n | Endschin | eh n t sh ih n |
| Callback | k ow l b a k | Kollbäck | k oh l b eh k |
| Shader | sh eh iy d eu r | Schäider | sh eh: iy d ax r |
| Override | oe uy v a r ay d | Ohwerreid | ow v ey ax r r ay t |
| actual | eh: k ch uh a l | Äcktschual | eh k t sh uw a: l |

Ohne Eintrag gut: Interface, Update, Layout, Pipeline, Loop, Event, Listener, Stroke, Canvas,
Pointer, Render, Worker, Sync, Snapshot, Timestamp, Commit, Kotlin, Android, JNI („Jot E N I“),
GPU („G P U“). Schlecht, aber nicht in die Tabelle: „Fred“ (ergibt f r ey t) und „Stäit“ für
State (das „t“ am Ende fällt weg; „State“ selbst klingt richtig).

**Bildschirmfotos:** `lokal/A10b-fahrt-1.png` (Ende Phase 1: weit heraus, die Kante zwischen den
Stationen leuchtet), `lokal/A10b-fahrt-2.png` (hinüber), `lokal/A10b-fahrt-3.png` (hinein, Station
lesbar), `lokal/A10b-begriffe.png` („Worum es geht“, Modulnamen in Mindestgröße).

**Hörprobe 2 durch Manu:** `lokal/ziele/sketchorus/daidalos/karte.html#fuehrung=stift-bis-strich`
und `#fuehrung=markierungs-kette`, „Vorlesen“ an, auf Wunsch „Automatisch“.

## Offene Fragen

- Klingen Katja und Stefan so wie Hedda? Die Tabelle stützt sich auf Heddas Phoneme.
- Ist der Überblick als eigener Halt richtig, oder soll er nach dem Vorlesen von selbst zur ersten
  Station fahren?
- Fahrten über die ganze Dateiebene zoomen sehr weit heraus (bis 0,07); dort ist in Phase 1 und 2
  kaum etwas zu erkennen außer der leuchtenden Kante. Reicht das als Orientierung, oder soll
  Phase 1 bei sehr großen Abständen schneller sein oder ganz entfallen?
- Soll `uebernehmen` eine Station auf Modul- oder Paketebene warnen, wenn ihr Text Codenamen
  nennt, die man dort nicht sieht? Das wäre eine Regel über Text, nicht über Messung.

## Nächste sinnvolle Schritte

- Hörprobe 2 auswerten; Tabelle und Sprechtext-Regeln im Skill nachschärfen.
- Bei weiten Fahrten die Dauer nach dem Abstand bemessen (Vorschlag: Phase 1 und 2 kürzer bei
  kleinem, länger bei großem Zoomsprung).
- Etappe 7: Live-Steuerung über `daidalos serve`, die denselben Spieler nutzt.

## Rückmeldung von Manu nach der Probe

Die Führung war besser als in A10, eher schon zu einfach. Umgesetzt nur im Skill
(`SKILL.md`, „Führung erstellen“, Punkt 4) und im Beispiel für den Begriff „Thread“; keine neue
Probe an Sketchorus, der nächste Prototyp folgt mit einer weiter entwickelten Fassung.

- Bilder nah an der Hardware (was Prozessor, Speicher, Bildschirm tun), keine Vermenschlichung
  wie „Mitarbeiter“, nicht kindlich.
- Zusammengehörige Funktionen als Funktionskomplex erklären; das gelang meist schon.
- Zusammenhänge zwischen Dateien und Funktionen stärker herstellen: jede Station knüpft an die
  vorige an (woher die Daten, wer ruft, wohin es geht). Knoten mit vielen Verbindungen
  („Drehscheiben“) dürfen dafür mehrfach Station sein.
