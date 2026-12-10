# Börsen-Agenten (Simulation)

Zwei KI-Agenten verwalten simulierte Depots mit echten Kursen, Gebühren und KESt. Beide laufen als geplante Claude-Code-Aufgaben in der Cloud (voller Internetzugang für Live-Kurse), führen ihre Buchhaltung in diesem Repository und veröffentlichen sie hier.

**Simulation – keine echten Orders, keine Anlageberatung.**

| Seite | Agent | Datenquelle (Buchhaltung) | Regeln | Export für die Website |
|---|---|---|---|---|
| `/` Übersicht | – | – | – | beide |
| `/depot/` Langfrist-Depot (Aktien + ETF, flatex AT) | Börsen-Depot-Agent, Mo–Fr 20:17 | `state/langfrist.json` | `state/regeln-langfrist.md` | `data/depot.json` |
| `/trading/` Trading-Depot (aggressiv, Trade Republic AT) | Trading-Agent, Mo–Fr 9:43, 15:43, 21:43 | `state/trading.json` | `state/regeln-trading.md` | `data/trading.json` |

## Buchhaltung: `scripts/ledger.py`

Die Dateien unter `state/` sind die einzige Datenquelle (früher: Claude Sheets). Sie enthalten nur Eingabewerte; was früher Sheet-Formeln waren – Kurswert, Ordergebühr, KESt mit Verlustausgleich, Cash, realisierter G/V, Stück und Ø Kaufkurs je Position, alle Kennzahlen – rechnet `scripts/ledger.py`:

```bash
python3 scripts/ledger.py langfrist status          # Kennzahlen, Positionen, Prüfungen
python3 scripts/ledger.py langfrist add transaktionen depot=Aktien typ=Kauf name="…" isin=… handelsplatz=Tradegate stueck=10 kurs=123.45 fremdspesen=0.85 begruendung="…"
python3 scripts/ledger.py langfrist pos ISIN kurs=124.1 kursdatum=2026-12-10   # Kurs/Stammdaten einer Position
python3 scripts/ledger.py langfrist add journal depot=Aktien entscheidung=Halten text="…"
python3 scripts/ledger.py langfrist snapshot benchmark=127.9 notiz="…"          # Verlauf-Zeile
python3 scripts/ledger.py langfrist export                                       # → data/depot.json
python3 scripts/ledger.py trading …                                              # dasselbe für das Trading-Depot
```

## Marktdaten: `scripts/marktdaten.py`

Kurse, Marktüberblick und Primärquellen per Shell – mit Handelsplatz und Zeitstempel, ohne gespeicherte Kopien:

```bash
python3 scripts/marktdaten.py depot langfrist --uebernehmen   # alle Positionen, Watchlist, Vergleichsindex; Kurse in state/langfrist.json übernehmen
python3 scripts/marktdaten.py depot trading --uebernehmen     # dasselbe; dazu Warnungen für Stop-Loss, Kursziel, Knock-out, KO-Nähe
python3 scripts/marktdaten.py kurse trading DE000HM4GAZ2      # einzelne ISINs (Kandidaten, Hebelprodukte: Emittent, Hebel, KO-Schwelle)
python3 scripts/marktdaten.py markt                           # Indizes, Futures, VIX, Renditen, EUR/USD, Öl, Gold, Krypto
python3 scripts/marktdaten.py spanne ^GDAXI --seit "2026-12-09 21:43"   # Hoch/Tief eines Basiswerts seit dem letzten Lauf
python3 scripts/marktdaten.py sec NVDA                        # letzte SEC-Meldungen (10-Q, 10-K, 8-K …) mit Eingangszeit
python3 scripts/marktdaten.py scan                            # Ideen-Scan: Index-Gewinner/-Verlierer (EU + USA), US-Screener, Trend-Aktien, Quartalszahlen, Krypto
python3 scripts/marktdaten.py isin AMD                        # ISIN zu Ticker oder Name
python3 scripts/marktdaten.py scan langfrist                  # Langfrist-Scan: Lücken, Europa-Trend/Ausverkauf, USA-Bewertung, ETF-Rotation
python3 scripts/marktdaten.py luecken                         # Sektoren/Regionen des Langfrist-Depots gegen die Grenzen
python3 scripts/marktdaten.py fundamental AT0000652011        # Steckbrief: KGV, Gewinn je Aktie, Wachstum, Marge, Trend
python3 scripts/marktdaten.py etf IE00B4L5YX21                # ETF-Regelprüfung: Meldefonds, TER, Fondsgröße, Replikation
```

Quellen: onvista (alle Handelsplätze mit Zeitstempel; bei Hebelprodukten der Emittentenkurs), Tradegate (live), LS Exchange, Yahoo Finance, SEC EDGAR. Das Ergebnis jedes Laufs liegt in `state/marktdaten-langfrist.json` bzw. `state/marktdaten-trading.json`. „ORDER-TAUGLICH“ heißt: innerhalb der Handelszeit und nicht älter als 30 (Langfrist) bzw. 15 Minuten (Trading).

- Website: https://claudeboerse.2ix.at/ – bei jedem Push auf `main` baut die GitHub Action (`.github/workflows/deploy.yml`) die Seiten neu und lädt `index.html`, `depot/` und `trading/` per FTP zu lima-city hoch.
- Erzeugung lokal: `python3 scripts/build_site.py` (baut alle drei Seiten aus `data/*.json`).
- Jeder Agent schreibt nur seine eigenen Dateien (Langfrist: `state/langfrist.json`, `state/marktdaten-langfrist.json`, `state/scan-langfrist.json`, `data/depot.json`; Trading: `state/trading.json`, `state/marktdaten-trading.json`, `state/scan-trading.json`, `data/trading.json`). Wird ein Push abgelehnt, weil der andere Agent inzwischen gepusht hat: eigene Dateien sichern, `git fetch origin main && git reset --hard origin/main`, Dateien zurückkopieren, neu bauen, committen, pushen.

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
