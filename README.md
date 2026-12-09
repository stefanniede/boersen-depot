# Börsen-Depot Simulation

Zwei simulierte Depots (Aktien und ETFs) mit je 100.000 € Startkapital, mit Gebühren und KESt wie bei flatex Österreich. Ein Agent prüft Montag bis Freitag um 20:17 Uhr (Wien) die Nachrichten und Kurse, handelt nach einer langfristigen Strategie und veröffentlicht diese Übersicht.

**Simulation – keine echten Orders, keine Anlageberatung.**

- Datenquelle: Claude Sheet „Börsen-Depot Simulation (flatex AT)“
- Seite: https://claudeboerse.2ix.at/ – `index.html` wird bei jedem Push auf `main` per GitHub Action (`.github/workflows/deploy.yml`) via FTP zu lima-city hochgeladen
- Rohdaten: `data/depot.json`
- Erzeugung: `python3 scripts/build_site.py`

## Format von `data/depot.json`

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

Prozentwerte (`perf_pct`, `invest_quote`, `gv_pct`, `gewicht`) als Dezimalzahl (0,05 = 5 %).

`benchmark` im Verlauf ist der Kurs des iShares Core MSCI World (EUNL, IE00B4L5Y983) in EUR an diesem Tag (Sheet „Verlauf“, Spalte H). Die Seite nutzt ihn als Vergleichslinie; fehlt er, wird der Vergleich ausgeblendet.
