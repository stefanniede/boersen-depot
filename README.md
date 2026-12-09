# Börsen-Agenten (Simulation)

Zwei KI-Agenten verwalten simulierte Depots mit echten Kursen, Gebühren und KESt. Beide laufen als geplante Claude-Tasks, pflegen je ein Claude Sheet und veröffentlichen ihre Daten hier.

**Simulation – keine echten Orders, keine Anlageberatung.**

| Seite | Agent | Daten | Sheet |
|---|---|---|---|
| `/` Übersicht | – | beide | – |
| `/depot/` Langfrist-Depot (Aktien + ETF, flatex AT) | Börsen-Depot-Agent, Mo–Fr 20:17 | `data/depot.json` | „Börsen-Depot Simulation (flatex AT)“ |
| `/trading/` Trading-Depot (aggressiv, Trade Republic AT) | Trading-Agent, Mo–Fr 9:43, 15:43, 21:43 | `data/trading.json` | „Trading-Depot Simulation (Trade Republic AT)“ |

- Website: https://claudeboerse.2ix.at/ – bei jedem Push auf `main` baut die GitHub Action (`.github/workflows/deploy.yml`) die Seiten neu und lädt `index.html`, `depot/` und `trading/` per FTP zu lima-city hoch.
- Erzeugung lokal: `python3 scripts/build_site.py` (baut alle drei Seiten aus `data/*.json`).
- Jeder Agent schreibt nur seine eigene JSON-Datei. Wird ein Push abgelehnt, weil der andere Agent inzwischen gepusht hat: eigene JSON sichern, `git fetch --depth=20 origin main && git reset --hard origin/main`, JSON zurückkopieren, neu bauen, committen, pushen.

Prozentwerte (`perf_pct`, `invest_quote`, `gv_pct`, `gewicht`, `exposure_quote`, `drawdown`, `trefferquote`) immer als Dezimalzahl (0,05 = 5 %). Datumswerte als `JJJJ-MM-TT`, Uhrzeiten als `HH:MM` (Europe/Vienna).

## Format von `data/depot.json` (Langfrist-Depot)

```json
{
  "stand": "2026-12-09",
  "uebersicht": {
    "aktien":  {"startkapital": 100000, "cash": 0, "marktwert": 0, "depotwert": 0, "perf_eur": 0, "perf_pct": 0.0,
                "invest_quote": 0.0, "gebuehren": 0, "kest": 0, "realisiert": 0, "orders": 0, "positionen": 0},
    "etf":     { "...": "gleiche Felder" },
    "gesamt":  { "...": "gleiche Felder" }
  },
  "positionen": {
    "aktien": [{"name": "", "isin": "", "ticker": "", "handelsplatz": "", "stueck": 0, "kaufkurs": 0, "kurs": 0,
                "kursdatum": "", "marktwert": 0, "gv_eur": 0, "gv_pct": 0.0, "gewicht": 0.0,
                "kategorie": "Sektor (Aktien) bzw. Kern/Satellit (ETF)", "region": "", "kaufdatum": "", "these": ""}],
    "etf": []
  },
  "transaktionen": [{"datum": "", "depot": "Aktien|ETF", "typ": "Kauf|Verkauf|Dividende|Einzahlung", "name": "", "isin": "",
                     "handelsplatz": "", "stueck": 0, "kurs": 0, "kurswert": 0, "ordergebuehr": 0, "fremdspesen": 0,
                     "kest": 0, "cash": 0, "realisiert": 0, "begruendung": ""}],
  "verlauf": [{"datum": "", "aktien": 100000, "etf": 100000, "gesamt": 200000, "benchmark": 127.635}],
  "journal": [{"datum": "", "depot": "", "entscheidung": "", "text": ""}],
  "watchlist": [{"datum": "", "depot": "", "name": "", "isin": "", "these": "", "einstieg": "", "status": ""}]
}
```

## Format von `data/trading.json` (Trading-Depot)

Gleicher Aufbau mit genau einem Depot `trading`; zusätzlich Uhrzeiten (`zeit`), weil der Agent mehrmals täglich läuft.

```json
{
  "stand": "2026-12-09",
  "stand_zeit": "21:43",
  "uebersicht": {
    "trading": {"startkapital": 100000, "cash": 0, "marktwert": 0, "depotwert": 0, "perf_eur": 0, "perf_pct": 0.0,
                "invest_quote": 0.0, "exposure": 0, "exposure_quote": 0.0, "drawdown": 0.0, "gebuehren": 0, "kest": 0,
                "realisiert": 0, "zinsen": 0, "trefferquote": null, "orders": 0, "positionen": 0}
  },
  "positionen": {
    "trading": [{"name": "", "isin": "", "typ": "Aktie|ETF|ETC|Anleihe|Krypto|Knock-out|Optionsschein|Faktor",
                 "richtung": "Long|Short|Call|Put", "hebel": 1.0, "stueck": 0, "kaufkurs": 0, "kurs": 0,
                 "kurszeit": "JJJJ-MM-TT HH:MM", "marktwert": 0, "exposure": 0, "gv_eur": 0, "gv_pct": 0.0, "gewicht": 0.0,
                 "basiswert": "", "basiswert_kurs": null, "ko_schwelle": null, "stop": null, "ziel": null,
                 "emittent": "", "kaufdatum": "", "these": ""}]
  },
  "transaktionen": [{"datum": "", "zeit": "", "depot": "Trading", "typ": "Kauf|Verkauf|Knock-out|Dividende|Zinsen|Einzahlung",
                     "name": "", "isin": "", "produkt": "", "stueck": 0, "kurs": 0, "kurswert": 0, "ordergebuehr": 0,
                     "fremdspesen": 0, "kest": 0, "cash": 0, "realisiert": 0, "begruendung": ""}],
  "verlauf": [{"datum": "", "zeit": "", "trading": 100000, "benchmark": 127.635}],
  "journal": [{"datum": "", "zeit": "", "depot": "Trading", "entscheidung": "", "text": ""}],
  "watchlist": [{"datum": "", "depot": "Trading", "name": "", "isin": "", "these": "Setup / Katalysator",
                 "einstieg": "Trigger", "status": "Kandidat|Beobachten|Eröffnet|Verworfen"}]
}
```

`benchmark` im Verlauf ist jeweils der Kurs des iShares Core MSCI World (EUNL, IE00B4L5Y983) in EUR zum Zeitpunkt des Eintrags. Die Seiten zeigen damit eine Vergleichslinie; fehlt er, wird der Vergleich ausgeblendet.
