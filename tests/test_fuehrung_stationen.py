"""Führungen mit Stationen, Begriffen, Sprechtexten und Zielgruppe (A10b).

Beispiel: ``tests/beispiele/mini_aufrufe/docs/daidalos/entwurf-stationen.json`` (4 Schritte,
3 Begriffe), übernommen als Golden ``tests/erwartet/mini_aufrufe.fuehrung-stationen.json``. Die
Golden aus A10 (``mini_aufrufe.fuehrung-a10.json``, mit Gruppen-Hashes) bleibt gültig.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

import pytest

from conftest import BEISPIELE, ERWARTET
from daidalos.cli import main
from daidalos.fuehrung import STANDARD_AUSSPRACHE, aussprache, warnungen, weg_erreichbar
from daidalos.konfiguration import KonfigurationsFehler, lade_konfiguration

NAME = "strich-in-stationen"
AUFRUFE = "kern/src/commonMain/kotlin/de/beispiel/aufrufe/"
ZEICHNE_ALLES = "funktion:" + AUFRUFE + "Werkzeug.kt#zeichneAlles/1"
ZEICHNE = "funktion:" + AUFRUFE + "Strich.kt#Strich.zeichne/1"
FAKULTAET = "funktion:" + AUFRUFE + "Werkzeug.kt#fakultaet/1"
BEDIENE = "funktion:app/src/main/kotlin/de/beispiel/app/Bedienung.kt#bediene/1"
WERKZEUG = "datei:" + AUFRUFE + "Werkzeug.kt"
ENTWURF = BEISPIELE / "mini_aufrufe" / "docs" / "daidalos" / "entwurf-stationen.json"


@pytest.fixture
def ziel(tmp_path: Path) -> Path:
    ziel = tmp_path / "mini_aufrufe"
    shutil.copytree(BEISPIELE / "mini_aufrufe", ziel)
    assert main(["scan", str(ziel)]) == 0
    return ziel


def _entwurf() -> dict[str, Any]:
    return json.loads(ENTWURF.read_text(encoding="utf-8"))


def _messung(ziel: Path) -> dict[str, Any]:
    return json.loads((ziel / "docs/daidalos/daidalos.json").read_text(encoding="utf-8"))


def _uebernimm(ziel: Path, entwurf: dict[str, Any]) -> int:
    datei = ziel / "entwurf.json"
    datei.write_text(json.dumps(entwurf, ensure_ascii=False), encoding="utf-8")
    return main(["fuehrung", "uebernehmen", str(datei), str(ziel)])


def _fuehrung(ziel: Path, name: str = NAME) -> Path:
    return ziel / "docs/daidalos/fuehrungen" / f"{name}.json"


# ---------------------------------------------------------------- Format


def test_uebernehmen_golden_mit_stationen(ziel: Path, aktualisiere_golden: bool) -> None:
    assert _uebernimm(ziel, _entwurf()) == 0
    golden = ERWARTET / "mini_aufrufe.fuehrung-stationen.json"
    if aktualisiere_golden:
        golden.write_bytes(_fuehrung(ziel).read_bytes())
    assert _fuehrung(ziel).read_bytes() == golden.read_bytes()
    daten = json.loads(_fuehrung(ziel).read_text(encoding="utf-8"))
    assert daten["zielgruppe"] == "anfaenger"
    assert [b["wort"] for b in daten["begriffe"]] == ["Modul", "Funktion", "Thread"]
    assert daten["begriffe"][2]["sprechtext"].startswith("Ein Arbeitsfaden")
    zweiter, dritter = daten["schritte"][1:3]
    assert "hervorheben" not in zweiter and "text" not in zweiter
    assert zweiter["stationen"][0]["sprechtext"].startswith("Die Funktion, die alles zeichnet")
    assert dritter["sprechtext"].startswith("Danach rechnet die Funktion")


def test_hash_je_station_und_modul_nur_als_ort(ziel: Path) -> None:
    assert _uebernimm(ziel, _entwurf()) == 0
    daten = json.loads(_fuehrung(ziel).read_text(encoding="utf-8"))
    hashes = {k["id"]: k.get("hash") for k in _messung(ziel)["knoten"]}
    erster, zweiter, dritter = (s["hashes"] for s in daten["schritte"][:3])
    # Module sind ein Ort: kein Hash; nur die Datei des Belegs
    assert list(erster) == ["datei:app/src/main/kotlin/de/beispiel/app/Haupt.kt"]
    # Jede Station mit Hash (Funktionen), Kanten ohne; dazu die Datei des Belegs
    assert zweiter == dict(
        sorted(
            {
                ZEICHNE_ALLES: hashes[ZEICHNE_ALLES],
                ZEICHNE: hashes[ZEICHNE],
                WERKZEUG: hashes[WERKZEUG],
            }.items()
        )
    )
    assert dritter[FAKULTAET] == hashes[FAKULTAET]


@pytest.mark.parametrize(
    ("aendere", "meldung"),
    [
        (
            lambda e: e["schritte"][0]["stationen"].extend([e["schritte"][0]["stationen"][0]] * 6),
            "1 bis 6 Einträge",
        ),
        (lambda e: e["schritte"][0].update(stationen=[]), "1 bis 6 Einträge"),
        (lambda e: e["schritte"][0]["stationen"][0].update(id="modul::fehlt"), "unbekannte Id"),
        (lambda e: e["schritte"][0]["stationen"][1].update(id="modul::app"), "doppelt"),
        (lambda e: e["schritte"][0]["stationen"][0].pop("text"), "braucht text"),
        (lambda e: e["schritte"][0]["stationen"][0].update(zoom=2), "unbekannter Schlüssel 'zoom'"),
        (lambda e: e["schritte"][1]["stationen"][0].update(sprechtext=" "), "sprechtext"),
        (lambda e: e["schritte"][3].pop("text"), "braucht text"),
        (lambda e: e["schritte"][3].pop("hervorheben"), "hervorheben braucht"),
        (lambda e: e.update(zielgruppe="kinder"), "zielgruppe"),
        (lambda e: e.update(begriffe=[]), "begriffe: 1 bis"),
        (lambda e: e["begriffe"][0].pop("erklaerung"), "braucht erklaerung"),
        (lambda e: e["begriffe"].append({"wort": "modul", "erklaerung": "x"}), "doppelt"),
    ],
)
def test_fehler_ergeben_exit_2(
    ziel: Path, aendere: Any, meldung: str, capsys: pytest.CaptureFixture[str]
) -> None:
    entwurf = _entwurf()
    aendere(entwurf)
    assert _uebernimm(ziel, entwurf) == 2
    fehler = capsys.readouterr().err
    assert "nichts geschrieben" in fehler and meldung in fehler
    assert not _fuehrung(ziel).exists()


# ---------------------------------------------------------------- Warnungen


def test_warnung_bei_unerreichbarer_id_im_wegmodus(
    ziel: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    entwurf = _entwurf()
    entwurf["schritte"][1]["stationen"].append({"id": BEDIENE, "text": "Gibt es hier nicht."})
    assert _uebernimm(ziel, entwurf) == 0  # nur eine Warnung
    fehler = capsys.readouterr().err
    assert f"Warnung: schritte[2]: {BEDIENE} ist im Wirkungsweg der Ansicht nicht erreichbar" in (
        fehler
    )
    assert fehler.count("Warnung") == 1
    assert _fuehrung(ziel).exists()


def test_warnung_bei_id_auf_anderer_ebene(ziel: Path, capsys: pytest.CaptureFixture[str]) -> None:
    entwurf = _entwurf()
    entwurf["schritte"][0]["stationen"].append({"id": WERKZEUG, "text": "Eine Datei."})
    assert _uebernimm(ziel, entwurf) == 0
    assert f"schritte[1]: {WERKZEUG} kommt auf der Ebene modul nicht vor" in capsys.readouterr().err


def test_ohne_warnung_fuer_das_beispiel(ziel: Path) -> None:
    for pfad in (ENTWURF, ENTWURF.with_name("entwurf-fuehrung.json")):
        assert warnungen(json.loads(pfad.read_text(encoding="utf-8")), _messung(ziel)) == []


def test_breitensuche_wie_in_der_karte(ziel: Path) -> None:
    messung = _messung(ziel)
    vor = weg_erreichbar(messung, ZEICHNE_ALLES, True, 1)
    assert ZEICHNE in vor and FAKULTAET in vor and BEDIENE not in vor
    assert weg_erreichbar(messung, ZEICHNE_ALLES, True, 1) < weg_erreichbar(
        messung, ZEICHNE_ALLES, True, 2
    )
    rueck = weg_erreichbar(messung, ZEICHNE, False, 2)
    assert ZEICHNE_ALLES in rueck and ZEICHNE in rueck
    assert weg_erreichbar(messung, "funktion:gibt/es#nicht/0", True, 3) == set()


# ---------------------------------------------------------------- Rückwärtskompatibel


def test_fuehrung_aus_a10_bleibt_gueltig(ziel: Path, capsys: pytest.CaptureFixture[str]) -> None:
    ordner = ziel / "docs/daidalos/fuehrungen"
    ordner.mkdir(parents=True)
    alt = ERWARTET / "mini_aufrufe.fuehrung-a10.json"
    shutil.copy(alt, ordner / "vom-aufruf-zum-strich.json")
    assert "modul::kern" in json.loads(alt.read_text(encoding="utf-8"))["schritte"][0]["hashes"]
    assert main(["fuehrung", "pruefen", str(ziel)]) == 0
    # Eine Änderung in einer Datei des Kerns ändert den Gruppen-Hash: Schritt 1 bleibt ok.
    strich = ziel / AUFRUFE / "Strich.kt"
    strich.write_text(
        strich.read_text(encoding="utf-8").replace("this.male(2)", "this.male(3)"), "utf-8"
    )
    assert main(["scan", str(ziel)]) == 0
    capsys.readouterr()
    assert main(["fuehrung", "pruefen", str(ziel)]) == 1
    text = capsys.readouterr().out
    assert "Schritt 1 " not in text and "Schritt 4 veraltet" in text
    assert main(["render", str(ziel)]) == 0


def test_einbettung_mit_stationen_und_aussprache(ziel: Path) -> None:
    (ziel / "daidalos.toml").write_text(
        '[projekt]\nname = "Aufrufe"\n\n'
        '[fuehrung.aussprache]\n"Kern" = "Kärn"\n"Thread" = "Fred"\n',
        encoding="utf-8",
    )
    assert _uebernimm(ziel, _entwurf()) == 0
    assert main(["render", str(ziel)]) == 0
    html = (ziel / "docs/daidalos/karte.html").read_text(encoding="utf-8")

    def block(name: str) -> Any:
        roh = html.split(f'<script type="application/json" id="{name}">', 1)[1]
        return json.loads(roh.split("</script>", 1)[0])

    f = block("daidalos-fuehrungen")[0]
    assert f["zielgruppe"] == "anfaenger"
    assert f["begriffe"][0] == {
        "erklaerung": f["begriffe"][0]["erklaerung"],
        "sprechtext": "",
        "wort": "Modul",
    }
    assert [len(s["stationen"]) for s in f["schritte"]] == [2, 3, 1, 0]
    assert f["schritte"][1]["text"] == "" and f["schritte"][1]["hervorheben"] == []
    tabelle = block("daidalos-einstellungen")["aussprache"]
    assert tabelle["Kern"] == "Kärn"
    assert tabelle["Thread"] == "Fred"  # eigene Einträge überschreiben die Standardtabelle
    assert tabelle["Queue"] == STANDARD_AUSSPRACHE["Queue"]


def test_ohne_fuehrungen_keine_aussprache_in_der_karte(ziel: Path) -> None:
    assert main(["render", str(ziel)]) == 0
    html = (ziel / "docs/daidalos/karte.html").read_text(encoding="utf-8")
    assert '"aussprache"' not in html


# ---------------------------------------------------------------- Aussprache


def test_aussprache_aus_der_konfiguration(tmp_path: Path) -> None:
    pfad = tmp_path / "daidalos.toml"
    pfad.write_text('[fuehrung.aussprache]\n"Buffer" = "Baffer"\n', encoding="utf-8")
    k = lade_konfiguration(pfad)
    assert k.fuehrung.aussprache == (("Buffer", "Baffer"),)
    assert aussprache(k.fuehrung.aussprache)["Buffer"] == "Baffer"
    pfad.write_text('[fuehrung.aussprache]\n"Buffer" = 3\n', encoding="utf-8")
    with pytest.raises(KonfigurationsFehler, match="aussprache"):
        lade_konfiguration(pfad)


def test_standardtabelle_steht_im_datenformat() -> None:
    doku = (Path(__file__).parents[1] / "docs/datenformat.md").read_text(encoding="utf-8")
    for wort, ersatz in STANDARD_AUSSPRACHE.items():
        assert f"| `{wort}` | `{ersatz}` |" in doku, wort
