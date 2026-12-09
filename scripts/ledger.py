#!/usr/bin/env python3
"""Buchhaltung der beiden simulierten Depots – ersetzt die früheren Claude Sheets.

Datenquelle (Single Source of Truth) je Agent:
  state/langfrist.json   Langfrist-Agent (Aktien- und ETF-Depot, flatex AT)
  state/trading.json     Trading-Agent (Trade Republic AT)
Regeln:
  state/regeln-langfrist.md, state/regeln-trading.md

Die Agenten tragen nur Eingabewerte ein (Datum, Typ, Stück, Kurs, Fremdspesen, Begründung …).
Alles, was früher Sheet-Formeln waren, rechnet dieses Skript: Kurswert, Ordergebühr, KESt mit
Verlustausgleich, Cash-Wirkung, realisierter G/V, Stückzahl und Ø Kaufkurs je Position, Kennzahlen.

Befehle (DEPOT = langfrist | trading):
  python3 scripts/ledger.py DEPOT status                 Kennzahlen, Positionen, Prüfungen anzeigen
  python3 scripts/ledger.py DEPOT check                  nur prüfen (Exit-Code 1 bei Fehlern)
  python3 scripts/ledger.py DEPOT add LISTE k=v ...      Zeile anhängen: transaktionen | journal | watchlist
  python3 scripts/ledger.py DEPOT pos ISIN k=v ...       Positions-Stammdaten/Kurs setzen (legt an, falls neu)
  python3 scripts/ledger.py DEPOT watch NR k=v ...       Watchlist-Zeile NR (ab 1, siehe status) ändern
  python3 scripts/ledger.py DEPOT snapshot k=v ...       Verlauf-Zeile aus den aktuellen Werten (benchmark=…, notiz=…)
  python3 scripts/ledger.py DEPOT export [--zeit HH:MM]  data/depot.json bzw. data/trading.json schreiben
Datum/Uhrzeit ohne Angabe: jetzt in Europe/Vienna.
"""
import json
import sys
from decimal import Decimal, ROUND_HALF_UP
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
TZ = ZoneInfo("Europe/Vienna")

CONF = {
    "langfrist": {"state": "state/langfrist.json", "data": "data/depot.json", "depots": ["Aktien", "ETF"]},
    "trading": {"state": "state/trading.json", "data": "data/trading.json", "depots": ["Trading"]},
}

NUMERIC = {"stueck", "kurs", "kurswert", "fremdspesen", "hebel", "basiswert_kurs", "ko_schwelle", "stop", "ziel",
           "zielgewicht", "benchmark", "betrag"}

TX_FIELDS = {
    "langfrist": ["datum", "depot", "typ", "name", "isin", "handelsplatz", "stueck", "kurs", "kurswert", "fremdspesen",
                  "begruendung"],
    "trading": ["datum", "zeit", "typ", "name", "isin", "produkt", "stueck", "kurs", "kurswert", "begruendung"],
}
TX_TYPES = {
    "langfrist": {"Kauf", "Verkauf", "Dividende", "Einzahlung"},
    "trading": {"Kauf", "Verkauf", "Knock-out", "Dividende", "Zinsen", "Einzahlung"},
}
HANDELSPLAETZE = {"Tradegate", "Xetra", "Wiener Börse", "NYSE", "NASDAQ"}
POS_FIELDS = {
    "langfrist": ["isin", "depot", "name", "ticker", "handelsplatz", "kurs", "kursdatum", "kategorie", "region",
                  "kaufdatum", "zielgewicht", "these"],
    "trading": ["isin", "name", "typ", "richtung", "hebel", "kurs", "kurszeit", "basiswert", "basiswert_kurs",
                "ko_schwelle", "stop", "ziel", "emittent", "kaufdatum", "these"],
}
JOURNAL_FIELDS = {"langfrist": ["datum", "depot", "entscheidung", "text"],
                  "trading": ["datum", "zeit", "entscheidung", "text"]}
WATCH_FIELDS = {"langfrist": ["datum", "depot", "name", "isin", "these", "einstieg", "status"],
                "trading": ["datum", "name", "isin", "these", "einstieg", "status"]}
EPS = 1e-9


def now():
    return datetime.now(TZ)


