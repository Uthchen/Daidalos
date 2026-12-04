"""Führungen durch die Karte (seit A10): prüfen, Hashes einsetzen, Stand je Schritt.

Eine Führung schreibt der Skill; sie ist Deutung. Das Programm prüft nur Ids und Sprungadressen
gegen die Messung, setzt die Hashes ein und meldet, welche Schritte **veraltet** (ein Hash stimmt
nicht mehr) oder **kaputt** (eine Id fehlt) sind. Seit A10b: Stationen je Schritt, Begriffe,
Sprechtexte, Zielgruppe; Module, Pakete und Ordner gelten nur als Ort (ohne Hash). Format:
``docs/datenformat.md``.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl

from daidalos.ids import kanten_id as _kid
from daidalos.karte_funktionen import funktionsblock
from daidalos.render import strukturansicht

SCHEMA_FUEHRUNG = 1
ORDNER = "fuehrungen"
NAME_MUSTER = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
SCHRITTE_MIN, SCHRITTE_MAX = 3, 15
HERVORHEBEN_MIN, HERVORHEBEN_MAX = 1, 8
STATIONEN_MIN, STATIONEN_MAX = 1, 6
BEGRIFFE_MAX = 30
ZIELGRUPPEN = ("anfaenger", "erfahren")
# Nur Dateien und Funktionen bekommen einen Hash; Module, Pakete und Ordner sind nur ein Ort (A10b).
ARTEN_MIT_HASH = frozenset({"datei", "funktion"})
TIEFE_MAX = 5
# Sammelkasten „Weitere Ordner“ der Modulebene; die Karte kennt ihn als Knoten.
SAMMEL = "sammel:ordner"

_FELDER = frozenset({"schema", "name", "titel", "frage", "zielgruppe", "begriffe", "schritte"})
_FELDER_SCHRITT = frozenset(
    {"ansicht", "hervorheben", "stationen", "titel", "text", "sprechtext", "belege", "hashes"}
)
_FELDER_STATION = frozenset({"id", "text", "sprechtext"})
_FELDER_BEGRIFF = frozenset({"wort", "erklaerung", "sprechtext"})
_SCHLUESSEL_ANSICHT = frozenset(
    {
        "ebene",
        "knoten",
        "befund",
        "grenze",
        "kante",
        "funktion",
        "weg",
        "tiefe",
        "gewaehlt",
        "datei-funktionen",
        "von",
        "nach",
    }
)
_EBENEN = frozenset({"modul", "paket", "datei", "funktion"})

STAND_OK, STAND_VERALTET, STAND_KAPUTT = "ok", "veraltet", "kaputt"

# Aussprache beim Vorlesen (seit A10b): Wort → Schreibung, die die lokalen deutschen Stimmen von
# Windows (Hedda, Katja, Stefan) richtig sprechen. Geprüft mit den Phonemen der Stimme Hedda;
# siehe docs/auftraege/A10b-bericht.md. ``[fuehrung.aussprache]`` ergänzt und überschreibt.
STANDARD_AUSSPRACHE: dict[str, str] = {
    "actual": "Äcktschual",
    "Buffer": "Bafer",
    "Callback": "Kollbäck",
    "Callbacks": "Kollbäcks",
    "Engine": "Endschin",
    "Frame": "Freim",
    "Frames": "Freims",
    "Native": "Neitiw",
    "Override": "Ohwerreid",
    "Queue": "Kjuh",
    "Shader": "Schäider",
    "Thread": "Thräd",
    "Threads": "Thräds",
    "Touch": "Tatsch",
}


def aussprache(eigene: tuple[tuple[str, str], ...] = ()) -> dict[str, str]:
    """Standardtabelle, ergänzt um ``[fuehrung.aussprache]``; nach Wort sortiert."""
    tabelle = dict(STANDARD_AUSSPRACHE)
    tabelle.update(eigene)
    return dict(sorted(tabelle.items(), key=lambda p: (p[0].casefold(), p[0])))


class FuehrungsFehler(Exception):
    """Eine Führungsdatei ist nicht lesbar oder hat ein anderes ``schema``."""


# ---------------------------------------------------------------- Index der Messung


@dataclass
class Index:
    """Was eine Führung aus der Messung kennen darf."""

    knoten: dict[str, dict[str, Any]]  # alle Knoten der vollen Messung, auch Funktionen
    kanten: set[str]  # Kanten der Strukturansicht und der Funktionsebene
    struktur_kanten: set[str]  # nur Kanten der Strukturansicht (Sprungadresse ``kante=``)
    befunde: dict[str, dict[str, Any]]  # Befunde der Strukturansicht (die Karte kennt nur sie)
    dateien_mit_funktionen: set[str] = field(default_factory=set)

    @classmethod
    def aus(cls, messung: dict[str, Any]) -> Index:
        struktur = strukturansicht(messung)
        knoten = {k["id"]: k for k in messung["knoten"]}
        mit_funktionen = {
            k["id"].removeprefix("funktion:").split("#", 1)[0]
            for k in messung["knoten"]
            if k["art"] == "funktion"
        }
        return cls(
            knoten=knoten,
            kanten={_kid(k) for k in messung["kanten"]},
            struktur_kanten={_kid(k) for k in struktur["kanten"]},
            befunde={b["id"]: b for b in struktur["befunde"]},
            dateien_mit_funktionen=mit_funktionen,
        )

    def ist_funktion(self, knoten_id: str) -> bool:
        k = self.knoten.get(knoten_id)
        return k is not None and k["art"] == "funktion"

    def ist_strukturknoten(self, knoten_id: str) -> bool:
        k = self.knoten.get(knoten_id)
        return knoten_id == SAMMEL or (k is not None and k["art"] != "funktion")

    def bekannt(self, element_id: str) -> bool:
        """Knoten, Kante oder Befund, den die Karte hervorheben kann."""
        return element_id in self.knoten or element_id in self.kanten or element_id in self.befunde

    def datei_hash(self, pfad: str) -> str | None:
        k = self.knoten.get("datei:" + pfad)
        return k.get("hash") if k else None


# ---------------------------------------------------------------- Sprungadressen


def pruefe_ansicht(ansicht: Any, index: Index) -> list[str]:
    """Probleme einer Sprungadresse der Karte (leer, wenn sie passt)."""
    if not isinstance(ansicht, str) or not ansicht.startswith("#") or len(ansicht) < 2:
        return ["ansicht muss eine Sprungadresse sein, die mit # beginnt"]
    try:
        paare = parse_qsl(ansicht[1:], keep_blank_values=True, strict_parsing=True)
    except ValueError:
        return [f"ansicht {ansicht!r} ist nicht lesbar"]
    p: list[str] = []
    werte: dict[str, str] = {}
    for schluessel, wert in paare:
        if schluessel not in _SCHLUESSEL_ANSICHT:
            p.append(f"ansicht: unbekannter Schlüssel {schluessel!r}")
        elif schluessel in werte:
            p.append(f"ansicht: {schluessel} doppelt")
        werte[schluessel] = wert
    if p:
        return p

    def braucht(schluessel: str, wovon: str) -> None:
        if schluessel in werte and wovon not in werte:
            p.append(f"ansicht: {schluessel} nur zusammen mit {wovon}")

    ebene = werte.get("ebene")
    if ebene is not None and ebene not in _EBENEN:
        p.append(f"ansicht: unbekannte ebene {ebene!r}")
    if "knoten" in werte and not index.ist_strukturknoten(werte["knoten"]):
        p.append(f"ansicht: unbekannter Knoten {werte['knoten']}")
    if "befund" in werte and werte["befund"] not in index.befunde:
        p.append(f"ansicht: unbekannter Befund {werte['befund']}")
    if "grenze" in werte:
        befund = index.befunde.get(werte["grenze"])
        if befund is None or befund["regel"] != "markierung-verlassen":
            p.append(f"ansicht: {werte['grenze']} ist keine Grenzkante der Markierungs-Kette")
    if "kante" in werte and werte["kante"] not in index.struktur_kanten:
        p.append(f"ansicht: unbekannte Kante {werte['kante']}")
    for schluessel in ("funktion", "gewaehlt"):
        if schluessel in werte and not index.ist_funktion(werte[schluessel]):
            p.append(f"ansicht: unbekannte Funktion {werte[schluessel]}")
    braucht("weg", "funktion")
    braucht("tiefe", "weg")
    braucht("gewaehlt", "weg")
    if "weg" in werte and werte["weg"] not in ("vor", "rueck"):
        p.append("ansicht: weg muss vor oder rueck sein")
    if "tiefe" in werte and not (
        werte["tiefe"].isdigit() and 1 <= int(werte["tiefe"]) <= TIEFE_MAX
    ):
        p.append(f"ansicht: tiefe muss eine Zahl von 1 bis {TIEFE_MAX} sein")
    if "datei-funktionen" in werte and werte["datei-funktionen"] not in (
        index.dateien_mit_funktionen
    ):
        p.append(f"ansicht: keine Datei mit Funktionen: {werte['datei-funktionen']}")
    if ("von" in werte) != ("nach" in werte):
        p.append("ansicht: von und nach nur zusammen")
    elif "von" in werte:
        pruefe = index.ist_funktion if ebene == "funktion" else index.ist_strukturknoten
        for schluessel in ("von", "nach"):
            if not pruefe(werte[schluessel]):
                p.append(f"ansicht: unbekannter Knoten {werte[schluessel]} ({schluessel})")
    return p


# ---------------------------------------------------------------- Entwurf prüfen


def _nicht_leer(wert: Any) -> bool:
    return isinstance(wert, str) and wert.strip() != ""


def _pruefe_belege(belege: Any, wo: str, index: Index, p: list[str]) -> None:
    if not isinstance(belege, list) or not belege:
        p.append(f"{wo}: belege braucht mindestens einen Beleg")
        return
    for beleg in belege:
        if not isinstance(beleg, dict) or set(beleg) != {"datei", "zeile"}:
            p.append(f"{wo}: Beleg braucht genau datei und zeile")
            continue
        datei, zeile = beleg["datei"], beleg["zeile"]
        if not isinstance(datei, str) or "datei:" + datei not in index.knoten:
            p.append(f"{wo}: unbekannte Datei im Beleg {datei}")
            continue
        if not isinstance(zeile, int) or isinstance(zeile, bool) or zeile < 1:
            p.append(f"{wo}: zeile im Beleg zu {datei} muss eine ganze Zahl ≥ 1 sein")
            continue
        zeilen = index.knoten["datei:" + datei].get("zeilen")
        if isinstance(zeilen, int) and zeile > zeilen:
            p.append(f"{wo}: {datei} hat nur {zeilen} Zeilen (Beleg nennt {zeile})")


def _pruefe_ids(ids: list[str], wo: str, index: Index, p: list[str]) -> None:
    if len(set(ids)) != len(ids):
        p.append(f"{wo} enthält eine Id doppelt")
    for element_id in ids:
        if not index.bekannt(element_id):
            p.append(f"{wo}: unbekannte Id {element_id}")


def _pruefe_sprechtext(objekt: dict[str, Any], wo: str, p: list[str]) -> None:
    if "sprechtext" in objekt and not _nicht_leer(objekt["sprechtext"]):
        p.append(f"{wo}: sprechtext muss ein nicht leerer Text sein")


def _pruefe_stationen(stationen: Any, wo: str, index: Index, p: list[str]) -> None:
    if not isinstance(stationen, list) or not STATIONEN_MIN <= len(stationen) <= STATIONEN_MAX:
        p.append(f"{wo}: stationen braucht {STATIONEN_MIN} bis {STATIONEN_MAX} Einträge als Liste")
        return
    ids: list[str] = []
    for nr, station in enumerate(stationen, 1):
        wo_s = f"{wo}.stationen[{nr}]"
        if not isinstance(station, dict):
            p.append(f"{wo_s}: kein Objekt")
            continue
        for schluessel in sorted(set(station) - _FELDER_STATION):
            p.append(f"{wo_s}: unbekannter Schlüssel {schluessel!r}")
        if not isinstance(station.get("id"), str):
            p.append(f"{wo_s}: braucht id")
        else:
            ids.append(station["id"])
        if not _nicht_leer(station.get("text")):
            p.append(f"{wo_s}: braucht text")
        _pruefe_sprechtext(station, wo_s, p)
    _pruefe_ids(ids, f"{wo}: stationen", index, p)


def _pruefe_schritt(schritt: Any, nr: int, index: Index, p: list[str]) -> None:
    wo = f"schritte[{nr}]"
    if not isinstance(schritt, dict):
        p.append(f"{wo}: kein Objekt")
        return
    for schluessel in sorted(set(schritt) - _FELDER_SCHRITT):
        p.append(f"{wo}: unbekannter Schlüssel {schluessel!r}")
    mit_stationen = "stationen" in schritt
    # Mit Stationen ist text die Einleitung und darf fehlen; hervorheben ebenso.
    pflicht = ("titel",) if mit_stationen else ("titel", "text")
    for feld in pflicht:
        if not _nicht_leer(schritt.get(feld)):
            p.append(f"{wo}: braucht {feld}")
    if mit_stationen and "text" in schritt and not _nicht_leer(schritt["text"]):
        p.append(f"{wo}: text muss ein nicht leerer Text sein")
    _pruefe_sprechtext(schritt, wo, p)
    p.extend(f"{wo}: {problem}" for problem in pruefe_ansicht(schritt.get("ansicht"), index))
    hervorheben = schritt.get("hervorheben")
    if hervorheben is None and mit_stationen:
        pass
    elif (
        not isinstance(hervorheben, list)
        or not HERVORHEBEN_MIN <= len(hervorheben) <= HERVORHEBEN_MAX
        or not all(isinstance(i, str) for i in hervorheben)
    ):
        p.append(f"{wo}: hervorheben braucht {HERVORHEBEN_MIN} bis {HERVORHEBEN_MAX} Ids als Liste")
    else:
        _pruefe_ids(hervorheben, f"{wo}: hervorheben", index, p)
    if mit_stationen:
        _pruefe_stationen(schritt["stationen"], wo, index, p)
    _pruefe_belege(schritt.get("belege"), wo, index, p)


def _pruefe_begriffe(begriffe: Any, p: list[str]) -> None:
    if not isinstance(begriffe, list) or not 1 <= len(begriffe) <= BEGRIFFE_MAX:
        p.append(f"begriffe: 1 bis {BEGRIFFE_MAX} Einträge als Liste")
        return
    woerter: list[str] = []
    for nr, begriff in enumerate(begriffe, 1):
        wo = f"begriffe[{nr}]"
        if not isinstance(begriff, dict):
            p.append(f"{wo}: kein Objekt")
            continue
        for schluessel in sorted(set(begriff) - _FELDER_BEGRIFF):
            p.append(f"{wo}: unbekannter Schlüssel {schluessel!r}")
        for feld in ("wort", "erklaerung"):
            if not _nicht_leer(begriff.get(feld)):
                p.append(f"{wo}: braucht {feld}")
        _pruefe_sprechtext(begriff, wo, p)
        if isinstance(begriff.get("wort"), str):
            woerter.append(begriff["wort"].strip().casefold())
    if len(set(woerter)) != len(woerter):
        p.append("begriffe: ein Wort steht doppelt")


def pruefe_entwurf(entwurf: Any, messung: dict[str, Any]) -> list[str]:
    """Liste aller Probleme einer Führung; leer, wenn alles passt."""
    if not isinstance(entwurf, dict):
        return ["Entwurf ist kein JSON-Objekt"]
    index = Index.aus(messung)
    p: list[str] = []
    if entwurf.get("schema", SCHEMA_FUEHRUNG) != SCHEMA_FUEHRUNG:
        p.append(f"schema {entwurf.get('schema')!r} wird nicht unterstützt")
    for schluessel in sorted(set(entwurf) - _FELDER):
        p.append(f"unbekannter Schlüssel {schluessel!r}")
    name = entwurf.get("name")
    if not isinstance(name, str) or not NAME_MUSTER.fullmatch(name):
        p.append("name: Kleinbuchstaben, Ziffern und - (etwa stift-bis-strich)")
    for feld in ("titel", "frage"):
        if not _nicht_leer(entwurf.get(feld)):
            p.append(f"braucht {feld}")
    if "zielgruppe" in entwurf and entwurf["zielgruppe"] not in ZIELGRUPPEN:
        p.append("zielgruppe: anfaenger oder erfahren")
    if "begriffe" in entwurf:
        _pruefe_begriffe(entwurf["begriffe"], p)
    schritte = entwurf.get("schritte")
    if not isinstance(schritte, list) or not SCHRITTE_MIN <= len(schritte) <= SCHRITTE_MAX:
        p.append(f"schritte: {SCHRITTE_MIN} bis {SCHRITTE_MAX} Schritte als Liste")
        schritte = schritte if isinstance(schritte, list) else []
    for nr, schritt in enumerate(schritte, 1):
        _pruefe_schritt(schritt, nr, index, p)
    return p


# ---------------------------------------------------------------- Übernehmen


class EntwurfFehler(Exception):
    """Die Führung passt nicht zur Messung; nichts wird geschrieben. Exit-Code 2."""

    def __init__(self, probleme: list[str]) -> None:
        super().__init__(f"{len(probleme)} Problem(e) in der Führung")
        self.probleme = probleme


def ids_des_schritts(schritt: dict[str, Any]) -> list[str]:
    """Ids aus ``hervorheben`` und aus ``stationen``, ohne Wiederholung, in dieser Reihenfolge."""
    ids: list[str] = []
    hervorheben = schritt.get("hervorheben")
    for element_id in hervorheben if isinstance(hervorheben, list) else []:
        if isinstance(element_id, str) and element_id not in ids:
            ids.append(element_id)
    stationen = schritt.get("stationen")
    for station in stationen if isinstance(stationen, list) else []:
        element_id = station.get("id") if isinstance(station, dict) else None
        if isinstance(element_id, str) and element_id not in ids:
            ids.append(element_id)
    return ids


def _hat_hash(index: Index, element_id: str) -> bool:
    k = index.knoten.get(element_id)
    return k is not None and k["art"] in ARTEN_MIT_HASH and isinstance(k.get("hash"), str)


def hashes_des_schritts(schritt: dict[str, Any], index: Index) -> dict[str, str]:
    """Hashes der Dateien und Funktionen aus ``hervorheben`` und ``stationen`` und der Dateien aus
    ``belege``. Module, Pakete und Ordner sind nur ein Ort (seit A10b); Kanten, Befunde und Knoten
    ohne ``hash`` (implizite Konstruktoren) fehlen."""
    hashes: dict[str, str] = {}
    for element_id in ids_des_schritts(schritt):
        if _hat_hash(index, element_id):
            hashes[element_id] = index.knoten[element_id]["hash"]
    for beleg in schritt["belege"]:
        wert = index.datei_hash(beleg["datei"])
        if isinstance(wert, str):
            hashes["datei:" + beleg["datei"]] = wert
    return dict(sorted(hashes.items()))


def _ohne_leer(objekt: dict[str, Any], felder: tuple[str, ...]) -> dict[str, Any]:
    return {f: objekt[f] for f in felder if f in objekt}


def uebernimm(entwurf: Any, messung: dict[str, Any]) -> dict[str, Any]:
    """Geprüfte Führung mit eingesetzten Hashes; ``EntwurfFehler`` bei Problemen.

    Optionale Felder (``zielgruppe``, ``begriffe``, ``stationen``, ``sprechtext``) stehen nur in der
    Ausgabe, wenn der Entwurf sie hat; eine Führung im Format von A10 bleibt so unverändert."""
    probleme = pruefe_entwurf(entwurf, messung)
    if probleme:
        raise EntwurfFehler(probleme)
    index = Index.aus(messung)
    schritte = []
    for s in entwurf["schritte"]:
        schritt: dict[str, Any] = {
            "ansicht": s["ansicht"],
            "belege": [{"datei": b["datei"], "zeile": b["zeile"]} for b in s["belege"]],
            "hashes": hashes_des_schritts(s, index),
            "titel": s["titel"],
        }
        if "hervorheben" in s:
            schritt["hervorheben"] = list(s["hervorheben"])
        schritt.update(_ohne_leer(s, ("text", "sprechtext")))
        if "stationen" in s:
            schritt["stationen"] = [
                _ohne_leer(st, ("id", "text", "sprechtext")) for st in s["stationen"]
            ]
        schritte.append(dict(sorted(schritt.items())))
    fuehrung: dict[str, Any] = {
        "frage": entwurf["frage"],
        "name": entwurf["name"],
        "schema": SCHEMA_FUEHRUNG,
        "schritte": schritte,
        "titel": entwurf["titel"],
    }
    if "zielgruppe" in entwurf:
        fuehrung["zielgruppe"] = entwurf["zielgruppe"]
    if "begriffe" in entwurf:
        fuehrung["begriffe"] = [
            _ohne_leer(b, ("wort", "erklaerung", "sprechtext")) for b in entwurf["begriffe"]
        ]
    return dict(sorted(fuehrung.items()))


# ---------------------------------------------------------------- Lesen und Stand


def lies_fuehrung(pfad: Path) -> dict[str, Any]:
    try:
        daten = json.loads(pfad.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError) as fehler:
        raise FuehrungsFehler(f"{pfad.name}: nicht lesbar ({fehler})") from fehler
    except json.JSONDecodeError as fehler:
        raise FuehrungsFehler(f"{pfad.name}: kein gültiges JSON ({fehler})") from fehler
    if not isinstance(daten, dict) or daten.get("schema") != SCHEMA_FUEHRUNG:
        schema = daten.get("schema") if isinstance(daten, dict) else None
        raise FuehrungsFehler(
            f"{pfad.name}: schema {schema!r} wird nicht unterstützt (erwartet {SCHEMA_FUEHRUNG})"
        )
    if not isinstance(daten.get("schritte"), list) or not isinstance(daten.get("name"), str):
        raise FuehrungsFehler(f"{pfad.name}: name oder schritte fehlen")
    return daten


def lies_fuehrungen(ordner: Path) -> tuple[list[dict[str, Any]], list[str]]:
    """Alle Führungen im Ordner, nach Name sortiert, und Warnungen zu unlesbaren Dateien."""
    fuehrungen: list[dict[str, Any]] = []
    warnungen: list[str] = []
    if not ordner.is_dir():
        return fuehrungen, warnungen
    for pfad in sorted(ordner.glob("*.json")):
        try:
            daten = lies_fuehrung(pfad)
        except FuehrungsFehler as fehler:
            warnungen.append(str(fehler))
            continue
        if daten["name"] != pfad.stem:
            warnungen.append(f"{pfad.name}: name {daten['name']!r} passt nicht zum Dateinamen")
            continue
        fuehrungen.append(daten)
    fuehrungen.sort(key=lambda f: f["name"])
    return fuehrungen, warnungen


def stand_des_schritts(schritt: Any, index: Index) -> tuple[str, list[str]]:
    """``ok``, ``veraltet`` oder ``kaputt`` mit Gründen.

    Kaputt: eine Id aus ``hervorheben``, eine Datei aus ``belege`` oder ein Teil der Sprungadresse
    fehlt in der Messung. Veraltet: ein gespeicherter Hash stimmt nicht mehr.
    """
    if not isinstance(schritt, dict):
        return STAND_KAPUTT, ["Schritt ist kein Objekt"]
    gruende: list[str] = list(pruefe_ansicht(schritt.get("ansicht"), index))
    hervorheben = schritt.get("hervorheben")
    for element_id in hervorheben if isinstance(hervorheben, list) else []:
        if not isinstance(element_id, str):
            gruende.append(f"Id fehlt: {element_id}")
    for element_id in ids_des_schritts(schritt):
        if not index.bekannt(element_id):
            gruende.append(f"Id fehlt: {element_id}")
    belege = schritt.get("belege")
    for beleg in belege if isinstance(belege, list) else []:
        datei = beleg.get("datei") if isinstance(beleg, dict) else None
        if not isinstance(datei, str) or "datei:" + datei not in index.knoten:
            gruende.append(f"Datei fehlt: {datei}")
    if gruende:
        return STAND_KAPUTT, gruende
    hashes = schritt.get("hashes")
    for element_id, wert in sorted((hashes if isinstance(hashes, dict) else {}).items()):
        k = index.knoten.get(element_id)
        if k is None:
            # Ein Beleg kann auf eine Datei zeigen, die nicht in hervorheben steht.
            gruende.append(f"Id fehlt: {element_id}")
        elif k["art"] not in ARTEN_MIT_HASH:
            # Führungen aus A10 tragen noch Gruppen-Hashes; Module und Pakete sind nur ein Ort.
            continue
        elif k.get("hash") != wert:
            gruende.append(f"geändert: {element_id}")
    if any(g.startswith("Id fehlt") for g in gruende):
        return STAND_KAPUTT, gruende
    return (STAND_VERALTET if gruende else STAND_OK), gruende


def gesamtstand(staende: list[str]) -> str:
    if STAND_KAPUTT in staende:
        return STAND_KAPUTT
    return STAND_VERALTET if STAND_VERALTET in staende else STAND_OK


@dataclass
class Stand:
    name: str
    titel: str
    stand: str
    schritte: list[tuple[str, list[str]]]  # je Schritt (Stand, Gründe)


def stand_der_fuehrung(fuehrung: dict[str, Any], index: Index) -> Stand:
    schritte = [stand_des_schritts(s, index) for s in fuehrung["schritte"]]
    titel = fuehrung.get("titel")
    return Stand(
        name=fuehrung["name"],
        titel=titel if isinstance(titel, str) else fuehrung["name"],
        stand=gesamtstand([s for s, _ in schritte]),
        schritte=schritte,
    )


def _text_oder_leer(objekt: dict[str, Any], feld: str) -> str:
    wert = objekt.get(feld)
    return wert if isinstance(wert, str) else ""


def _liste(objekt: dict[str, Any], feld: str) -> list[Any]:
    wert = objekt.get(feld)
    return wert if isinstance(wert, list) else []


def fuer_karte(fuehrungen: list[dict[str, Any]], messung: dict[str, Any]) -> list[dict[str, Any]]:
    """Eingebetteter Block der Karte: je Führung Titel, Frage, Begriffe und Schritte mit ``stand``.

    Leere Felder werden zu ``""`` bzw. ``[]``; so braucht die Karte keine Sonderfälle."""
    index = Index.aus(messung)
    block = []
    for f in fuehrungen:
        schritte = []
        for s in f["schritte"]:
            stand, _ = stand_des_schritts(s, index)
            if not isinstance(s, dict):
                s = {}
            schritte.append(
                {
                    "ansicht": _text_oder_leer(s, "ansicht"),
                    "belege": [b for b in _liste(s, "belege") if isinstance(b, dict)],
                    "hervorheben": [i for i in _liste(s, "hervorheben") if isinstance(i, str)],
                    "sprechtext": _text_oder_leer(s, "sprechtext"),
                    "stand": stand,
                    "stationen": [
                        {
                            "id": st["id"],
                            "sprechtext": _text_oder_leer(st, "sprechtext"),
                            "text": _text_oder_leer(st, "text"),
                        }
                        for st in _liste(s, "stationen")
                        if isinstance(st, dict) and isinstance(st.get("id"), str)
                    ],
                    "text": _text_oder_leer(s, "text"),
                    "titel": _text_oder_leer(s, "titel"),
                }
            )
        block.append(
            {
                "begriffe": [
                    {
                        "erklaerung": _text_oder_leer(b, "erklaerung"),
                        "sprechtext": _text_oder_leer(b, "sprechtext"),
                        "wort": b["wort"],
                    }
                    for b in _liste(f, "begriffe")
                    if isinstance(b, dict) and isinstance(b.get("wort"), str)
                ],
                "frage": _text_oder_leer(f, "frage"),
                "name": f["name"],
                "schritte": schritte,
                "stand": gesamtstand([s["stand"] for s in schritte]),
                "titel": f.get("titel") if isinstance(f.get("titel"), str) else f["name"],
                "zielgruppe": f.get("zielgruppe") if f.get("zielgruppe") in ZIELGRUPPEN else "",
            }
        )
    return block


# ---------------------------------------------------------------- Warnungen zur Sichtbarkeit

GRENZE_KAESTEN = 150  # wie GRENZE_KAESTEN in karte.js
_WEG_ARTEN = frozenset({"ruft", "lesen", "schreiben"})
_ZUGRIFFE = frozenset({"lesen", "schreiben"})


def weg_erreichbar(messung: dict[str, Any], start: str, vor: bool, tiefe: int) -> set[str]:
    """Funktions-Ids im Wirkungsweg der Karte (``#funktion=…&weg=…&tiefe=…``).

    Dieselbe Breitensuche wie ``suche`` und ``berechneWeg`` in ``karte.js`` mit den Schaltern beim
    Öffnen einer Sprungadresse: unsichere Kanten aus, Tests aus, Lesezugriffe nur ab einer
    markierten Start-Funktion; höchstens ``GRENZE_KAESTEN`` Kästen (Tiefe wird verringert, sonst
    die ersten nach Stufe und Id)."""
    block = funktionsblock(messung)
    if block is None:
        return set()
    f = {name: i for i, name in enumerate(block["felder"])}
    test_bit, markiert_bit = block["merkmale"]["test"], block["merkmale"]["markiert"]
    ids = [
        "funktion:" + block["dateien"][z[f["datei"]]] + "#" + z[f["kurz"]]
        for z in block["funktionen"]
    ]
    nr = {i: n for n, i in enumerate(ids)}
    if start not in nr:
        return set()
    test = [bool(z[f["merkmale"]] & test_bit) for z in block["funktionen"]]
    raus: list[list[tuple[int, int, str, bool]]] = [[] for _ in ids]
    rein: list[list[tuple[int, int, str, bool]]] = [[] for _ in ids]
    for v, n, a, s, *_ in block["kanten"]:
        k = (v, n, block["arten"][a], bool(s))
        raus[v].append(k)
        rein[n].append(k)
    start_nr = nr[start]
    lesen = bool(block["funktionen"][start_nr][f["merkmale"]] & markiert_bit)

    def sichtbar(k: tuple[int, int, str, bool]) -> bool:
        return (lesen or k[2] not in _ZUGRIFFE) and k[3] and not test[k[0]]

    def schritte(i: int) -> list[int]:
        liste = raus[i] if vor else rein[i]
        return [k[1] if vor else k[0] for k in liste if k[2] in _WEG_ARTEN and sichtbar(k)]

    def erweiterung(i: int) -> list[int]:
        liste = rein[i] if vor else raus[i]
        return [
            k[0] if vor else k[1]
            for k in liste
            if k[2] in ("ueberschreibt", "actual") and k[3] and not test[k[0]]
        ]

    def suche(t: int) -> dict[int, int]:
        stufe = {start_nr: 0}

        def erweitere(liste: list[int], d: int) -> None:
            j = 0
            while j < len(liste):
                for ziel in erweiterung(liste[j]):
                    if ziel not in stufe:
                        stufe[ziel] = d
                        liste.append(ziel)
                j += 1

        rand = [start_nr]
        if not vor:
            erweitere(rand, 0)
        for d in range(t):
            if not rand:
                break
            neu: list[int] = []
            for x in sorted(rand):
                for ziel in schritte(x):
                    if ziel not in stufe:
                        stufe[ziel] = d + 1
                        neu.append(ziel)
            erweitere(neu, d + 1)
            rand = neu
        return stufe

    stufe = suche(tiefe)
    while len(stufe) > GRENZE_KAESTEN and tiefe > 1:
        tiefe -= 1
        stufe = suche(tiefe)
    if len(stufe) > GRENZE_KAESTEN:
        behalten = sorted(stufe, key=lambda i: (stufe[i], ids[i]))[:GRENZE_KAESTEN]
        stufe = {i: stufe[i] for i in behalten}
    return {ids[i] for i in stufe}


def _ebene_der_ansicht(werte: dict[str, str], index: Index) -> str:
    """Ebene, die die Karte für eine Sprungadresse ohne ``weg`` zeigt."""
    if werte.get("ebene") == "funktion" or {"funktion", "datei-funktionen", "grenze"} & set(werte):
        return "funktion"
    if "ebene" in werte:
        return werte["ebene"]
    if "befund" in werte:
        beleg = index.befunde[werte["befund"]].get("beleg", {})
        return beleg.get("ebene", "modul") if isinstance(beleg, dict) else "modul"
    for schluessel in ("knoten", "von"):
        if schluessel in werte:
            return _ebene_des_knotens(werte[schluessel], index) or "modul"
    enden = _kanten_enden(werte.get("kante", ""))
    if enden is not None:
        return _ebene_des_knotens(enden[0], index) or "modul"
    return "modul"


def _ebene_des_knotens(knoten_id: str, index: Index) -> str | None:
    if knoten_id == SAMMEL:
        return "modul"
    k = index.knoten.get(knoten_id)
    if k is None:
        return None
    return {"modul": "modul", "ordner": "modul", "paket": "paket"}.get(k["art"], k["art"])


# Knotenarten, die eine Ebene als eigenen Kasten (oder Rahmen) zeigt.
_ARTEN_JE_EBENE = {
    "modul": frozenset({"modul", "ordner"}),
    "paket": frozenset({"modul", "ordner", "paket"}),
    "datei": frozenset({"modul", "ordner", "paket", "datei"}),
    "funktion": frozenset({"datei", "funktion"}),
}


def _auf_ebene(element_id: str, ebene: str, index: Index) -> bool:
    if element_id == SAMMEL:
        return ebene == "modul"
    if element_id in index.knoten:
        return index.knoten[element_id]["art"] in _ARTEN_JE_EBENE.get(ebene, frozenset())
    if element_id in index.befunde:
        b = index.befunde[element_id]
        beleg = b.get("beleg", {})
        if b.get("regel") == "markierung-verlassen":
            return ebene == "funktion"
        return isinstance(beleg, dict) and beleg.get("ebene", ebene) == ebene
    if element_id.startswith("kante:"):
        teile = _kanten_enden(element_id)
        return teile is not None and all(_auf_ebene(t, ebene, index) for t in teile)
    return True


def _kanten_enden(kanten_id: str) -> tuple[str, str] | None:
    m = re.fullmatch(r"kante:[^:]+:(.+?)->(.+?)(?::(?:produktiv|test))?", kanten_id)
    return (m.group(1), m.group(2)) if m else None


def _im_weg(element_id: str, sichtbar: set[str], index: Index) -> bool:
    """Zeigt ein Wirkungsweg mit den Funktionen ``sichtbar`` die Id (auch als Rahmen der Datei)?"""
    if element_id in sichtbar or element_id in {dateiknoten_der_funktion(i) for i in sichtbar}:
        return True
    b = index.befunde.get(element_id)
    if b is not None and b.get("regel") == "markierung-verlassen":
        return {b["beleg"]["von"], b["beleg"]["nach"]} <= sichtbar
    enden = _kanten_enden(element_id) if element_id.startswith("kante:") else None
    return enden is not None and set(enden) <= sichtbar


def warnungen(entwurf: dict[str, Any], messung: dict[str, Any]) -> list[str]:
    """Ids aus ``hervorheben`` und ``stationen``, die die Ansicht ihres Schritts nicht zeigt.

    Bei ``weg=`` dieselbe Breitensuche wie in der Karte, sonst: Kommt die Art der Id auf der Ebene
    der Ansicht als eigener Kasten vor? Nur Warnungen; ``uebernehmen`` schreibt trotzdem."""
    index = Index.aus(messung)
    hinweise: list[str] = []
    for nr, s in enumerate(entwurf.get("schritte", []), 1):
        werte = dict(parse_qsl(s["ansicht"][1:], keep_blank_values=True))
        if "weg" in werte:
            tiefe = int(werte.get("tiefe", "3"))
            sichtbar = weg_erreichbar(messung, werte["funktion"], werte["weg"] == "vor", tiefe)
            for i in ids_des_schritts(s):
                if not _im_weg(i, sichtbar, index):
                    hinweise.append(
                        f"schritte[{nr}]: {i} ist im Wirkungsweg der Ansicht nicht erreichbar"
                    )
            continue
        ebene = _ebene_der_ansicht(werte, index)
        for i in ids_des_schritts(s):
            if not _auf_ebene(i, ebene, index):
                hinweise.append(f"schritte[{nr}]: {i} kommt auf der Ebene {ebene} nicht vor")
    return hinweise


def dateiknoten_der_funktion(funktions_id: str) -> str:
    return "datei:" + funktions_id.removeprefix("funktion:").split("#", 1)[0]
