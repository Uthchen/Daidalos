# Auftrag A10b – Führungen: Kamerafahrt, Stationen, Sprache für Anfänger

**Etappe:** 5 · **Ausführen in:** Claude Code, gestartet in `E:\Repositories\Daidalos` · **Voraussetzung:** `main` mit A10 (`c53622c`). Branch `auftrag/a10b-kamerafahrt` von `main`.

## Ziel

Manu hat beide Führungen angehört. Seine Rückmeldung:

- **Tempo:** gut, vor allem weil „Weiter“ es selbst bestimmen lässt.
- **Ansicht:** meistens gut. Bei großen Strukturen sind die einzelnen Knoten aber **zu klein**, um sie zu erkennen.
- **Wunsch: eine Kamerafahrt.** Erklärung am Ausgangsknoten → die Ansicht zoomt heraus, fährt zum Zielknoten und zoomt dort wieder hinein → die Erklärung geht am Zielknoten weiter.
- **Sprache:** Als Anfänger in der Softwareentwicklung kommt Manu „nur fast mit“. Er wünscht mehr umgangssprachliche Erklärungen.
- **Vorlesen:** Die lokale deutsche Stimme stolpert über englische Fachbegriffe und Bezeichner im Code. Sie ist „gerade so verständlich“.

## Schritte

### 1. Stationen innerhalb eines Schritts

- Ein Schritt bekommt optional `stationen`: eine Liste von `{ "id": …, "text": …, "sprechtext"?: … }` mit 1 bis 6 Einträgen.
- **Ablauf je Schritt:**
  1. Die `ansicht` des Schritts öffnen.
  2. Zur ersten Station fahren und dort deren Text zeigen und lesen.
  3. Bei „Weiter“ (oder automatisch) zur nächsten Station fahren.
  4. Nach der letzten Station geht es zum nächsten Schritt.
- **Zählung:** Die Leiste zeigt „Schritt 3 von 11 · Station 2 von 4“. „Zurück“ geht ebenfalls stationsweise.
- **Ohne `stationen`** verhält sich ein Schritt wie bisher (rückwärtskompatibel, `schema` bleibt 1). `text` des Schritts ist dann die Einleitung, die vor der ersten Station gelesen wird.
- **Hashes:** Die `id` jeder Station wird wie `hervorheben` geprüft und bekommt einen Hash.
- **Sprungadresse:** `#fuehrung=<name>&schritt=n&station=k`.

### 2. Kamerafahrt

Zwischen zwei Stationen (und zwischen Schritten, wenn sich die Ansicht nicht ändert) gibt es eine Fahrt in drei Phasen, insgesamt etwa 1,8 s:

1. **Herauszoomen**, bis Start und Ziel zusammen im Bild sind, mit Rand (~600 ms).
2. **Hinüberfahren**: Der Mittelpunkt wandert, und die gewählte Kante zwischen beiden leuchtet auf, falls es eine gibt (~600 ms).
3. **Hineinzoomen** auf das Ziel (~600 ms).

Weitere Regeln:

- **Ziel-Zoom:** so, dass die Schrift des Ziels mindestens **14 px** hoch ist. Das ist größer als die Lesegrenze 11 px beim Fokus, weil hier erklärt wird.
- **Ansichtswechsel:** Ändert sich die Ansicht (andere Ebene oder Datei), wird erst ausgeblendet, dann die neue Ansicht gezeigt, dann eingeblendet und von der Übersicht der neuen Ansicht auf die erste Station gezoomt.
- **Hervorhebung:** Die Station ist während der Erklärung voll hervorgehoben, ihre direkten Nachbarn halb, der Rest blass.
- **Abschalten:** Ein Schalter „Kamerafahrt“ (an) und `prefers-reduced-motion` schalten die Fahrt ab. Dann wird direkt gesprungen.
- **Bedienung während der Fahrt:** Ein Klick auf „Weiter“ während einer Fahrt springt sofort ans Ziel.

### 3. Lesbarkeit bei großen Strukturen

- Jede Station wird nur bei lesbarem Zoom erklärt (Regel aus 2). Liegen bei `hervorheben` ohne Stationen mehrere Ids so weit auseinander, dass sie zusammen nicht lesbar ins Bild passen, wandelt der Spieler sie selbst in Stationen um, **ohne Text**. Jede Station zeigt dann nur Titel und Kurzbeschreibung des Knotens aus `deutung.json`.
- Kästen auf der Modul- und Paketebene bekommen während einer Führung ihren Namen in einer festen Mindestgröße. Dafür gibt es eine eigene Klasse, die mit dem Zoom skaliert.

### 4. Sprache für Anfänger (Skill)

`SKILL.md`, Ablauf „Führung erstellen“:

- **Zielgruppe:**
  - Neues Feld `zielgruppe: "anfaenger" | "erfahren"`, Standard `anfaenger`.
  - Fragt der Benutzer nichts anderes, schreibt der Skill für Anfänger.
- **Regeln für `anfaenger`:**
  - Je Station 2 bis 5 kurze Sätze in Alltagssprache.
  - Jeder Fachbegriff wird beim ersten Vorkommen in der Führung mit einem Alltagsbild erklärt: „Ein Thread ist wie ein eigener Mitarbeiter, der parallel arbeitet“, „Ein Ringpuffer ist wie ein Karussell mit festen Plätzen“.
  - Zuerst *was* und *warum*, dann erst *wie*.
  - Codenamen nur nennen, wenn man sie auf der Karte sieht, und dann gleich sagen, was sie tun.
  - Keine Zahlen ohne Einordnung.
