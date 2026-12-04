"""Browser-Probe der Führungen mit Stationen und Kamerafahrt (A10b) an ``mini_aufrufe``.

Wie ``test_browser_fuehrung.py`` nur mit Playwright und Chromium, sonst übersprungen. Führung:
``entwurf-stationen.json`` (Vorab mit drei Begriffen; Schritt 1 Überblick + 2 Stationen auf der
Modulebene; Schritt 2 drei Stationen im Wirkungsweg; Schritt 3 gleiche Ansicht, Überblick + 1
Station; Schritt 4 Dateiebene ohne Stationen mit zwei weit verteilten Ids).
"""

from __future__ import annotations

import json
import shutil
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from conftest import BEISPIELE, js
from daidalos.cli import main
from daidalos.fuehrung import weg_erreichbar

pytestmark = pytest.mark.browser
sync_api = pytest.importorskip("playwright.sync_api")

NAME = "strich-in-stationen"
AUFRUFE = "kern/src/commonMain/kotlin/de/beispiel/aufrufe/"
ZEICHNE_ALLES = "funktion:" + AUFRUFE + "Werkzeug.kt#zeichneAlles/1"
ZEICHNE = "funktion:" + AUFRUFE + "Strich.kt#Strich.zeichne/1"
BEDIENUNG = "datei:app/src/main/kotlin/de/beispiel/app/Bedienung.kt"
PLATTFORM = "datei:kern/src/jvmMain/kotlin/de/beispiel/aufrufe/Plattform.kt"
LOKAL = ("file:", "data:", "blob:")
BEREIT = "document.documentElement.dataset.zustand === 'bereit'"
RUHE = (
    "document.documentElement.dataset.fuehrung === 'fertig' && "
    "!daidalos.fuehrung.stand().fahrt && " + BEREIT
)

# Attrappe der Web Speech API wie in test_browser_fuehrung.py; window.__stimmen ersetzt die Liste.
ATTRAPPE = """
(() => {
  const stimmen = window.__stimmen || [
    { name: 'Netz', lang: 'de-DE', localService: false, voiceURI: 'netz' },
    { name: 'Lokal', lang: 'de-DE', localService: true, voiceURI: 'lokal' }
  ];
  window.__gesprochen = [];
  const ss = {
    getVoices: () => stimmen, speaking: false,
    speak(u) {
      window.__gesprochen.push({ stimme: u.voice && u.voice.name, text: u.text });
      setTimeout(() => { if (u.onend) u.onend({}); }, 50); },
    cancel() {}, pause() {}, resume() {}, addEventListener() {}
  };
  Object.defineProperty(window, 'speechSynthesis', { value: ss, configurable: true });
  window.SpeechSynthesisUtterance = function (text) { this.text = text; };
})();
"""