def r2(x):
    """Rundet kaufmännisch (wie ROUND in Excel/Sheets), nicht zur geraden Ziffer."""
    q = Decimal(repr(x + 0.0)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return float(q)


def load(agent):
    return json.loads((ROOT / CONF[agent]["state"]).read_text(encoding="utf-8"))


def save(agent, st):
    (ROOT / CONF[agent]["state"]).write_text(json.dumps(st, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def parse_kv(args):
    out = {}
    for a in args:
        if "=" not in a:
            sys.exit(f"Argument ohne '=': {a!r} (erwartet feld=wert)")
        k, v = a.split("=", 1)
        k = k.strip()
        if k in NUMERIC:
            v = v.strip().replace(",", ".") if v.strip().count(",") == 1 and "." not in v else v.strip()
            if v == "":
                out[k] = None
                continue
            try:
                v = float(v)
            except ValueError:
                sys.exit(f"{k} muss eine Zahl sein, nicht {v!r}")
        out[k] = v
    return out


# ---------------------------------------------------------------- Berechnung

def fee(agent, t):
    if t["typ"] not in ("Kauf", "Verkauf"):
        return 0.0
    if agent == "trading":
        return 1.0
    if t.get("handelsplatz") in ("NYSE", "NASDAQ"):
        return 15.9
    kw = t["kurswert"]
    return 5.9 if kw <= 3500 else 9.9 if kw <= 12500 else 19.9


def compute(agent, st):
    """Rechnet alle Transaktionen durch. Gibt (rows, holdings, errors) zurück."""
    errors = []
    rows = []
    holdings = {}  # (depot, isin) -> dict(stueck, kaufkurs, name, kaufdatum)
    kest_year = {}  # (depot, jahr) -> Summe KESt (ohne Zinsen-KESt bei trading)
    gain_year = {}  # (depot, jahr) -> realisierte G/V + Dividenden
    for i, src in enumerate(st["transaktionen"], 1):
        t = dict(src)
        depot = t.get("depot") or ("Trading" if agent == "trading" else None)
        t["depot"] = depot
        typ = t.get("typ")
        if typ not in TX_TYPES[agent]:
            errors.append(f"Transaktion {i}: unbekannter Typ {typ!r}")
        if depot not in CONF[agent]["depots"]:
            errors.append(f"Transaktion {i}: Depot muss eines von {CONF[agent]['depots']} sein, nicht {depot!r}")
        if agent == "langfrist" and typ in ("Kauf", "Verkauf") and t.get("handelsplatz") not in HANDELSPLAETZE:
            errors.append(f"Transaktion {i}: Handelsplatz muss einer von {sorted(HANDELSPLAETZE)} sein")
        stueck = t.get("stueck") or 0.0
        kurs = t.get("kurs") or 0.0
        if typ in ("Kauf", "Verkauf", "Knock-out", "Dividende"):
            if stueck <= 0:
                errors.append(f"Transaktion {i} ({typ} {t.get('name')}): Stück fehlt")
            t["kurswert"] = stueck * kurs
        else:
            t["kurswert"] = t.get("kurswert") or 0.0
        t["stueck"], t["kurs"] = stueck, kurs
        t["fremdspesen"] = (t.get("fremdspesen") or 0.0) if agent == "langfrist" else 0.0
        t["ordergebuehr"] = fee(agent, t)

        key = (depot, t.get("isin") or t.get("name"))
        h = holdings.get(key)
        realisiert = 0.0
        if typ == "Kauf":
            if h is None or h["stueck"] <= EPS:
                h = holdings[key] = {"stueck": 0.0, "kaufkurs": 0.0, "name": t.get("name"), "kaufdatum": t["datum"]}
            neu = h["stueck"] + stueck
            h["kaufkurs"] = (h["stueck"] * h["kaufkurs"] + stueck * kurs) / neu
            h["stueck"] = neu
            h["name"] = t.get("name") or h["name"]
        elif typ in ("Verkauf", "Knock-out"):
            if h is None or h["stueck"] + EPS < stueck:
                errors.append(f"Transaktion {i}: {typ} von {stueck:g} Stück {t.get('name')}, im Bestand sind "
                              f"{0 if h is None else h['stueck']:g}")
            else:
                realisiert = (kurs - h["kaufkurs"]) * stueck
                h["stueck"] -= stueck
                if h["stueck"] <= EPS:
                    h["stueck"] = 0.0
        elif typ == "Dividende":
            if h is None or h["stueck"] <= EPS:
                errors.append(f"Transaktion {i}: Dividende für {t.get('name')}, aber keine Position im Bestand")
        t["realisiert"] = realisiert

        year = (depot, t["datum"][:4])
        kest = 0.0
        if typ == "Zinsen" and agent == "trading":
            kest = r2(0.25 * t["kurswert"])
        else:
            if typ in ("Verkauf", "Knock-out", "Dividende"):
                gain_year[year] = gain_year.get(year, 0.0) + realisiert + (t["kurswert"] if typ == "Dividende" else 0)
            if typ in ("Verkauf", "Dividende") or (agent == "trading" and typ == "Knock-out"):
                kest = r2(0.275 * max(0.0, gain_year.get(year, 0.0)) - kest_year.get(year, 0.0))
            kest_year[year] = kest_year.get(year, 0.0) + kest
        t["kest"] = kest

        i_, j, k, l = t["kurswert"], t["ordergebuehr"], t["fremdspesen"], kest
        if typ == "Kauf":
            cash = -(i_ + j + k)
        elif typ in ("Verkauf", "Knock-out"):
            cash = i_ - j - k - l
        elif typ in ("Dividende", "Zinsen"):
            cash = i_ - l
        else:
            cash = i_
        t["cash"] = cash
        rows.append(t)
    return rows, holdings, errors


def positions(agent, st, holdings):
    meta = {p["isin"]: p for p in st.get("positionen", [])}
    out, errors, warnings = [], [], []
    for (depot, isin), h in holdings.items():
        if h["stueck"] <= EPS:
            continue
        m = meta.get(isin, {})
        if not m:
            errors.append(f"Position {h['name']} ({isin}) hat keine Stammdaten – `pos {isin} …` setzen")
        kurs = m.get("kurs")
        if kurs is None:
            warnings.append(f"Position {h['name']}: kein aktueller Kurs gesetzt, bewertet mit Ø Kaufkurs")
            kurs = h["kaufkurs"]
        p = {**m, "depot": depot, "isin": isin, "name": m.get("name") or h["name"], "stueck": h["stueck"],
             "kaufkurs": h["kaufkurs"], "kurs": kurs, "kaufdatum": m.get("kaufdatum") or h["kaufdatum"]}
        p["marktwert"] = p["stueck"] * kurs
        p["einstand"] = p["stueck"] * h["kaufkurs"]
        p["gv_eur"] = p["marktwert"] - p["einstand"]
        p["gv_pct"] = p["gv_eur"] / p["einstand"] if p["einstand"] else 0.0
        if agent == "trading":
            p["hebel"] = m.get("hebel") if m.get("hebel") is not None else 1.0
            p["exposure"] = p["marktwert"] * p["hebel"]
        out.append(p)
    held = {isin for (d, isin), h in holdings.items() if h["stueck"] > EPS}
    for isin, m in meta.items():
        if isin not in held:
            warnings.append(f"Stammdaten für {m.get('name')} ({isin}) ohne Bestand – nach Komplettverkauf entfernen: "
                            f"`pos {isin} --entfernen`")
    return out, errors, warnings


def overview(agent, st, rows, pos):
    res = {}
    for depot in CONF[agent]["depots"]:
        tx = [t for t in rows if t["depot"] == depot]
        ps = [p for p in pos if p["depot"] == depot]
        start = sum(t["kurswert"] for t in tx if t["typ"] == "Einzahlung")
        cash = sum(t["cash"] for t in tx)
        mw = sum(p["marktwert"] for p in ps)
        dw = cash + mw
        o = {"startkapital": start, "cash": cash, "marktwert": mw, "depotwert": dw, "perf_eur": dw - start,
             "perf_pct": (dw - start) / start if start else 0.0, "invest_quote": mw / dw if dw else 0.0,
             "gebuehren": sum(t["ordergebuehr"] + t["fremdspesen"] for t in tx),
             "kest": sum(t["kest"] for t in tx), "realisiert": sum(t["realisiert"] for t in tx),
             "orders": sum(1 for t in tx if t["typ"] in ("Kauf", "Verkauf")), "positionen": len(ps)}
        if agent == "trading":
            exp = sum(p["exposure"] for p in ps)
            hoch = max([v["trading"] for v in st.get("verlauf", [])] + [dw])
            verk = sum(1 for t in tx if t["typ"] in ("Verkauf", "Knock-out"))
            o.update({"exposure": exp, "exposure_quote": exp / dw if dw else 0.0, "hoechststand": hoch,
                      "drawdown": dw / hoch - 1 if hoch else 0.0,
                      "zinsen": sum(t["kurswert"] for t in tx if t["typ"] == "Zinsen"),
                      "trefferquote": (sum(1 for t in tx if t["typ"] == "Verkauf" and t["realisiert"] > 0) / verk)
                      if verk else None})
        res[depot] = o
    if agent == "langfrist":
        g = {k: sum(res[d][k] for d in res) for k in ("startkapital", "cash", "marktwert", "depotwert", "perf_eur",
                                                      "gebuehren", "kest", "realisiert", "orders", "positionen")}
        g["perf_pct"] = g["perf_eur"] / g["startkapital"] if g["startkapital"] else 0.0
        g["invest_quote"] = g["marktwert"] / g["depotwert"] if g["depotwert"] else 0.0
        res["Gesamt"] = g
    for p in pos:
        dw = res[p["depot"]]["depotwert"]
        p["gewicht"] = p["marktwert"] / dw if dw else 0.0
    return res


def evaluate(agent, st, strict=True):
    rows, holdings, errors = compute(agent, st)
    pos, e2, warnings = positions(agent, st, holdings)
    if strict:
        errors += e2
    else:
        warnings += e2
    ov = overview(agent, st, rows, pos)
    for depot, o in ov.items():
        if o["cash"] < -0.005:
            errors.append(f"Cash im Depot {depot} ist negativ: {o['cash']:.2f} €")
    # Cash darf auch zwischendurch nie negativ werden
    for depot in CONF[agent]["depots"]:
        run = 0.0
        for i, t in enumerate(rows, 1):
            if t["depot"] == depot:
                run += t["cash"]
                if run < -0.005:
                    errors.append(f"Cash im Depot {depot} wird nach Transaktion {i} negativ ({run:.2f} €)")
                    break
    datums = [t["datum"] + (t.get("zeit") or "") for t in rows]
    if datums != sorted(datums):
        errors.append("Transaktionen sind nicht chronologisch sortiert (die KESt-Berechnung braucht die Reihenfolge)")
    return rows, pos, ov, errors, warnings


# ---------------------------------------------------------------- Ausgabe

def fmt(x, nd=2):
    return f"{x:,.{nd}f}".replace(",", " ").replace(".", ",")


def cmd_status(agent, st):
    rows, pos, ov, errors, warnings = evaluate(agent, st)
    print(f"== {agent} – Stand der Datei {CONF[agent]['state']} ==")
    for depot, o in ov.items():
        line = (f"[{depot}] Depotwert {fmt(o['depotwert'])} € | Cash {fmt(o['cash'])} € | Marktwert {fmt(o['marktwert'])} € | "
                f"Perf {fmt(o['perf_eur'])} € ({o['perf_pct']*100:.2f} %) | investiert {o['invest_quote']*100:.1f} % | "
                f"Gebühren {fmt(o['gebuehren'])} € | KESt {fmt(o['kest'])} € | realisiert {fmt(o['realisiert'])} € | "
                f"Orders {o['orders']} | Positionen {o['positionen']}")
        if agent == "trading":
            tq = "–" if o["trefferquote"] is None else f"{o['trefferquote']*100:.0f} %"
            line += (f" | Exposure {fmt(o['exposure'])} € ({o['exposure_quote']*100:.0f} %) | Höchststand "
                     f"{fmt(o['hoechststand'])} € | Drawdown {o['drawdown']*100:.2f} % | Zinsen {fmt(o['zinsen'])} € | "
                     f"Trefferquote {tq}")
        print(line)
    print("\nPositionen:")
    for p in pos:
        extra = ""
        if agent == "trading":
            extra = (f" | {p.get('typ')} {p.get('richtung') or ''} Hebel {p['hebel']:g} | Stop {p.get('stop')} | "
                     f"Ziel {p.get('ziel')} | KO {p.get('ko_schwelle')} | Kurszeit {p.get('kurszeit')}")
        else:
            extra = f" | Kursdatum {p.get('kursdatum')} | Review-Kurs {fmt(p['kaufkurs']*0.75)}" if p["depot"] == "Aktien" \
                else f" | Kursdatum {p.get('kursdatum')} | Zielgewicht {p.get('zielgewicht')}"
        print(f"  [{p['depot']}] {p['name']} ({p['isin']}): {p['stueck']:g} Stk, Ø {fmt(p['kaufkurs'], 4)}, "
              f"Kurs {fmt(p['kurs'], 4)}, Wert {fmt(p['marktwert'])} €, G/V {fmt(p['gv_eur'])} € "
              f"({p['gv_pct']*100:.2f} %), Gewicht {p['gewicht']*100:.1f} %, Kauf {p['kaufdatum']}{extra}")
    if not pos:
        print("  (keine)")
    print("\nLetzte Transaktionen:")
    for i, t in list(enumerate(rows, 1))[-12:]:
        print(f"  {i}. {t['datum']} {t.get('zeit') or ''} {t['depot']} {t['typ']} {t.get('name')} {t['stueck']:g} × "
              f"{fmt(t['kurs'], 4)} = {fmt(t['kurswert'])} | Gebühr {fmt(t['ordergebuehr'] + t['fremdspesen'])} | "
              f"KESt {fmt(t['kest'])} | Cash {fmt(t['cash'])} | realisiert {fmt(t['realisiert'])}")
    print("\nWatchlist:")
    for i, w in enumerate(st.get("watchlist", []), 1):
        print(f"  {i}. {w.get('datum')} {w.get('depot', '')} {w.get('name')} ({w.get('isin')}) – {w.get('status')}")
    vl = st.get("verlauf", [])
    if vl:
        print(f"\nLetzte Verlauf-Zeile: {vl[-1]}")
    jn = st.get("journal", [])
    print(f"Letzter Journal-Eintrag: {jn[-1] if jn else '–'}")
    report(errors, warnings)
    return errors


def report(errors, warnings):
    for w in warnings:
        print(f"WARNUNG: {w}")
    for e in errors:
        print(f"FEHLER: {e}")
    if not errors:
        print("Prüfung: OK")


def export(agent, st, zeit=None):
    rows, pos, ov, errors, warnings = evaluate(agent, st)
    report(errors, warnings)
    if errors:
        sys.exit("Export abgebrochen – erst die Fehler beheben.")
    t = now()
    money = ("startkapital", "cash", "marktwert", "depotwert", "perf_eur", "gebuehren", "kest", "realisiert",
             "exposure", "zinsen")

    def ovx(o, keys):
        return {k: (r2(o[k]) if k in money else o[k]) for k in keys}

    if agent == "langfrist":
        keys = ["startkapital", "cash", "marktwert", "depotwert", "perf_eur", "perf_pct", "invest_quote", "gebuehren",
                "kest", "realisiert", "orders", "positionen"]
        data = {"stand": t.strftime("%Y-%m-%d"),
                "uebersicht": {"aktien": ovx(ov["Aktien"], keys), "etf": ovx(ov["ETF"], keys),
                               "gesamt": ovx(ov["Gesamt"], keys)},
                "positionen": {"aktien": [], "etf": []}}
        for p in pos:
            data["positionen"]["aktien" if p["depot"] == "Aktien" else "etf"].append({
                "name": p["name"], "isin": p["isin"], "ticker": p.get("ticker", ""),
                "handelsplatz": p.get("handelsplatz", ""), "stueck": p["stueck"], "kaufkurs": round(p["kaufkurs"], 4),
                "kurs": p["kurs"], "kursdatum": p.get("kursdatum", ""), "marktwert": r2(p["marktwert"]),
                "gv_eur": r2(p["gv_eur"]), "gv_pct": p["gv_pct"], "gewicht": p["gewicht"],
                "kategorie": p.get("kategorie", ""), "region": p.get("region", ""), "kaufdatum": p["kaufdatum"],
                "these": p.get("these", "")})
        data["transaktionen"] = [{
            "datum": x["datum"], "depot": x["depot"], "typ": x["typ"], "name": x.get("name", ""),
            "isin": x.get("isin") or "", "handelsplatz": x.get("handelsplatz") or "", "stueck": x["stueck"],
            "kurs": x["kurs"], "kurswert": r2(x["kurswert"]), "ordergebuehr": x["ordergebuehr"],
            "fremdspesen": x["fremdspesen"], "kest": x["kest"], "cash": r2(x["cash"]), "realisiert": r2(x["realisiert"]),
            "begruendung": x.get("begruendung", "")} for x in rows]
        data["verlauf"] = [{"datum": v["datum"], "aktien": v["aktien"], "etf": v["etf"], "gesamt": v["gesamt"],
                            "benchmark": v.get("benchmark")} for v in st.get("verlauf", [])]
        data["journal"] = [{k: j.get(k, "") for k in JOURNAL_FIELDS[agent]} for j in st.get("journal", [])][-30:]
        data["watchlist"] = [{k: w.get(k, "") for k in WATCH_FIELDS[agent]} for w in st.get("watchlist", [])]
    else:
        keys = ["startkapital", "cash", "marktwert", "depotwert", "perf_eur", "perf_pct", "invest_quote", "exposure",
                "exposure_quote", "drawdown", "gebuehren", "kest", "realisiert", "zinsen", "trefferquote", "orders",
                "positionen"]
        data = {"stand": t.strftime("%Y-%m-%d"), "stand_zeit": zeit or t.strftime("%H:%M"),
                "uebersicht": {"trading": ovx(ov["Trading"], keys)},
                "positionen": {"trading": [{
                    "name": p["name"], "isin": p["isin"], "typ": p.get("typ", ""), "richtung": p.get("richtung", ""),
                    "hebel": p["hebel"], "stueck": p["stueck"], "kaufkurs": round(p["kaufkurs"], 4), "kurs": p["kurs"],
                    "kurszeit": p.get("kurszeit", ""), "marktwert": r2(p["marktwert"]), "exposure": r2(p["exposure"]),
                    "gv_eur": r2(p["gv_eur"]), "gv_pct": p["gv_pct"], "gewicht": p["gewicht"],
                    "basiswert": p.get("basiswert", ""), "basiswert_kurs": p.get("basiswert_kurs"),
                    "ko_schwelle": p.get("ko_schwelle"), "stop": p.get("stop"), "ziel": p.get("ziel"),
                    "emittent": p.get("emittent", ""), "kaufdatum": p["kaufdatum"], "these": p.get("these", "")}
                    for p in pos]}}
        data["transaktionen"] = [{
            "datum": x["datum"], "zeit": x.get("zeit", ""), "depot": "Trading", "typ": x["typ"],
            "name": x.get("name", ""), "isin": x.get("isin") or "", "produkt": x.get("produkt") or "",
            "stueck": x["stueck"], "kurs": x["kurs"], "kurswert": r2(x["kurswert"]), "ordergebuehr": x["ordergebuehr"],
            "fremdspesen": 0, "kest": x["kest"], "cash": r2(x["cash"]), "realisiert": r2(x["realisiert"]),
            "begruendung": x.get("begruendung", "")} for x in rows]
        data["verlauf"] = [{"datum": v["datum"], "zeit": v.get("zeit", ""), "trading": v["trading"],
                            "benchmark": v.get("benchmark")} for v in st.get("verlauf", [])]
        data["journal"] = [{"datum": j.get("datum", ""), "zeit": j.get("zeit", ""), "depot": "Trading",
                            "entscheidung": j.get("entscheidung", ""), "text": j.get("text", "")}
                           for j in st.get("journal", [])][-30:]
        data["watchlist"] = [{"datum": w.get("datum", ""), "depot": "Trading", "name": w.get("name", ""),
                              "isin": w.get("isin", ""), "these": w.get("these", ""), "einstieg": w.get("einstieg", ""),
                              "status": w.get("status", "")} for w in st.get("watchlist", [])]
    out = ROOT / CONF[agent]["data"]
    out.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{CONF[agent]['data']} geschrieben.")


# ---------------------------------------------------------------- Änderungen

def cmd_add(agent, st, liste, kv):
    t = now()
    if liste == "transaktionen":
        fields = TX_FIELDS[agent]
        kv.setdefault("datum", t.strftime("%Y-%m-%d"))
        if agent == "trading":
            kv.setdefault("zeit", t.strftime("%H:%M"))
        for need in ("typ", "name", "begruendung"):
            if not kv.get(need):
                sys.exit(f"transaktionen: {need}= fehlt")
    elif liste == "journal":
        fields = JOURNAL_FIELDS[agent]
        kv.setdefault("datum", t.strftime("%Y-%m-%d"))
        if agent == "trading":
            kv.setdefault("zeit", t.strftime("%H:%M"))
    elif liste == "watchlist":
        fields = WATCH_FIELDS[agent]
        kv.setdefault("datum", t.strftime("%Y-%m-%d"))
    else:
        sys.exit("LISTE muss transaktionen, journal oder watchlist sein (Verlauf: snapshot)")
    unknown = set(kv) - set(fields)
    if unknown:
        sys.exit(f"Unbekannte Felder für {liste}: {sorted(unknown)} – erlaubt: {fields}")
    row = {k: kv[k] for k in fields if k in kv}
    st.setdefault(liste, []).append(row)
    if liste == "transaktionen":
        _, _, _, errors, warnings = evaluate(agent, st, strict=False)
        if errors:
            report(errors, [])
            sys.exit("Transaktion NICHT gespeichert.")
    save(agent, st)
    print(f"{liste}: Zeile {len(st[liste])} angefügt: {row}")
    if liste == "transaktionen":
        for w in warnings:
            print(f"HINWEIS: {w}")


def cmd_pos(agent, st, isin, args):
    lst = st.setdefault("positionen", [])
    if args == ["--entfernen"]:
        st["positionen"] = [p for p in lst if p["isin"] != isin]
        save(agent, st)
        print(f"Stammdaten {isin} entfernt.")
        return
    kv = parse_kv(args)
    unknown = set(kv) - set(POS_FIELDS[agent])
    if unknown:
        sys.exit(f"Unbekannte Felder: {sorted(unknown)} – erlaubt: {POS_FIELDS[agent]}")
    p = next((p for p in lst if p["isin"] == isin), None)
    if p is None:
        p = {"isin": isin}
        lst.append(p)
    p.update(kv)
    save(agent, st)
    print(f"Position {isin}: {p}")


def cmd_watch(agent, st, nr, args):
    kv = parse_kv(args)
    wl = st.get("watchlist", [])
    i = int(nr) - 1
    if not 0 <= i < len(wl):
        sys.exit(f"Watchlist hat {len(wl)} Zeilen")
    unknown = set(kv) - set(WATCH_FIELDS[agent])
    if unknown:
        sys.exit(f"Unbekannte Felder: {sorted(unknown)}")
    wl[i].update(kv)
    save(agent, st)
    print(f"Watchlist {nr}: {wl[i]}")


def cmd_snapshot(agent, st, kv):
    rows, pos, ov, errors, warnings = evaluate(agent, st)
    if errors:
        report(errors, warnings)
        sys.exit("Kein Snapshot – erst die Fehler beheben.")
    t = now()
    datum = kv.get("datum") or t.strftime("%Y-%m-%d")
    vl = st.setdefault("verlauf", [])
    if agent == "langfrist":
        row = {"datum": datum, "aktien": r2(ov["Aktien"]["depotwert"]), "etf": r2(ov["ETF"]["depotwert"]),
               "gesamt": r2(ov["Gesamt"]["depotwert"]), "notiz": kv.get("notiz", ""), "benchmark": kv.get("benchmark")}
        vl[:] = [v for v in vl if v["datum"] != datum]  # eine Zeile je Datum
        vl.append(row)
    else:
        o = ov["Trading"]
        row = {"datum": datum, "zeit": kv.get("zeit") or t.strftime("%H:%M"), "trading": r2(o["depotwert"]),
               "cash": r2(o["cash"]), "exposure_quote": o["exposure_quote"], "notiz": kv.get("notiz", ""),
               "benchmark": kv.get("benchmark")}
        vl.append(row)
    st["stand"] = datum
    save(agent, st)
    print(f"Verlauf-Zeile: {row}")


def main():
    a = sys.argv[1:]
    if len(a) < 2 or a[0] not in CONF:
        sys.exit(__doc__)
    agent, cmd, rest = a[0], a[1], a[2:]
    st = load(agent)
    if cmd == "status":
        sys.exit(1 if cmd_status(agent, st) else 0)
    elif cmd == "check":
        _, _, _, errors, warnings = evaluate(agent, st)
        report(errors, warnings)
        sys.exit(1 if errors else 0)
    elif cmd == "add" and rest:
        cmd_add(agent, st, rest[0], parse_kv(rest[1:]))
    elif cmd == "pos" and rest:
        cmd_pos(agent, st, rest[0], rest[1:])
    elif cmd == "watch" and rest:
        cmd_watch(agent, st, rest[0], rest[1:])
    elif cmd == "snapshot":
        cmd_snapshot(agent, st, parse_kv(rest))
    elif cmd == "export":
        zeit = rest[rest.index("--zeit") + 1] if "--zeit" in rest else None
        export(agent, st, zeit)
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