- **Begriffe:** Neues Feld `begriffe`: `[{ "wort": "Thread", "erklaerung": "…" }]` auf Führungsebene. Der Spieler zeigt die Liste vor Schritt 1 als eigene Station „Worum es geht“ und als Knopf „Begriffe“ jederzeit.
- **Nur aus Gelesenem:** Die Bilder müssen zum Code passen, und Belege bleiben Pflicht.
- **Eigene Regel:** Die Texte sind für Menschen, die nicht programmieren können. Im Zweifel lieber einen Satz mehr.

### 5. Vorlesen: besser sprechbarer Text

- **`sprechtext`** (optional je Station und je Schritt) ist ein Text nur zum Vorlesen. Der Skill schreibt ihn, wenn `text` Codenamen oder englische Begriffe enthält:
  - Bezeichner werden in Wörter zerlegt oder umschrieben („die Funktion, die den Punkt in den Ring schreibt“ statt `StrichEingabe.schreibe`).
  - Für englische Begriffe gilt: der deutsche Ausdruck oder eine sprechbare Schreibung („Fred“ geht nicht – lieber „Arbeitsfaden“ oder „Thread, gesprochen Thräd“). Probe und Bericht entscheiden, was die lokalen Stimmen besser aussprechen.
- **Automatische Bereinigung im Spieler**, wenn kein `sprechtext` da ist:
  - `/n` (Stelligkeit) und Dateiendungen entfernen;
  - CamelCase und `_` in Wörter teilen;
  - Punkte in Bezeichnern als Pause sprechen;
  - Klammern, Pfade und `#` weglassen.
- **Aussprachetabelle:**
  - optional in `daidalos.toml`: `[fuehrung.aussprache]` mit `"Thread" = "Thräd"`, `"Buffer" = "Baffer"`;
  - die Ersetzung arbeitet nur auf ganzen Wörtern und nur beim Vorlesen;
  - einige häufige Begriffe als Standard im Programm mitliefern. Die Liste steht in `datenformat.md`.
- **Stimmenwahl:** Bevorzugt werden Stimmen mit „Natural“ oder „Neural“ im Namen, **wenn** sie `localService === true` haben. Leitplanke 4 bleibt.

### 6. Aus den Entscheidungen zu A10

- In Führungen gelten Module, Pakete und Ordner nur als **Ort**: kein Hash, also nie veraltet. Datei- und Funktionshashes bleiben.
- `fuehrung uebernehmen` **warnt** (Exit 0, Meldung auf stderr), wenn eine Id aus `hervorheben` oder `stationen` in einer `weg=`-Ansicht nicht erreichbar ist. Dabei gilt dieselbe Breitensuche wie in der Karte. Bei anderen Ansichten wird geprüft, ob die Id auf der Ebene der Ansicht vorkommt.

## Tests

- **Format:** Stationen, `begriffe`, `sprechtext`, `zielgruppe`, Hash je Station, Modul ohne Hash. Die Warnung bei einer unerreichbaren Id im Wegmodus wird geprüft, ebenso die Rückwärtskompatibilität alter Führungen (Golden aus A10 unverändert gültig).
- **Browser:**
  - Station für Station mit „Weiter“ und „Zurück“, `&station=`.
  - Kamerafahrt in drei Phasen: Zoom nach Phase 1 kleiner als vorher und nachher, Ziel am Ende mittig, Schrift ≥ 14 px.
  - Klick während der Fahrt springt ans Ziel.
  - Schalter und reduzierte Bewegung schalten die Fahrt ab.
  - Automatische Stationen bei weit verteilten Ids.
  - Station „Worum es geht“, Knopf „Begriffe“.
- **Vorlesen** mit Attrappe:
  - Es wird `sprechtext` gelesen, nicht `text`.
  - Bereinigung: `StrichEingabe.schreibe/5` → „Strich Eingabe, schreibe“.
  - Aussprachetabelle nur auf ganzen Wörtern.
  - Natural-Stimme wird nur bevorzugt, wenn sie lokal ist.

## Probe an Sketchorus

- Beide Führungen werden nach den neuen Regeln für **Anfänger** neu geschrieben: Stationen, Begriffe, Sprechtexte. Die alten kommen nach `lokal/A10-alt/`.
- **Zu berichten:**
  - Zahl der Stationen;
  - Zahl der erklärten Begriffe;
  - wie viele Sprechtexte nötig waren;
  - welche englischen Begriffe die lokalen Stimmen (Hedda, Katja, Stefan o. ä.) wie aussprechen, mit der Wahl für die Aussprachetabelle (nur Begriffe, keine Sketchorus-Inhalte).
- **Bildschirmfotos:**
  - `lokal/A10b-fahrt-1.png`, `-2.png`, `-3.png`: die drei Phasen einer Fahrt;
  - `lokal/A10b-begriffe.png`.
- **Hörprobe 2 durch Manu.** Die Führungen liegen wieder unter `lokal/ziele/sketchorus/daidalos/fuehrungen/`.

## Abschluss

- Branch pushen, nicht mergen.
- Bericht `docs/auftraege/A10b-bericht.md`.
- Antwort an mich mit höchstens 8 Zeilen.
- Keine Sketchorus-Inhalte im Repo.