@pytest.fixture(scope="module")
def ziel(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """mini_aufrufe mit der Stationen-Führung, einer eigenen Aussprache und einer Beschreibung für
    die automatische Station."""
    ziel = tmp_path_factory.mktemp("s") / "mini_aufrufe"
    shutil.copytree(BEISPIELE / "mini_aufrufe", ziel)
    (ziel / "daidalos.toml").write_text(
        '[projekt]\nname = "Aufrufe"\n\n[fuehrung.aussprache]\n"Kern" = "Kärn"\n', encoding="utf-8"
    )
    assert main(["scan", str(ziel)]) == 0
    entwurf = ziel / "docs/daidalos/entwurf-stationen.json"
    assert main(["fuehrung", "uebernehmen", str(entwurf), str(ziel)]) == 0
    deutung = {
        "schema": 1,
        "beschreibungen": {
            BEDIENUNG: {"text": "Hier drückt der Mensch die Knöpfe.", "hash": "sha256:egal"}
        },
    }
    (ziel / "docs/daidalos/deutung.json").write_text(json.dumps(deutung), encoding="utf-8")
    assert main(["render", str(ziel)]) == 0
    return ziel


def karte(ziel: Path) -> Path:
    return ziel / "docs" / "daidalos" / "karte.html"


@pytest.fixture(scope="module")
def browser() -> Iterator[Any]:
    with sync_api.sync_playwright() as p:
        try:
            b = p.chromium.launch()
        except Exception as fehler:  # Chromium nicht installiert
            pytest.skip(f"Chromium nicht verfügbar: {fehler}")
        yield b
        b.close()


def _seite(browser: Any, init: str, **optionen: Any) -> Iterator[tuple[Any, list[str]]]:
    kontext = browser.new_context(viewport={"width": 1400, "height": 900}, **optionen)
    kontext.add_init_script(init)
    s = kontext.new_page()
    fehler: list[str] = []
    s.on("console", lambda m: fehler.append(m.text) if m.type == "error" else None)
    s.on("pageerror", lambda e: fehler.append(str(e)))
    s.on(
        "request",
        lambda r: fehler.append("Netz: " + r.url) if not r.url.startswith(LOKAL) else None,
    )
    yield s, fehler
    kontext.close()


@pytest.fixture
def seite(browser: Any) -> Iterator[tuple[Any, list[str]]]:
    yield from _seite(browser, ATTRAPPE)


def oeffne(s: Any, ziel: Path, hash_teil: str) -> None:
    s.goto(karte(ziel).as_uri() + hash_teil)
    s.wait_for_function(BEREIT, timeout=30000)
    if "fuehrung=" in hash_teil:
        s.wait_for_function(RUHE, timeout=30000)


def warte(s: Any, nr: int, station: int) -> None:
    s.wait_for_function(
        f"daidalos.fuehrung.stand().nr === {nr} && daidalos.fuehrung.stand().station === {station}"
        f" && {RUHE}",
        timeout=30000,
    )


def stand(s: Any) -> dict[str, Any]:
    return s.evaluate("daidalos.fuehrung.stand()")


def kopf(s: Any) -> str:
    return s.inner_text("[data-f-zahl]")


def weiter(s: Any) -> None:
    s.click("[data-f='weiter']")


# ---------------------------------------------------------------- Stationen


def test_station_fuer_station_weiter_und_zurueck(seite: Any, ziel: Path) -> None:
    s, fehler = seite
    oeffne(s, ziel, f"#fuehrung={NAME}")
    assert kopf(s) == "Vorab"
    assert s.evaluate("location.hash") == f"#fuehrung={NAME}&schritt=0"
    weiter(s)
    warte(s, 1, 0)
    assert kopf(s) == "Schritt 1 von 4 · Überblick"
    assert s.evaluate("location.hash") == f"#fuehrung={NAME}&schritt=1&station=0"
    weiter(s)
    warte(s, 1, 1)
    weiter(s)
    warte(s, 1, 2)
    assert kopf(s) == "Schritt 1 von 4 · Station 2 von 2"
    assert "Der Kern macht die eigentliche Arbeit" in s.inner_text("#fuehrung")
    assert s.evaluate("location.hash") == f"#fuehrung={NAME}&schritt=1&station=2"
    weiter(s)
    warte(s, 2, 1)  # Schritt 2 hat keinen Text, also keinen Überblick
    assert kopf(s) == "Schritt 2 von 4 · Station 1 von 3"
    assert s.evaluate("daidalos.zustand.ebene") == "funktion"
    # Zurück geht stationsweise, am Anfang eines Schritts zur letzten Station des vorigen.
    s.keyboard.press("ArrowLeft")
    warte(s, 1, 2)
    s.keyboard.press("ArrowLeft")
    warte(s, 1, 1)
    s.keyboard.press("ArrowLeft")
    warte(s, 1, 0)
    s.keyboard.press("ArrowLeft")
    s.wait_for_function(f"daidalos.fuehrung.stand().nr === 0 && {RUHE}")
    assert kopf(s) == "Vorab"
    assert fehler == []


def test_sprungadresse_mit_station(seite: Any, ziel: Path) -> None:
    s, fehler = seite
    oeffne(s, ziel, f"#fuehrung={NAME}&schritt=2&station=3")
    warte(s, 2, 3)
    assert stand(s)["hervor"][0]["id"] == ZEICHNE
    assert s.is_enabled("[data-f='weiter']")
    weiter(s)
    warte(s, 3, 0)
    weiter(s)
    warte(s, 3, 1)
    assert fehler == []


def test_hervorhebung_station_voll_nachbarn_halb(seite: Any, ziel: Path) -> None:
    s, _ = seite
    oeffne(s, ziel, f"#fuehrung={NAME}&schritt=2&station=1")
    warte(s, 2, 1)
    klassen = s.evaluate(
        "Object.fromEntries(daidalos.cy.nodes('[typ=\"funktion\"]').map(n => [n.id(), "
        "n.hasClass('fhl') ? 'voll' : n.hasClass('fhalb') ? 'halb' : n.hasClass('blass') ? "
        "'blass' : 'normal']))"
    )
    assert klassen[ZEICHNE_ALLES] == "voll"
    assert klassen[ZEICHNE] == "halb"  # direkt gerufen
    assert "blass" in klassen.values()
    assert "normal" not in klassen.values()


# ---------------------------------------------------------------- Kamerafahrt


def _fahrt_von_1_nach_2(s: Any, ziel: Path) -> dict[str, Any]:
    oeffne(s, ziel, f"#fuehrung={NAME}&schritt=2&station=1")
    warte(s, 2, 1)
    n = len(stand(s)["fahrten"])
    weiter(s)
    s.wait_for_function("document.documentElement.dataset.fahrt === 'hinueber'")
    kanten = s.evaluate("daidalos.cy.edges('.fkante').map(e => e.id())")
    warte(s, 2, 2)
    fahrten = stand(s)["fahrten"]
    assert len(fahrten) == n + 1
    return {"fahrt": fahrten[-1], "kanten": kanten}


def test_kamerafahrt_in_drei_phasen(seite: Any, ziel: Path) -> None:
    s, fehler = seite
    ergebnis = _fahrt_von_1_nach_2(s, ziel)
    fahrt = ergebnis["fahrt"]
    assert [p["phase"] for p in fahrt["log"]] == ["heraus", "hinueber", "hinein"]
    heraus = fahrt["log"][0]["zoom"]
    assert heraus < fahrt["vorher"]["zoom"] and heraus < fahrt["ziel"]["zoom"]
    assert fahrt["log"][1]["zoom"] == pytest.approx(heraus)
    assert fahrt["abgebrochen"] is False
    # Die Kante zwischen alter und neuer Station leuchtete beim Hinüberfahren.
    assert len(ergebnis["kanten"]) == 1
    # Ziel am Ende mittig, Schrift mindestens 14 px
    mitte = s.evaluate(
        "(() => { const cy = daidalos.cy, p = cy.edges('.fhl').renderedBoundingBox();"
        " return [p.x1 + p.w / 2 - cy.width() / 2, p.y1 + p.h / 2 - cy.height() / 2]; })()"
    )
    assert abs(mitte[0]) < 3 and abs(mitte[1]) < 3
    schrift = s.evaluate(
        "Math.min(...daidalos.cy.edges('.fhl').connectedNodes().map(n =>"
        " n.pstyle('font-size').pfValue * daidalos.cy.zoom()))"
    )
    assert schrift >= s.evaluate("daidalos.fuehrung.ZIEL_PX") - 0.01
    assert fehler == []


def test_ansichtswechsel_blendet_und_zoomt_nur_hinein(seite: Any, ziel: Path) -> None:
    s, _ = seite
    oeffne(s, ziel, f"#fuehrung={NAME}&schritt=1&station=2")
    warte(s, 1, 2)
    weiter(s)
    s.wait_for_function("document.getElementById('cy').style.opacity === '0'")
    warte(s, 2, 1)
    assert [p["phase"] for p in stand(s)["fahrten"][-1]["log"]] == ["hinein"]
    assert s.evaluate("document.getElementById('cy').style.opacity") == ""


def test_weiter_waehrend_der_fahrt_springt_ans_ziel(seite: Any, ziel: Path) -> None:
    s, _ = seite
    oeffne(s, ziel, f"#fuehrung={NAME}&schritt=2&station=1")
    warte(s, 2, 1)
    weiter(s)
    s.wait_for_function("document.documentElement.dataset.fahrt === 'heraus'")
    weiter(s)  # springt ans Ziel, nicht zur nächsten Station
    warte(s, 2, 2)
    fahrt = stand(s)["fahrten"][-1]
    assert fahrt["abgebrochen"] is True
    jetzt = s.evaluate("({ zoom: daidalos.cy.zoom(), pan: daidalos.cy.pan() })")
    assert jetzt["zoom"] == pytest.approx(fahrt["ziel"]["zoom"])
    assert jetzt["pan"]["x"] == pytest.approx(fahrt["ziel"]["pan"]["x"])


def test_schalter_schaltet_die_fahrt_ab(seite: Any, ziel: Path) -> None:
    s, _ = seite
    oeffne(s, ziel, f"#fuehrung={NAME}&schritt=2&station=1")
    warte(s, 2, 1)
    assert s.is_checked("#f-fahrt")
    s.uncheck("#f-fahrt")
    assert s.evaluate("localStorage.getItem('daidalos-fahrt')") == "aus"
    n = len(stand(s)["fahrten"])
    weiter(s)
    warte(s, 2, 2)
    assert len(stand(s)["fahrten"]) == n
    s.reload()
    s.wait_for_function(RUHE)
    assert s.evaluate("daidalos.fuehrung.fahrtAn()") is False
    s.check("#f-fahrt")


def test_reduzierte_bewegung_schaltet_die_fahrt_ab(browser: Any, ziel: Path) -> None:
    for s, _ in _seite(browser, ATTRAPPE, reduced_motion="reduce"):
        oeffne(s, ziel, f"#fuehrung={NAME}&schritt=2&station=1")
        warte(s, 2, 1)
        assert s.is_disabled("#f-fahrt")
        weiter(s)
        warte(s, 2, 2)
        assert stand(s)["fahrten"] == []


# ---------------------------------------------------------------- Lesbarkeit


def test_automatische_stationen_bei_weit_verteilten_ids(seite: Any, ziel: Path) -> None:
    s, fehler = seite
    oeffne(s, ziel, f"#fuehrung={NAME}&schritt=4")
    warte(s, 4, 0)
    assert stand(s)["folge"] == ["ueberblick", "station " + BEDIENUNG, "station " + PLATTFORM]
    assert kopf(s) == "Schritt 4 von 4 · Überblick"
    weiter(s)
    warte(s, 4, 1)
    leiste = s.inner_text("#fuehrung")
    assert "Bedienung.kt" in leiste and "Hier drückt der Mensch die Knöpfe." in leiste
    assert s.evaluate("location.hash") == f"#fuehrung={NAME}&schritt=4&station=1"
    weiter(s)
    warte(s, 4, 2)
    assert "Noch keine Beschreibung." in s.inner_text("#fuehrung")
    assert fehler == []


def test_namen_auf_modulebene_in_mindestgroesse(seite: Any, ziel: Path) -> None:
    s, _ = seite
    oeffne(s, ziel, f"#fuehrung={NAME}&schritt=1&station=1")
    warte(s, 1, 1)
    groesse = (
        "daidalos.cy.getElementById('modul::kern').pstyle('font-size').pfValue * daidalos.cy.zoom()"
    )
    assert s.evaluate("daidalos.cy.getElementById('modul::kern').hasClass('fname')")
    assert s.evaluate(groesse) >= 13 - 0.01
    js(s, "daidalos.cy.zoom(0.2)")
    s.wait_for_timeout(100)
    assert s.evaluate(groesse) >= 13 - 0.01
    s.keyboard.press("Escape")
    assert s.evaluate("daidalos.cy.nodes('.fname').length") == 0


# ---------------------------------------------------------------- Begriffe


def test_worum_es_geht_und_knopf_begriffe(seite: Any, ziel: Path) -> None:
    s, fehler = seite
    oeffne(s, ziel, f"#fuehrung={NAME}")
    leiste = s.inner_text("#fuehrung")
    assert "Worum es geht" in leiste
    assert "Wie kommt ein Strich vom Werkzeug bis aufs Bild?" in leiste
    assert s.locator("#fuehrung dl.f-begriffe dt").all_inner_texts() == [
        "Modul",
        "Funktion",
        "Thread",
    ]
    assert s.is_disabled("[data-f='zurueck']")
    weiter(s)
    warte(s, 1, 0)
    assert not s.is_visible("#f-begriffe")
    s.click("[data-f='begriffe']")
    assert s.is_visible("#f-begriffe")
    assert "Ein Thread ist wie ein eigener Mitarbeiter" in s.inner_text("#f-begriffe")
    weiter(s)
    warte(s, 1, 1)
    assert s.is_visible("#f-begriffe")  # bleibt offen
    s.click("[data-f='begriffe']")
    assert not s.is_visible("#f-begriffe")
    assert fehler == []


# ---------------------------------------------------------------- Vorlesen


def test_vorlesen_liest_sprechtext(seite: Any, ziel: Path) -> None:
    s, _ = seite
    oeffne(s, ziel, f"#fuehrung={NAME}")
    s.check("#f-an")
    s.wait_for_function("window.__gesprochen.length === 1")
    vorab = s.evaluate("window.__gesprochen[0].text")
    assert vorab.startswith("Worum es geht. Wie kommt ein Strich")
    assert "Ein Arbeitsfaden ist wie ein eigener Mitarbeiter" in vorab  # sprechtext des Begriffs
    assert "Ein Thread ist" not in vorab
    js(s, f"daidalos.fuehrung.starte('{NAME}', 1, {{ station: 1 }})")
    warte(s, 2, 1)
    s.wait_for_function("window.__gesprochen.length === 2")
    text = s.evaluate("window.__gesprochen[1].text")
    assert text == (
        "Dreimal zeichnen. Die Funktion, die alles zeichnet, bekommt einen Strich und lässt ihn "
        "dreimal zeichnen."
    )
    weiter(s)
    warte(s, 2, 2)
    weiter(s)
    warte(s, 2, 3)
    s.wait_for_function("window.__gesprochen.length === 4")
    # Ohne sprechtext: bereinigter text, ohne Titel des Schritts
    assert s.evaluate("window.__gesprochen[3].text") == (
        "Strich, zeichne malt den Strich. Das ist die Stelle, an der etwas sichtbar wird."
    )
    # Überblick von Schritt 3: sprechtext des Schritts
    weiter(s)
    warte(s, 3, 0)
    s.wait_for_function("window.__gesprochen.length === 5")
    assert s.evaluate("window.__gesprochen[4].text").startswith(
        "Nebenbei gerechnet. Danach rechnet die Funktion"
    )


@pytest.mark.parametrize(
    ("roh", "gesprochen"),
    [
        ("StrichEingabe.schreibe/5", "Strich Eingabe, schreibe"),
        ("Die Datei app/src/main/kotlin/de/x/RingPuffer.kt", "Die Datei Ring Puffer"),
        ("funktion:kern/a/Strich.kt#Strich.zeichne/1 ruft", "Strich, Strich, zeichne ruft"),
        ("MAX_WERT und gib_frei() in `Kern`", "MAX WERT und gib frei in Kärn"),
        ("JNIBruecke z.B. hier.", "JNI Bruecke z.B. hier."),
    ],
)
def test_bereinigung(seite: Any, ziel: Path, roh: str, gesprochen: str) -> None:
    s, _ = seite
    oeffne(s, ziel, "")
    assert s.evaluate("t => daidalos.fuehrung.sprechbar(t)", roh) == gesprochen


def test_aussprache_nur_auf_ganzen_woertern(seite: Any, ziel: Path) -> None:
    s, _ = seite
    oeffne(s, ziel, "")
    sprich = "t => daidalos.fuehrung.sprechbar('', t)"  # sprechtext: ohne Bereinigung
    assert s.evaluate(sprich, "Ein Thread im Threadpool.") == "Ein Thräd im Threadpool."
    assert s.evaluate(sprich, "der thread, die Threads") == "der Thräd, die Thräds"
    assert s.evaluate(sprich, "Kern, Kernel, kernig") == "Kärn, Kernel, kernig"
    # Anzeige unverändert
    oeffne(s, ziel, f"#fuehrung={NAME}")
    assert "Thread" in s.inner_text("#fuehrung")


@pytest.mark.parametrize(
    ("stimmen", "gewaehlt"),
    [
        (
            "[{ name: 'Microsoft Katja Online (Natural)', lang: 'de-DE', localService: false },"
            " { name: 'Lokal', lang: 'de-DE', localService: true }]",
            "Lokal",
        ),
        (
            "[{ name: 'Lokal', lang: 'de-DE', localService: true },"
            " { name: 'Hedda Natural', lang: 'de-DE', localService: true }]",
            "Hedda Natural",
        ),
        (
            "[{ name: 'Lokal', lang: 'de-AT', localService: true },"
            " { name: 'Anna Neural', lang: 'de-AT', localService: true }]",
            "Anna Neural",
        ),
    ],
)
def test_natural_stimme_nur_wenn_lokal(
    browser: Any, ziel: Path, stimmen: str, gewaehlt: str
) -> None:
    for s, _ in _seite(browser, f"window.__stimmen = {stimmen};" + ATTRAPPE):
        oeffne(s, ziel, f"#fuehrung={NAME}")
        assert s.evaluate("daidalos.fuehrung.sprache().stimme") == gewaehlt


# ---------------------------------------------------------------- Prüfung wie in der Karte


@pytest.mark.parametrize(
    ("start", "richtung", "tiefe"),
    [(ZEICHNE_ALLES, "vor", 2), (ZEICHNE_ALLES, "vor", 3), (ZEICHNE, "rueck", 3)],
)
def test_breitensuche_von_uebernehmen_gleich_der_karte(
    seite: Any, ziel: Path, start: str, richtung: str, tiefe: int
) -> None:
    s, _ = seite
    from urllib.parse import quote

    oeffne(s, ziel, f"#funktion={quote(start, safe='')}&weg={richtung}&tiefe={tiefe}")
    karte_ids = set(s.evaluate("daidalos.cy.nodes('[typ=\"funktion\"]').map(n => n.id())"))
    messung = json.loads((ziel / "docs/daidalos/daidalos.json").read_text(encoding="utf-8"))
    assert weg_erreichbar(messung, start, richtung == "vor", tiefe) == karte_ids
