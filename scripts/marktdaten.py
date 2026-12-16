#!/usr/bin/env python3
"""Marktdaten für beide Agenten: Kurse mit Zeitstempel und Quelle, Marktüberblick, Intraday-Spannen, SEC-Meldungen.

Nur Python-Standardbibliothek. Braucht Internetzugang (die Cloud-Umgebung der Agenten hat ihn).

Befehle (PROFIL = langfrist | trading):
  python3 scripts/marktdaten.py depot PROFIL [--uebernehmen]
        Holt Kurse für alle Positionen, Watchlist-ISINs und den Vergleichsindex (iShares Core MSCI World),
        prüft Frische, Stop-Loss, Kursziel, Knock-out und Review-Kurs und schreibt alles nach
        state/marktdaten-PROFIL.json. Mit --uebernehmen werden Kurs, Kurszeit/Kursdatum und
        Basiswert-Kurs direkt in die Positionen von state/PROFIL.json geschrieben (über ledger.py-Logik).
  python3 scripts/marktdaten.py kurse PROFIL ISIN [ISIN ...]
        Kurse einzelner Werte (z. B. Kaufkandidaten oder ein gefundenes Hebelprodukt).
  python3 scripts/marktdaten.py markt
        Indizes, Futures, VIX, Renditen, EUR/USD, Öl, Gold, Krypto – mit Veränderung und Zeitstempel.
  python3 scripts/marktdaten.py spanne SYMBOL [--seit "JJJJ-MM-TT HH:MM"]
        Hoch/Tief/Letzter eines Basiswerts seit einem Zeitpunkt (Wien), 5-Minuten-Daten inkl. vor-/nachbörslich
        (Yahoo-Symbol, z. B. ^GDAXI, NVDA, BTC-EUR). Für die Knock-out-Prüfung seit dem letzten Lauf.
  python3 scripts/marktdaten.py sec TICKER [--anzahl N]
        Letzte Meldungen bei der US-Börsenaufsicht (10-Q, 10-K, 8-K …) mit Eingangszeit – Primärquelle.
  python3 scripts/marktdaten.py scan [PROFIL] [--top N] [--min-mcap MRD]
        Ideen-Scan: Gewinner/Verlierer der Indizes DAX, MDAX, SDAX, TecDAX, ATX, Euro Stoxx 50, Dow Jones,
        Nasdaq 100, S&P 500 (onvista); US-Gewinner/-Verlierer/-Umsätze mit Trend-Markierung (Yahoo-Screener);
        Trend-Aktien unabhängig von Indizes (viel gesuchte Werte, Wachstums-Tech, aggressive Nebenwerte – nur
        intakte Aufwärtstrends); Quartalszahlen heute und am nächsten Handelstag (Nasdaq); Krypto.
        Schreibt state/scan-PROFIL.json (Standard-PROFIL: trading).
  python3 scripts/marktdaten.py scan langfrist [--top N]
        Langfrist-Scan: Lücken-Analyse des Depots, Europa (DAX, MDAX, ATX, Euro Stoxx 50) mit Bewertung und Jahrestrend –
        Aufwärtstrends mit vernünftigem KGV und „Qualität im Ausverkauf“; USA-Screener für unterbewertetes Wachstum,
        unterbewertete Großwerte und Wachstums-Tech; ETF-Rotation (Region/Sektor gegenüber MSCI World).
  python3 scripts/marktdaten.py fundamental ISIN [ISIN ...]
        Steckbrief einer Aktie: KGV (aktuell und erwartet), PEG, Dividende, Gewinn je Aktie, Umsatzwachstum, Marge,
        Eigenkapitalrendite und -quote, 200-Tage-Linie, Performance, relative Stärke (Quelle onvista).
  python3 scripts/marktdaten.py etf ISIN [ISIN ...] [--kern]
        ETF-Prüfung nach den Regeln: Meldefonds-Status AT, TER, Fondsgröße, Ertragsverwendung, Replikation, Performance.
  python3 scripts/marktdaten.py luecken
        Lücken-Analyse des Langfrist-Depots: Sektoren und Regionen gegen die Grenzen, fehlende Sektoren, ETF-Kern/Satelliten.
  python3 scripts/marktdaten.py isin SUCHBEGRIFF
        ISIN zu Ticker oder Name finden (z. B. „AMD“, „Rheinmetall“), über die onvista-Suche.

Quellen: onvista (Kurse aller Handelsplätze mit Zeitstempel, bei Hebelprodukten Emittentenkurs, Hebel,
Knock-out-Schwelle und „Schwelle berührt“), Tradegate (Live-JSON), LS Exchange, Yahoo Finance
(Indizes, Intraday), SEC EDGAR. Jede Zeile nennt Quelle, Handelsplatz und Zeitstempel.
"""
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
TZ = ZoneInfo("Europe/Vienna")
UA = "Mozilla/5.0 (boersen-depot Simulation; https://claudeboerse.2ix.at/)"
SEC_UA = "boersen-depot-simulation noreply@claudeboerse.2ix.at"
BENCHMARK = "IE00B4L5Y983"  # iShares Core MSCI World (EUNL)

PROFILE = {
    # max_alter: Minuten, die ein Kurs für eine Order höchstens alt sein darf (Regeln der Agenten)
    "langfrist": {"max_alter": 30, "plaetze": ["GAT", "GER", "LSX", "TRO", "@DE"], "zeiten": ((8, 0), (22, 0))},
    "trading": {"max_alter": 15, "plaetze": ["LSX", "@DE", "GAT", "TRO"], "derivat": ["@DE", "LSX", "TRO", "SMT", "STU"],
                "zeiten": ((7, 30), (23, 0))},
}
PLATZ_NAME = {"GAT": "Tradegate", "GER": "Xetra", "LSX": "LS Exchange", "TRO": "gettex", "@DE": "außerbörslich (Emittent)",
              "SMT": "Frankfurt Zertifikate", "STU": "Stuttgart"}
KRYPTO = {"bitcoin": "BTC-EUR", "ethereum": "ETH-EUR", "solana": "SOL-EUR", "xrp": "XRP-EUR", "cardano": "ADA-EUR"}
MARKT = [("DAX", "^GDAXI"), ("ATX", "^ATX"), ("Euro Stoxx 50", "^STOXX50E"), ("S&P 500", "^GSPC"), ("Nasdaq 100", "^NDX"),
         ("Dow Jones", "^DJI"), ("S&P-500-Future", "ES=F"), ("Nasdaq-Future", "NQ=F"), ("Nikkei 225", "^N225"),
         ("VIX", "^VIX"), ("US-Rendite 10J (%)", "^TNX"), ("EUR/USD", "EURUSD=X"), ("Brent", "BZ=F"), ("Gold", "GC=F"),
         ("Bitcoin (EUR)", "BTC-EUR"), ("Ethereum (EUR)", "ETH-EUR")]


# ------------------------------------------------------------------ Hilfen
def jetzt():
    return datetime.now(TZ)


BROWSER = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36",
           "Accept": "application/json, text/plain, */*", "Origin": "https://www.nasdaq.com", "Referer": "https://www.nasdaq.com/"}


def hole(url, ua=UA, versuche=3, headers=None):
    """GET mit Wiederholung bei 429/5xx. Gibt Text zurück oder wirft RuntimeError."""
    letzter = None
    for i in range(versuche):
        try:
            req = urllib.request.Request(url, headers=headers or {"User-Agent": ua, "Accept-Language": "de-AT,de;q=0.9"})
            with urllib.request.urlopen(req, timeout=25) as r:
                return r.read().decode(r.headers.get_content_charset() or "utf-8", "replace")
        except urllib.error.HTTPError as e:
            letzter = f"HTTP {e.code}"
            if e.code in (429, 500, 502, 503, 504):
                time.sleep(2 + 3 * i)
                continue
            break
        except Exception as e:  # Netzwerk, Timeout
            letzter = str(e)
            time.sleep(1 + i)
    raise RuntimeError(f"{url}: {letzter}")


def zahl(v):
    """'1.315,60' | '258,70' | 258.7 → float."""
    if v is None or v == "":
        return None
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).strip().replace("\xa0", "")
    if "," in s:
        s = s.replace(".", "").replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None


def zeit_wien(iso):
    if not iso:
        return None
    d = datetime.fromisoformat(iso.replace("Z", "+00:00"))
    return d.astimezone(TZ)


def fmt_zeit(d):
    return d.strftime("%Y-%m-%d %H:%M:%S") if d else None


def handelszeit(profil, d):
    if d.weekday() >= 5:
        return False
    (h1, m1), (h2, m2) = PROFILE[profil]["zeiten"]
    t = d.hour * 60 + d.minute
    return h1 * 60 + m1 <= t <= h2 * 60 + m2


# ------------------------------------------------------------------ Quellen
_onvista_url = {}


def onvista(isin, url=None):
    """Snapshot einer onvista-Seite: alle Handelsplätze mit Zeitstempel, bei Derivaten Hebel/KO/Basiswert."""
    if not url:
        url = _onvista_url.get(isin)
    if not url:
        q = json.loads(hole("https://api.onvista.de/api/v1/instruments/query?searchValue=" + urllib.parse.quote(isin)))
        treffer = [x for x in q.get("list", []) if (x.get("urls") or {}).get("WEBSITE")]
        if not treffer:
            raise RuntimeError(f"onvista kennt {isin} nicht")
        url = treffer[0]["urls"]["WEBSITE"]
    _onvista_url[isin] = url
    h = hole(url)
    m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', h, re.S)
    if not m:
        raise RuntimeError(f"onvista: keine Daten auf {url}")
    s = json.loads(m.group(1))["props"]["pageProps"]["data"]["snapshot"]
    inst = s.get("instrument") or {}
    quotes = []
    for q in ((s.get("quoteList") or {}).get("list") or []):
        mk = q.get("market") or {}
        quotes.append({"platz": mk.get("codeExchange"), "platz_name": mk.get("nameExchange"),
                       "geld": zahl(q.get("bid")), "brief": zahl(q.get("ask")), "letzter": zahl(q.get("last")),
                       "zeit": zeit_wien(q.get("datetimeBid") or q.get("datetimeLast")),
                       "zeit_letzter": zeit_wien(q.get("datetimeLast")),
                       "hoch": zahl(q.get("high")), "tief": zahl(q.get("low"))})
    out = {"url": url, "name": inst.get("name"), "typ_onvista": inst.get("entitySubType") or inst.get("entityType"),
           "derivat": inst.get("entityType") == "DERIVATIVE", "quotes": quotes}
    if out["derivat"]:
        det = s.get("derivativesDetails") or {}
        fig = s.get("derivativesFigure") or {}
        out["recht"] = det.get("nameExerciseRight")  # CALL / PUT
        out["kategorie"] = (det.get("derivativesSubCategory") or {}).get("descriptionEntitySubType")
        out["emittent"] = (s.get("derivativesIssuer") or {}).get("name") or (det.get("officialName") or "").split(" ")[0]
        out["hebel"] = zahl(fig.get("gearingAsk") or fig.get("gearing"))
        und = ((s.get("derivativesUnderlyingList") or {}).get("list") or [{}])[0]
        ui = und.get("instrument") or {}
        uq = und.get("quote") or {}
        bf = und.get("derivativesBarrierFigureList") or {}
        out["basiswert"] = ui.get("name") or und.get("shortName")
        out["basiswert_isin"] = ui.get("isin")
        kands = [(zeit_wien(bf.get("datetimePriceUnderlying")), zahl(bf.get("priceUnderlying"))),
                 (zeit_wien(uq.get("datetimeLast")), zahl(uq.get("last")))]
        kands = [k for k in kands if k[0] and k[1] is not None]
        if kands:
            z, v = max(kands)
            out["basiswert_kurs"], out["basiswert_zeit"] = v, fmt_zeit(z)
        ko = [b for b in ((und.get("derivativesBarrierList") or {}).get("list") or []) if b.get("typeBarrier") == "KNOCK_OUT"]
        if ko:
            out["ko_schwelle"] = zahl(ko[0].get("barrier"))
            out["ko_beruehrt"] = bool(ko[0].get("hasBeenHit"))
    return out


def tradegate(isin):
    d = json.loads(hole("https://www.tradegatebsx.com/refresh.php?isin=" + isin))
    if not zahl(d.get("bid")) and not zahl(d.get("ask")):
        raise RuntimeError("Tradegate: kein Geld/Brief")
    # Live-Antwort ohne eigenen Zeitstempel: Abrufzeit verwenden (nur während der Handelszeit sinnvoll)
    return {"platz": "GAT", "platz_name": "Tradegate (live)", "geld": zahl(d.get("bid")), "brief": zahl(d.get("ask")),
            "letzter": zahl(d.get("last")), "hoch": zahl(d.get("high")), "tief": zahl(d.get("low")), "zeit": jetzt(),
            "zeit_letzter": None, "url": "https://www.tradegatebsx.com/orderbuch.php?isin=" + isin}


def ls_exchange(isin):
    such = json.loads(hole("https://www.ls-x.de/_rpc/json/.lstc/instrument/search/main?q=" + isin + "&localeId=2"))
    if not such:
        raise RuntimeError("LS Exchange kennt die ISIN nicht")
    url = "https://www.ls-x.de" + such[0]["link"]
    h = hole(url)
    f = dict(re.findall(r'field="(bid|ask|mid|midTime)"[^>]*>([^<]*)<', h))
    t = f.get("midTime")
    if zahl(f.get("bid")) is None and zahl(f.get("ask")) is None:
        raise RuntimeError("LS Exchange: kein Geld/Brief")
    if not t:
        raise RuntimeError("LS Exchange: kein Zeitstempel")
    hh, mm, ss = (int(x) for x in t.split(":"))
    z = jetzt().replace(hour=hh, minute=mm, second=ss, microsecond=0)
    if z > jetzt() + timedelta(minutes=5):  # Uhrzeit vom Vortag
        z -= timedelta(days=1)
    return {"platz": "LSX", "platz_name": "LS Exchange", "geld": zahl(f.get("bid")), "brief": zahl(f.get("ask")),
            "letzter": zahl(f.get("mid")), "hoch": None, "tief": None, "zeit": z, "zeit_letzter": None, "url": url}


def yahoo(symbol, rng="1d", interval="5m", prepost=False):
    url = (f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(symbol)}?range={rng}"
           f"&interval={interval}&includePrePost={'true' if prepost else 'false'}")
    r = json.loads(hole(url))["chart"]["result"][0]
    return r


# ------------------------------------------------------------------ Kurs eines Werts
def kurs(isin, profil, name_hint="", typ_hint="", url_hint=None):
    """Bester Kurs für das Profil: bevorzugter Handelsplatz, frisch wenn möglich. Gibt dict mit Quelle zurück."""
    p = PROFILE[profil]
    max_alter = p["max_alter"]
    n = jetzt()
    fehler = []
    info = {}
    kandidaten = []
    try:
        info = onvista(isin, url_hint)
        plaetze = p.get("derivat", p["plaetze"]) if info.get("derivat") else p["plaetze"]
        for code in plaetze:
            for q in info["quotes"]:
                if q["platz"] == code and q["geld"] and q["zeit"]:
                    kandidaten.append(dict(q, quelle="onvista", url=info["url"]))
                    break
    except Exception as e:
        fehler.append(f"onvista: {e}")
    # Ersatzquellen direkt vom Handelsplatz
    # Ist kein Kurs jünger als 5 Minuten, zusätzlich live beim Handelsplatz nachfragen
    if handelszeit(profil, n) and not any((n - k["zeit"]).total_seconds() / 60 <= 5 for k in kandidaten):
        ersatz = [tradegate, ls_exchange] if profil == "langfrist" else [ls_exchange, tradegate]
        if info.get("derivat"):
            ersatz = []
        for fn in ersatz:
            try:
                kandidaten.append(dict(fn(isin), quelle=fn.__name__))
                break
            except Exception as e:
                fehler.append(f"{fn.__name__}: {e}")
    # Krypto über Yahoo
    if not kandidaten:
        sym = next((v for k, v in KRYPTO.items() if k in f"{name_hint} {typ_hint}".lower()), None)
        if sym:
            try:
                m = yahoo(sym)["meta"]
                z = datetime.fromtimestamp(m["regularMarketTime"], timezone.utc).astimezone(TZ)
                kandidaten.append({"platz": "YF", "platz_name": f"Yahoo {sym} (Referenzkurs, kein Geld/Brief)",
                                   "geld": m["regularMarketPrice"], "brief": m["regularMarketPrice"],
                                   "letzter": m["regularMarketPrice"], "zeit": z, "quelle": "yahoo",
                                   "url": f"https://finance.yahoo.com/quote/{sym}"})
            except Exception as e:
                fehler.append(f"yahoo: {e}")
    if not kandidaten:
        return {"isin": isin, "name": name_hint or info.get("name"), "fehler": "; ".join(fehler) or "kein Kurs"}
    frisch = [k for k in kandidaten if (n - k["zeit"]).total_seconds() / 60 <= 5] or \
        [k for k in kandidaten if (n - k["zeit"]).total_seconds() / 60 <= max_alter]
    k = frisch[0] if frisch else max(kandidaten, key=lambda k: k["zeit"])
    alter = round((n - k["zeit"]).total_seconds() / 60, 1)
    ok = alter <= max_alter and handelszeit(profil, n)
    grund = "" if ok else ("außerhalb der Handelszeit" if not handelszeit(profil, n) else f"älter als {max_alter} min")
    out = {"isin": isin, "name": name_hint or info.get("name"), "quelle": k["quelle"],
           "platz": PLATZ_NAME.get(k["platz"], k.get("platz_name") or k["platz"]), "url": k.get("url"),
           "geld": k["geld"], "brief": k["brief"], "letzter": k.get("letzter"), "hoch": k.get("hoch"), "tief": k.get("tief"),
           "zeit": fmt_zeit(k["zeit"]), "alter_min": alter, "order_tauglich": ok, "grund": grund}
    for f in ("derivat", "recht", "kategorie", "emittent", "hebel", "basiswert", "basiswert_isin", "basiswert_kurs",
              "basiswert_zeit", "ko_schwelle", "ko_beruehrt"):
        if info.get(f) is not None:
            out[f] = info[f]
    if fehler:
        out["hinweise"] = fehler
    return out


def zeile(k):
    if k.get("fehler"):
        return f"  {k['isin']} {k.get('name') or ''}: KEIN KURS – {k['fehler']}"
    s = (f"  {k['isin']} {(k.get('name') or '')[:38]:38} Geld {k['geld']} / Brief {k['brief']} | {k['platz']} "
         f"{k['zeit']} ({k['alter_min']} min) {'ORDER-TAUGLICH' if k['order_tauglich'] else 'nur Bewertung: ' + k['grund']}")
    if k.get("derivat"):
        s += (f"\n      {k.get('kategorie') or ''} {k.get('recht') or ''} | Emittent {k.get('emittent')} | Hebel "
              f"{k.get('hebel') and round(k['hebel'], 2)} | Basiswert {k.get('basiswert')} {k.get('basiswert_kurs')} "
              f"({k.get('basiswert_zeit')}) | KO {k.get('ko_schwelle')}{' – KO BERÜHRT!' if k.get('ko_beruehrt') else ''}")
    return s


# ------------------------------------------------------------------ Befehle
def cmd_kurse(profil, isins):
    for isin in isins:
        print(zeile(kurs(isin, profil)))
        time.sleep(0.4)


def cmd_depot(profil, uebernehmen):
    sys.path.insert(0, str(ROOT / "scripts"))
    import ledger  # noqa: E402  (gleiche Berechnung wie die Buchhaltung)
    st = ledger.load(profil)
    _, pos, ov, _, _ = ledger.evaluate(profil, st, strict=False)
    alt = {}
    f = ROOT / f"state/marktdaten-{profil}.json"
    if f.exists():
        try:
            alt = {k["isin"]: k.get("url") for k in json.loads(f.read_text("utf-8")).get("kurse", []) if k.get("url")}
        except Exception:
            pass
    werte = [(p["isin"], p.get("name", ""), p.get("typ", ""), "Position") for p in pos]
    for w in st.get("watchlist", []):
        i = (w.get("isin") or "").strip()
        if re.fullmatch(r"[A-Z]{2}[A-Z0-9]{9}\d", i) and i not in [x[0] for x in werte] \
                and not re.search(r"verworfen|gekauft|eröffnet", str(w.get("status", "")), re.I):
            werte.append((i, w.get("name", ""), "", "Watchlist"))
    if BENCHMARK not in [x[0] for x in werte]:
        werte.append((BENCHMARK, "iShares Core MSCI World (Vergleichsindex)", "", "Vergleichsindex"))
    ergebnisse, warnungen = [], []
    print(f"== Marktdaten {profil} – {fmt_zeit(jetzt())} (Wien), Order-Grenze {PROFILE[profil]['max_alter']} min ==")
    for isin, name, typ, rolle in werte:
        k = kurs(isin, profil, name, typ, alt.get(isin))
        k["rolle"] = rolle
        p = next((x for x in pos if x["isin"] == isin), None)
        if p and not k.get("fehler"):
            g = k["geld"]
            if profil == "trading":
                if p.get("stop") and g is not None and g <= float(p["stop"]):
                    warnungen.append(f"STOP-LOSS: {name} Geld {g} ≤ Stop {p['stop']}")
                if p.get("ziel") and g is not None and g >= float(p["ziel"]):
                    warnungen.append(f"KURSZIEL: {name} Geld {g} ≥ Ziel {p['ziel']}")
                if k.get("ko_beruehrt"):
                    warnungen.append(f"KNOCK-OUT laut onvista: {name} – Schwelle {k.get('ko_schwelle')} berührt")
                ko = k.get("ko_schwelle") or (float(p["ko_schwelle"]) if p.get("ko_schwelle") else None)
                bk = k.get("basiswert_kurs")
                if ko and bk:
                    k["ko_abstand_pct"] = round(abs(bk / ko - 1) * 100, 2)
                    if k["ko_abstand_pct"] < 3:
                        warnungen.append(f"KO-NÄHE: {name} Basiswert {bk} nur {k['ko_abstand_pct']} % von KO {ko}")
            else:
                if p["depot"] == "Aktien" and (k.get("letzter") or g) is not None \
                        and (k.get("letzter") or g) < p["kaufkurs"] * 0.75:
                    warnungen.append(f"REVIEW-KURS unterschritten: {name} {k.get('letzter') or g} < "
                                     f"{round(p['kaufkurs'] * 0.75, 2)}")
        ergebnisse.append(k)
        print(f"[{rolle}]" + zeile(k)[1:])
        time.sleep(0.4)
    if uebernehmen:
        st = ledger.load(profil)
        n = 0
        for k in ergebnisse:
            if k["rolle"] != "Position" or k.get("fehler") or k.get("geld") is None:
                continue
            p = next((x for x in st.get("positionen", []) if x["isin"] == k["isin"]), None)
            if not p:
                continue
            if profil == "trading":
                p["kurs"] = k["geld"]
                p["kurszeit"] = k["zeit"][:16]
                if k.get("basiswert_kurs") is not None:
                    p["basiswert_kurs"] = k["basiswert_kurs"]
            else:
                p["kurs"] = k.get("letzter") or round((k["geld"] + k["brief"]) / 2, 4)
                p["kursdatum"] = k["zeit"][:10]
            n += 1
        ledger.save(profil, st)
        print(f"\n{n} Positionskurse in state/{profil}.json übernommen "
              f"({'Geldkurs' if profil == 'trading' else 'letzter Kurs'}).")
    bench = next((k for k in ergebnisse if k["isin"] == BENCHMARK and not k.get("fehler")), None)
    if bench:
        print(f"\nVergleichsindex für snapshot: benchmark={bench.get('letzter') or bench['geld']}")
    print("\nWarnungen:" if warnungen else "\nWarnungen: keine")
    for w in warnungen:
        print("  " + w)
    f.write_text(json.dumps({"zeit": fmt_zeit(jetzt()), "profil": profil, "warnungen": warnungen, "kurse": ergebnisse},
                            ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"\nGespeichert: state/marktdaten-{profil}.json")


def cmd_markt():
    print(f"== Marktüberblick {fmt_zeit(jetzt())} (Wien) – Quelle Yahoo Finance ==")
    for name, sym in MARKT:
        try:
            m = yahoo(sym)["meta"]
            p, vc = m.get("regularMarketPrice"), m.get("chartPreviousClose") or m.get("previousClose")
            z = datetime.fromtimestamp(m["regularMarketTime"], timezone.utc).astimezone(TZ)
            ch = f"{(p / vc - 1) * 100:+.2f} %" if p and vc else "–"
            print(f"  {name:22} {p:>12,.2f} {ch:>9}  ({z:%d.%m. %H:%M})")
        except Exception as e:
            print(f"  {name:22} – {e}")
        time.sleep(0.2)


def cmd_spanne(symbol, seit):
    t0 = datetime.strptime(seit, "%Y-%m-%d %H:%M").replace(tzinfo=TZ) if seit else jetzt() - timedelta(hours=12)
    r = yahoo(symbol, rng="5d", interval="5m", prepost=True)
    ts, q = r.get("timestamp") or [], r["indicators"]["quote"][0]
    hoch = tief = None
    t_hoch = t_tief = None
    for i, t in enumerate(ts):
        z = datetime.fromtimestamp(t, timezone.utc).astimezone(TZ)
        if z < t0:
            continue
        h, l = q["high"][i], q["low"][i]
        if h is not None and (hoch is None or h > hoch):
            hoch, t_hoch = h, z
        if l is not None and (tief is None or l < tief):
            tief, t_tief = l, z
    m = r["meta"]
    z = datetime.fromtimestamp(m["regularMarketTime"], timezone.utc).astimezone(TZ)
    print(f"{symbol} seit {t0:%Y-%m-%d %H:%M}: Hoch {hoch} ({t_hoch and f'{t_hoch:%d.%m. %H:%M}'}), "
          f"Tief {tief} ({t_tief and f'{t_tief:%d.%m. %H:%M}'}), letzter {m.get('regularMarketPrice')} "
          f"({z:%d.%m. %H:%M}) {m.get('currency')} – Quelle Yahoo Finance, 5-min-Kerzen inkl. vor-/nachbörslich")


def cmd_sec(ticker, anzahl):
    tick = json.loads(hole("https://www.sec.gov/files/company_tickers.json", ua=SEC_UA))
    cik = next((v["cik_str"] for v in tick.values() if v["ticker"].upper() == ticker.upper()), None)
    if cik is None:
        sys.exit(f"Ticker {ticker} bei der SEC nicht gefunden")
    d = json.loads(hole(f"https://data.sec.gov/submissions/CIK{int(cik):010d}.json", ua=SEC_UA))
    r = d["filings"]["recent"]
    print(f"SEC EDGAR – {d.get('name')} (CIK {cik}), letzte {anzahl} Meldungen (Eingang in Wiener Zeit):")
    for i in range(min(anzahl, len(r["form"]))):
        acc = r["accessionNumber"][i].replace("-", "")
        url = f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{acc}/{r['primaryDocument'][i]}"
        eing = zeit_wien(r['acceptanceDateTime'][i])
        print(f"  {r['form'][i]:8} eingereicht {eing:%Y-%m-%d %H:%M}  "
              f"Bericht vom {r['reportDate'][i] or '–'}  {url}")


# ------------------------------------------------------------------ Ideen-Scan
INDIZES = [("DAX", "DE0008469008"), ("MDAX", "DE0008467416"), ("SDAX", "DE0009653386"), ("TecDAX", "DE0007203275"),
           ("ATX", "AT0000999982"), ("Euro Stoxx 50", "EU0009658145"), ("Dow Jones", "US2605661048"),
           ("Nasdaq 100", "US6311011026"), ("S&P 500", "US78378X1072")]
KRYPTO_SCAN = ["BTC-EUR", "ETH-EUR", "SOL-EUR", "XRP-EUR", "ADA-EUR", "DOGE-EUR", "AVAX-EUR", "LINK-EUR"]
SCREENER = [("US-Gewinner", "day_gainers"), ("US-Verlierer", "day_losers"), ("US-meistgehandelt", "most_actives")]
TREND_SCREENER = [("Wachstums-Tech", "growth_technology_stocks"), ("Aggressive Nebenwerte", "aggressive_small_caps"),
                  ("Small-Cap-Gewinner", "small_cap_gainers")]


def yahoo_screener(scr_id, n=25):
    d = json.loads(hole(f"https://query1.finance.yahoo.com/v1/finance/screener/predefined/saved?scrIds={scr_id}&count={n}"))
    return d["finance"]["result"][0].get("quotes", [])


def trend_label(p, s50, s200):
    if not (p and s50 and s200):
        return "?"
    if p > s50 > s200:
        return "Aufwärtstrend"
    if p < s50 < s200:
        return "Abwärtstrend"
    return "gemischt"


def trend_aus_quote(q):
    p, hi = q.get("regularMarketPrice"), q.get("fiftyTwoWeekHigh")
    return {"trend": trend_label(p, q.get("fiftyDayAverage"), q.get("twoHundredDayAverage")),
            "abstand_52w_hoch_pct": round((p / hi - 1) * 100, 1) if p and hi else None,
            "perf_52w_pct": round(q["fiftyTwoWeekChangePercent"], 1) if q.get("fiftyTwoWeekChangePercent") is not None else None}


def trend_aus_chart(sym):
    """Trenddaten aus dem Jahreschart: 50/200-Tage-Linie, Abstand zum 52-Wochen-Hoch, Performance 1M/3M/1J."""
    r = yahoo(sym, rng="1y", interval="1d")
    c = [x for x in r["indicators"]["quote"][0]["close"] if x is not None]
    m = r["meta"]
    if len(c) < 60 or m.get("instrumentType") not in (None, "EQUITY"):
        return None
    p = m.get("regularMarketPrice") or c[-1]
    s50 = sum(c[-50:]) / 50
    s200 = sum(c[-200:]) / min(200, len(c))
    hi = max(c)
    perf = lambda n: round((p / c[-n - 1] - 1) * 100, 1) if len(c) > n else None
    prev = m.get("chartPreviousClose") or c[-2]
    return {"symbol": sym, "name": m.get("longName") or m.get("shortName"), "kurs": p, "waehrung": m.get("currency"),
            "veraenderung_pct": round((p / c[-2] - 1) * 100, 2) if len(c) > 1 else None,
            "trend": trend_label(p, s50, s200), "abstand_52w_hoch_pct": round((p / hi - 1) * 100, 1),
            "perf_1m_pct": perf(21), "perf_3m_pct": perf(63), "perf_52w_pct": round((p / c[0] - 1) * 100, 1),
            "zeit": fmt_zeit(datetime.fromtimestamp(m["regularMarketTime"], timezone.utc).astimezone(TZ))}


def index_top_flop(isin):
    q = json.loads(hole("https://api.onvista.de/api/v1/instruments/query?searchValue=" + isin))
    url = next(x["urls"]["WEBSITE"] for x in q["list"] if x.get("entityType") == "INDEX")
    h = hole(url.replace("/index/", "/index/top-flop/"))
    d = json.loads(re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', h, re.S).group(1))["props"]["pageProps"]["data"]

    def eintrag(e):
        i = e.get("instrument") or {}
        return {"name": i.get("name"), "isin": i.get("isin"), "symbol": i.get("homeSymbol") or i.get("symbol"),
                "kurs": zahl(e.get("last")), "waehrung": e.get("isoCurrency"),
                "veraenderung_pct": round(zahl(e.get("performancePct")) or 0, 2), "zeit": fmt_zeit(zeit_wien(e.get("datetimeLast")))}
    return [eintrag(e) for e in d.get("topList", [])], [eintrag(e) for e in d.get("flopList", [])]


def naechster_handelstag(d):
    d = d + timedelta(days=1)
    while d.weekday() >= 5:
        d += timedelta(days=1)
    return d


def nasdaq_earnings(datum):
    d = json.loads(hole(f"https://api.nasdaq.com/api/calendar/earnings?date={datum:%Y-%m-%d}", headers=BROWSER, versuche=2))
    rows = ((d.get("data") or {}).get("rows")) or []
    out = []
    for r in rows:
        mc = zahl(str(r.get("marketCap", "")).replace("$", "").replace(",", ""))
        zeit = {"time-pre-market": "vorbörslich", "time-after-hours": "nachbörslich"}.get(r.get("time"), "Zeit offen")
        out.append({"symbol": r.get("symbol"), "name": r.get("name"), "mcap_mrd": mc and round(mc / 1e9, 1),
                    "zeit": zeit, "eps_erwartung": r.get("epsForecast"), "eps_vorjahr": r.get("lastYearEPS")})
    return out


def us_zeile(q, mit_mcap=True):
    vol, avg = q.get("regularMarketVolume") or 0, q.get("averageDailyVolume3Month") or 0
    z = {"symbol": q.get("symbol"), "name": q.get("shortName") or q.get("longName"), "kurs": q.get("regularMarketPrice"),
         "veraenderung_pct": round(q.get("regularMarketChangePercent") or 0, 2),
         "rel_volumen": round(vol / avg, 1) if avg else None, "mcap_mrd": round((q.get("marketCap") or 0) / 1e9, 1),
         "zeit": q.get("regularMarketTime") and fmt_zeit(datetime.fromtimestamp(q["regularMarketTime"], timezone.utc).astimezone(TZ))}
    z.update(trend_aus_quote(q))
    return z


def druck_us(z):
    rv = f", Umsatz {z['rel_volumen']}× Ø" if z.get("rel_volumen") else ""
    hoch = f", {z['abstand_52w_hoch_pct']:+.1f} % vom 52W-Hoch" if z.get("abstand_52w_hoch_pct") is not None else ""
    j = f", 1J {z['perf_52w_pct']:+.0f} %" if z.get("perf_52w_pct") is not None else ""
    m = f", 1M {z['perf_1m_pct']:+.1f} %, 3M {z['perf_3m_pct']:+.1f} %" if z.get("perf_1m_pct") is not None else ""
    mc = f" MCap {z['mcap_mrd']} Mrd" if z.get("mcap_mrd") else ""
    print(f"  {z['symbol']:7} {str(z['name'])[:30]:30} {z['veraenderung_pct']:+7.2f} %  {z['kurs']}{mc}{rv} | "
          f"{z['trend']}{hoch}{m}{j}")


def cmd_scan(profil, top, min_mcap):
    n = jetzt()
    erg = {"zeit": fmt_zeit(n), "profil": profil, "min_mcap_mrd": min_mcap}
    print(f"== Ideen-Scan {fmt_zeit(n)} (Wien) – je Liste bis {top} Werte, US-Werte ab {min_mcap} Mrd. Marktkapitalisierung ==")
    print("Trend: Aufwärtstrend = Kurs > 50-Tage-Linie > 200-Tage-Linie; Abwärtstrend umgekehrt. "
          "Vor 15:30 Wien zeigen US-Listen die letzte US-Sitzung.")

    # 1) Indizes: Gewinner und Verlierer über alle Mitglieder
    erg["indizes"] = {}
    for name, isin in INDIZES:
        try:
            tops, flops = index_top_flop(isin)
        except Exception as e:
            print(f"\n{name}: nicht verfügbar – {e}")
            continue
        k = max(1, top // 2)
        auswahl = tops[:k] + flops[:k]
        erg["indizes"][name] = auswahl
        stand = max((w["zeit"] or "" for w in auswahl), default="?")[:16]
        print(f"\n{name} – Gewinner und Verlierer (Stand {stand}, Quelle onvista):")
        for w in auswahl:
            print(f"  {w['isin']} {str(w['name'])[:30]:30} {w['veraenderung_pct']:+7.2f} %  {w['kurs']} {w['waehrung'] or ''}"
                  f"{'  (' + w['symbol'] + ')' if w.get('symbol') and w['waehrung'] == 'USD' else ''}")
        time.sleep(0.3)

    # 2) USA gesamt: Screener mit Trend-Markierung
    for titel, sid in SCREENER:
        try:
            qs = [q for q in yahoo_screener(sid, 60) if (q.get("marketCap") or 0) / 1e9 >= min_mcap]
        except Exception as e:
            print(f"\n{titel}: nicht verfügbar – {e}")
            continue
        zeilen = [us_zeile(q) for q in qs[:top]]
        erg[sid] = zeilen
        print(f"\n{titel} (Stand {zeilen[0]['zeit'][:16] if zeilen else '?'}, Quelle Yahoo Finance):")
        for z in zeilen:
            druck_us(z)
        time.sleep(0.3)

    # 3) Trend-Aktien unabhängig von Indizes
    trend, gesehen = [], set()
    try:
        tr = json.loads(hole("https://query1.finance.yahoo.com/v1/finance/trending/US?count=20"))
        syms = [q["symbol"] for q in tr["finance"]["result"][0].get("quotes", [])]
    except Exception as e:
        syms = []
        print(f"\nViel gesuchte Werte: nicht verfügbar – {e}")
    print(f"\nTrend-Aktien – gerade viel gesucht in den USA (Quelle Yahoo Finance, Trenddaten aus dem Jahreschart):")
    for sym in syms:
        if sym in gesehen or "^" in sym or "=" in sym or sym.endswith("-USD"):
            continue
        gesehen.add(sym)
        try:
            z = trend_aus_chart(sym)
        except Exception:
            z = None
        if z:
            z["quelle"] = "viel gesucht"
            trend.append(z)
            druck_us(z)
        time.sleep(0.2)
    for titel, sid in TREND_SCREENER:
        try:
            qs = yahoo_screener(sid, 60)
        except Exception as e:
            print(f"\n{titel}: nicht verfügbar – {e}")
            continue
        grenze = 0.3 if "small" in sid else min_mcap
        kand = [us_zeile(q) for q in qs if (q.get("marketCap") or 0) / 1e9 >= grenze and q.get("symbol") not in gesehen]
        kand = [z for z in kand if z["trend"] == "Aufwärtstrend" and (z["abstand_52w_hoch_pct"] or -99) >= -15]
        kand.sort(key=lambda z: -(z["perf_52w_pct"] or 0))
        print(f"\nTrend-Aktien – {titel}, nur intakte Aufwärtstrends nahe dem 52W-Hoch (Quelle Yahoo Finance):")
        for z in kand[:top]:
            gesehen.add(z["symbol"])
            z["quelle"] = titel
            trend.append(z)
            druck_us(z)
        if not kand:
            print("  (keine)")
        time.sleep(0.3)
    erg["trend"] = trend

    # 4) Quartalszahlen heute und am nächsten Handelstag
    erg["earnings"] = {}
    for d in (n.date(), naechster_handelstag(n.date())):
        try:
            rows = [r for r in nasdaq_earnings(d) if (r["mcap_mrd"] or 0) >= min_mcap]
        except Exception as e:
            print(f"\nQuartalszahlen {d:%d.%m.}: nicht verfügbar – {e}")
            continue
        rows.sort(key=lambda r: -(r["mcap_mrd"] or 0))
        erg["earnings"][d.isoformat()] = rows[:top * 2]
        print(f"\nQuartalszahlen USA {['Mo', 'Di', 'Mi', 'Do', 'Fr', 'Sa', 'So'][d.weekday()]} {d:%d.%m.} "
              f"(Quelle Nasdaq, nach Marktkapitalisierung):")
        for r in rows[:top * 2]:
            print(f"  {r['symbol']:7} {str(r['name'])[:30]:30} {r['zeit']:12} MCap {r['mcap_mrd']} Mrd  "
                  f"EPS-Erwartung {r['eps_erwartung'] or '–'} (Vorjahr {r['eps_vorjahr'] or '–'})")
        if not rows:
            print("  (keine ab der Mindestgröße)")

    # 5) Krypto
    erg["krypto"] = []
    print("\nKrypto (EUR, Veränderung zum Vortag, Quelle Yahoo Finance):")
    for sym in KRYPTO_SCAN:
        try:
            m = yahoo(sym)["meta"]
            p, vc = m.get("regularMarketPrice"), m.get("chartPreviousClose")
            ch = round((p / vc - 1) * 100, 2) if p and vc else None
            erg["krypto"].append({"symbol": sym, "kurs": p, "veraenderung_pct": ch})
            print(f"  {sym:9} {p:>12,.4f} €  {ch:+.2f} %")
        except Exception as e:
            print(f"  {sym:9} – {e}")
        time.sleep(0.2)

    f = ROOT / f"state/scan-{profil}.json"
    f.write_text(json.dumps(erg, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"\nGespeichert: state/scan-{profil}.json – ISIN zu einem US-Ticker: python3 scripts/marktdaten.py isin TICKER")


# ------------------------------------------------------------------ Langfrist: Steckbriefe, ETF-Check, Lücken, Scan
from concurrent.futures import ThreadPoolExecutor

YAHOO_SUFFIX = {"GER": ".DE", "VIE": ".VI", "PAR": ".PA", "AMS": ".AS", "MCE": ".MC", "BRU": ".BR", "MIL": ".MI",
                "HEL": ".HE", "LIS": ".LS", "DUB": ".IR", "SWX": ".SW", "STO": ".ST", "CPH": ".CO", "OSL": ".OL"}
SEKTOREN = ["Technologie", "Kommunikation", "Gesundheit", "Finanzen", "Industrie", "Konsum zyklisch", "Konsum Basis",
            "Energie", "Versorger", "Grundstoffe", "Immobilien"]
# Region- und Sektor-ETFs für die Satelliten-Rotation (Prüfung von TER/Meldefonds vor jedem Kauf mit `etf`)
ETF_ROTATION = [
    ("IE00B4L5Y983", "MSCI World (Referenz)"), ("IE00B5BMR087", "S&P 500"), ("IE00B53SZB19", "Nasdaq 100"),
    ("IE00B4K48X80", "MSCI Europe"), ("LU0274211480", "DAX"), ("IE00B4L5YX21", "MSCI Japan IMI"),
    ("IE00BKM4GZ66", "MSCI EM IMI"), ("IE00BZCQB185", "MSCI India"), ("IE00BJ5JPG56", "MSCI China"),
    ("IE00BF4RFH31", "MSCI World Small Cap"), ("IE00B43HR379", "S&P 500 Gesundheit"),
    ("IE00BM67HK77", "MSCI World Gesundheit"), ("IE00B3WJKG14", "S&P 500 Informationstechnologie"),
    ("IE00BM67HT60", "MSCI World IT"), ("IE00BMC38736", "Halbleiter (VanEck)"), ("IE00BYZK4552", "Automation & Robotik"),
    ("IE00BYXG2H39", "Nasdaq US Biotech"), ("IE00B1XNHC34", "Global Clean Energy"), ("IE000YYE6WK5", "Verteidigung (VanEck)"),
]


def ov_snapshot(isin):
    q = json.loads(hole("https://api.onvista.de/api/v1/instruments/query?searchValue=" + urllib.parse.quote(isin)))
    treffer = [x for x in q.get("list", []) if (x.get("urls") or {}).get("WEBSITE") and (x.get("isin") in (isin, None))]
    if not treffer:
        raise RuntimeError(f"onvista kennt {isin} nicht")
    url = treffer[0]["urls"]["WEBSITE"]
    h = hole(url)
    d = json.loads(re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', h, re.S).group(1))
    return url, d["props"]["pageProps"]["data"]["snapshot"]


def sektor_norm(text):
    t = str(text or "").lower()
    regeln = [("Kommunikation", ("kommunikation", "telekom", "medien", "internet")),
              ("Technologie", ("tech", "software", "halbleiter", "informationstechn", " it", "computer", "elektronik")),
              ("Gesundheit", ("gesund", "pharma", "medizin", "biotech")), ("Finanzen", ("finanz", "bank", "versicher")),
              ("Konsum Basis", ("basis", "lebensmittel", "getränk", "nahrung", "haushalt", "tabak")),
              ("Konsum zyklisch", ("konsum", "einzelhandel", "auto", "luxus", "freizeit", "reise", "bekleidung")),
              ("Energie", ("energie", "öl", "gas", "erdöl")), ("Versorger", ("versorg", "strom", "wasser")),
              ("Grundstoffe", ("chemie", "rohstoff", "grundstoff", "bergbau", "stahl", "metall", "papier")),
              ("Immobilien", ("immobil",)),
              ("Industrie", ("industrie", "rüstung", "verteidig", "luftfahrt", "maschinen", "logistik", "bau", "transport"))]
    for name, keys in regeln:
        if any(k in t for k in keys):
            return name
    return "Sonstige"


def region_norm(text):
    t = str(text or "").lower()
    wort = lambda *ks: any(re.search(rf"\b{re.escape(k)}\b", t) for k in ks)
    if wort("usa", "us", "nordamerika", "kanada", "vereinigte staaten"):
        return "Nordamerika"
    if wort("japan", "asien", "china", "taiwan", "korea", "indien", "em", "schwellenländer", "lateinamerika", "brasilien"):
        return "Asien/Schwellenländer"
    if wort("europa", "eu", "at", "de", "cee", "österreich", "deutschland", "frankreich", "schweiz", "uk", "niederlande"):
        return "Europa"
    return "Sonstige"


def fundamental(isin):
    url, s = ov_snapshot(isin)
    inst, comp = s.get("instrument") or {}, s.get("company") or {}
    br = comp.get("branch") or {}
    jahr = jetzt().year
    fund = {str(e.get("label")): e for e in ((s.get("stocksCnFundamentalList") or {}).get("list") or [])}
    fin = {str(e.get("label")): e for e in ((s.get("stocksCnFinancialList") or {}).get("list") or [])}
    bil = [e for e in ((s.get("stocksBalanceSheetList") or {}).get("list") or [])]
    tech, perf = s.get("stocksCnTechnical") or {}, s.get("cnPerformance") or {}
    q = s.get("quote") or {}

    def f(lbl, key, d):
        v = (d.get(lbl) or {}).get(key)
        return round(v, 2) if isinstance(v, (int, float)) else None
    kgv = {lbl: f(lbl, "cnPer", fund) for lbl in (str(jahr - 1), f"{jahr}e", f"{jahr + 1}e", f"{jahr + 2}e") if lbl in fund}
    eps = {lbl: f(lbl, "cnEpsAdj", fin) for lbl in (str(jahr - 2), str(jahr - 1), f"{jahr}e", f"{jahr + 1}e", f"{jahr + 2}e") if lbl in fin}
    out = {"isin": isin, "name": inst.get("name"), "url": url, "sektor_onvista": (br.get("sector") or {}).get("name"),
           "branche": br.get("name"), "land": comp.get("nameCountry"),
           "sektor": sektor_norm(f"{br.get('name')} {(br.get('sector') or {}).get('name')}"),
           "mcap_mrd_eur": round(((s.get("stocksFigure") or {}).get("marketCapCompany") or 0) / 1e9, 1) or None,
           "kurs": zahl(q.get("last")), "kgv": kgv, "eps": eps,
           "peg_naechstes_jahr": f(f"{jahr + 1}e", "cnPeg", fund), "div_rendite_pct": f(f"{jahr}e", "cnDivYield", fund)}
    if len(bil) >= 2:
        a, b = bil[-1], bil[-2]
        def rate(x, y):
            return round((x / y - 1) * 100, 1) if x and y else None
        out["bilanzjahr"] = a.get("label")
        out["umsatz_mrd"] = a.get("turnover") and round(a["turnover"] / 1e9, 2)
        out["waehrung_bilanz"] = a.get("isoCurrency")
        out["umsatzwachstum_pct"] = rate(a.get("turnover"), b.get("turnover"))
        out["nettomarge_pct"] = round(a["earningsAfterTax"] / a["turnover"] * 100, 1) if a.get("earningsAfterTax") and a.get("turnover") else None
        out["ek_quote_pct"] = round(a["shareholdersEquity"] / a["totalAssets"] * 100, 1) if a.get("shareholdersEquity") and a.get("totalAssets") else None
        out["ek_rendite_pct"] = round(a["earningsAfterTax"] / a["shareholdersEquity"] * 100, 1) if a.get("earningsAfterTax") and a.get("shareholdersEquity") else None
    k = out["kurs"]
    ma200 = tech.get("movingAverage200")
    out["ueber_200_tage_linie"] = (k > ma200) if k and ma200 else None
    out["abstand_200_tage_pct"] = round((k / ma200 - 1) * 100, 1) if k and ma200 else None
    out["perf_3m_pct"], out["perf_6m_pct"], out["perf_1j_pct"] = (perf.get("performanceAbsM3"), perf.get("performanceAbsM6"),
                                                              perf.get("performanceAbsW52"))
    out["rel_staerke_1j"] = tech.get("relativeStrengthLevy250") and round(tech["relativeStrengthLevy250"], 2)
    return out


def druck_fundamental(x):
    print(f"\n{x['name']} ({x['isin']}) – {x.get('branche')} / {x.get('sektor_onvista')} → Sektor {x['sektor']}, {x.get('land')}, "
          f"Marktkap. {x.get('mcap_mrd_eur')} Mrd €")
    print(f"  Bewertung: KGV {', '.join(f'{k} {v}' for k, v in x['kgv'].items()) or '–'} | PEG nächstes Jahr {x.get('peg_naechstes_jahr')} | "
          f"Dividendenrendite {x.get('div_rendite_pct')} %")
    print(f"  Gewinn je Aktie: {', '.join(f'{k} {v}' for k, v in x['eps'].items()) or '–'}")
    if x.get("bilanzjahr"):
        print(f"  Bilanz {x['bilanzjahr']}: Umsatz {x.get('umsatz_mrd')} Mrd {x.get('waehrung_bilanz')} ({x.get('umsatzwachstum_pct')} % ggü. Vorjahr), "
              f"Nettomarge {x.get('nettomarge_pct')} %, Eigenkapitalrendite {x.get('ek_rendite_pct')} %, Eigenkapitalquote {x.get('ek_quote_pct')} %")
    print(f"  Trend: Kurs {x.get('kurs')}, {'über' if x.get('ueber_200_tage_linie') else 'unter'} der 200-Tage-Linie "
          f"({x.get('abstand_200_tage_pct')} %), Performance 3M {x.get('perf_3m_pct')} %, 6M {x.get('perf_6m_pct')} %, "
          f"1J {x.get('perf_1j_pct')} %, relative Stärke 1J {x.get('rel_staerke_1j')} (>1 = stärker als der eigene Schnitt)")
    print(f"  Quelle: {x['url']}")


def etf_info(isin):
    out = {"isin": isin}
    try:
        h = hole(f"https://www.justetf.com/at/etf-profile.html?isin={isin}")
        t = html_text(h)
        def such(muster):
            m = re.search(muster, t)
            return m.group(1).strip() if m else None
        out.update({"ter_pct": zahl(such(r"Gesamtkostenquote \(TER\) ([0-9,]+)% p\.a\.")),
                    "fondsgroesse_mio_eur": zahl((such(r"Fondsgröße EUR ([0-9.,]+) Mio") or "").replace(".", "")),
                    "replikation": such(r"Replikationsmethode (\w+(?: \( [^)]+ \))?)"),
                    "ertragsverwendung": such(r"Ertragsverwendung (\w+)"), "domizil": such(r"Fondsdomizil (\w+)"),
                    "steuerstatus_at": such(r"Steuerstatus Österreich (Meldefonds|Kein Meldefonds|Nicht-Meldefonds|[\w-]+)"),
                    "auflage": such(r"Auflagedatum (\d+\. \w+ \d{4})"), "quelle_justetf": f"https://www.justetf.com/at/etf-profile.html?isin={isin}"})
    except Exception as e:
        out["hinweis_justetf"] = str(e)
    try:
        url, s = ov_snapshot(isin)
        det, base = s.get("fundsDetails") or {}, s.get("fundsBaseData") or {}
        out["name"] = (s.get("instrument") or {}).get("name") or det.get("officialName")
        out["schwerpunkt"] = (det.get("fundsInvestmentFocus") or {}).get("name")
        out.setdefault("ter_pct", base.get("ongoingCharges"))
        if not out.get("fondsgroesse_mio_eur") and base.get("volumeFundEuro"):
            out["fondsgroesse_mio_eur"] = round(base["volumeFundEuro"] / 1e6)
        out["performance_pct"] = {p["timeSpan"]: round(p["performanceTimeSpanPct"], 1)
                                  for p in ((s.get("fundsPerformanceList") or {}).get("list") or [])
                                  if p.get("timeSpan") in ("1M", "3M", "1Y", "3Y") and p.get("performanceTimeSpanPct") is not None}
        out["quelle_onvista"] = url
    except Exception as e:
        out["hinweis_onvista"] = str(e)
    return out


def html_text(h):
    import html as _html
    return _html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", h)))


def etf_regelcheck(e, rolle="Satellit"):
    grenze = 0.30 if rolle == "Kern" else 0.75
    checks = [("Meldefonds (AT)", e.get("steuerstatus_at") == "Meldefonds", e.get("steuerstatus_at")),
              (f"TER ≤ {grenze:.2f} %", e.get("ter_pct") is not None and e["ter_pct"] <= grenze, e.get("ter_pct")),
              ("Fondsgröße ≥ 100 Mio. €", (e.get("fondsgroesse_mio_eur") or 0) >= 100, e.get("fondsgroesse_mio_eur")),
              ("thesaurierend (bevorzugt)", (e.get("ertragsverwendung") or "").lower().startswith("thesaur"), e.get("ertragsverwendung")),
              ("physisch (bevorzugt)", (e.get("replikation") or "").lower().startswith("physisch"), e.get("replikation"))]
    return checks


def cmd_etf(isins, rolle):
    for i in isins:
        e = etf_info(i)
        print(f"\n{e.get('name') or i} ({i}) – {e.get('schwerpunkt') or ''}")
        print(f"  TER {e.get('ter_pct')} % | Fondsgröße {e.get('fondsgroesse_mio_eur')} Mio € | {e.get('replikation')} | "
              f"{e.get('ertragsverwendung')} | Domizil {e.get('domizil')} | Steuerstatus AT: {e.get('steuerstatus_at')} | Auflage {e.get('auflage')}")
        if e.get("performance_pct"):
            print("  Performance: " + ", ".join(f"{k} {v:+.1f} %" for k, v in e["performance_pct"].items()))
        print(f"  Regel-Check ({rolle}):")
        for name, ok, wert in etf_regelcheck(e, rolle):
            print(f"    {'OK  ' if ok else 'NEIN'} {name}: {wert}")
        print(f"  Quellen: {e.get('quelle_justetf')} | {e.get('quelle_onvista')} | Gegenprobe OeKB: "
              f"https://my.oekb.at/kapitalmarkt-services/kms-output/fonds-info/sd/af/f?isin={i}")
        for k in ("hinweis_justetf", "hinweis_onvista"):
            if e.get(k):
                print(f"  Hinweis: {e[k]}")
        time.sleep(0.3)


def luecken(drucken=True):
    sys.path.insert(0, str(ROOT / "scripts"))
    import ledger
    st = ledger.load("langfrist")
    _, pos, ov, _, _ = ledger.evaluate("langfrist", st, strict=False)
    erg = {}
    akt = [p for p in pos if p["depot"] == "Aktien"]
    wert = (ov.get("Aktien") or {}).get("depotwert") or 1
    sek, reg = {}, {}
    for p in akt:
        s_, r_ = sektor_norm(p.get("kategorie")), region_norm(p.get("region"))
        sek[s_] = sek.get(s_, 0) + p["marktwert"] / wert
        reg[r_] = reg.get(r_, 0) + p["marktwert"] / wert
    inv = (ov.get("Aktien") or {}).get("invest_quote") or 0
    fehlend_s = [s_ for s_ in SEKTOREN if s_ not in sek]
    fehlend_r = [r_ for r_ in ("Europa", "Nordamerika", "Asien/Schwellenländer") if reg.get(r_, 0) < 0.10]
    investiert = sum(sek.values()) or 1
    ueber_s = [f"{k} {v / investiert * 100:.0f} % des investierten Teils" for k, v in sek.items() if v / investiert > 0.35]
    ueber_r = [f"{k} {v / investiert * 100:.0f} % des investierten Teils" for k, v in reg.items() if v / investiert > 0.65]
    erg["aktien"] = {"positionen": len(akt), "investiert_pct": round(inv * 100, 1),
                     "sektoren_pct": {k: round(v * 100, 1) for k, v in sorted(sek.items(), key=lambda x: -x[1])},
                     "regionen_pct": {k: round(v * 100, 1) for k, v in sorted(reg.items(), key=lambda x: -x[1])},
                     "fehlende_sektoren": fehlend_s, "schwache_regionen": fehlend_r,
                     "ueber_grenze": ueber_s + ueber_r}
    etfs = [p for p in pos if p["depot"] == "ETF"]
    ew = (ov.get("ETF") or {}).get("depotwert") or 1
    kern = sum(p["marktwert"] for p in etfs if "kern" in str(p.get("kategorie", "")).lower()) / ew
    sat = sum(p["marktwert"] for p in etfs if "satell" in str(p.get("kategorie", "")).lower()) / ew
    erg["etf"] = {"anzahl": len(etfs), "kern_pct": round(kern * 100, 1), "satelliten_pct": round(sat * 100, 1),
                  "abweichung_ziel": [f"{p['name']}: Ist {p['gewicht'] * 100:.1f} % / Ziel {float(p['zielgewicht']) * 100:.1f} %"
                                      for p in etfs if p.get("zielgewicht") not in (None, "")]}
    if drucken:
        a, e = erg["aktien"], erg["etf"]
        print("== Lücken-Analyse Langfrist (Regeln: 12–20 Aktien, je Sektor ≤ 35 %, je Region ≤ 65 %; ETF Kern 60–75 %, Satelliten 25–40 %, 4–10 ETFs) ==")
        print(f"Aktien-Depot: {a['positionen']} Positionen, {a['investiert_pct']} % investiert")
        print("  Sektoren: " + (", ".join(f"{k} {v} %" for k, v in a["sektoren_pct"].items()) or "–"))
        print("  Regionen: " + (", ".join(f"{k} {v} %" for k, v in a["regionen_pct"].items()) or "–"))
        print("  Nicht vertreten: " + (", ".join(a["fehlende_sektoren"]) or "–"))
        print("  Regionen unter 10 % des Depots: " + (", ".join(a["schwache_regionen"]) or "–"))
        if a["ueber_grenze"]:
            print("  Über der Grenze (bezogen auf den investierten Teil): " + "; ".join(a["ueber_grenze"]))
        print(f"  → Suche bevorzugt in: {', '.join(a['schwache_regionen'] + a['fehlende_sektoren'][:6]) or 'breit'}")
        print(f"ETF-Depot: {e['anzahl']} ETFs, Kern {e['kern_pct']} %, Satelliten {e['satelliten_pct']} %")
        for z in e["abweichung_ziel"]:
            print("  " + z)
    return erg


def trend_aus_chart_eu(sym):
    try:
        r = yahoo(sym, rng="1y", interval="1d")
    except Exception:
        return None
    c = [x for x in r["indicators"]["quote"][0]["close"] if x is not None]
    if len(c) < 130:
        return None
    p = r["meta"].get("regularMarketPrice") or c[-1]
    s50, s200 = sum(c[-50:]) / 50, sum(c[-200:]) / min(200, len(c))
    return {"trend": trend_label(p, s50, s200), "abstand_52w_hoch_pct": round((p / max(c) - 1) * 100, 1),
            "perf_6m_pct": round((p / c[-127] - 1) * 100, 1), "perf_1j_pct": round((p / c[0] - 1) * 100, 1)}


def cmd_scan_langfrist(top):
    n = jetzt()
    erg = {"zeit": fmt_zeit(n), "profil": "langfrist"}
    erg["luecken"] = luecken(True)
    print(f"\n== Langfrist-Scan {fmt_zeit(n)} (Wien) – Kandidaten zur Prüfung, keine Empfehlung ==")

    # Europa: Indexmitglieder mit Bewertung (onvista) und Jahrestrend (Yahoo)
    werte = []
    for name, isin in [("DAX", "DE0008469008"), ("MDAX", "DE0008467416"), ("ATX", "AT0000999982"), ("Euro Stoxx 50", "EU0009658145")]:
        try:
            for c in index_mitglieder(isin):
                i, q = c.get("instrument") or {}, c.get("quote") or {}
                code = (q.get("market") or {}).get("codeExchange")
                sym = (i.get("homeSymbol") or i.get("symbol") or "") + YAHOO_SUFFIX.get(code, "")
                if not YAHOO_SUFFIX.get(code) or any(w["isin"] == i.get("isin") for w in werte):
                    continue
                werte.append({"index": name, "name": i.get("name"), "isin": i.get("isin"), "symbol": sym,
                              "kgv": c.get("cnPer") and round(c["cnPer"], 1), "div_pct": c.get("cnDivYield") and round(c["cnDivYield"], 2),
                              "mcap_mrd": c.get("marketCapitalization") and round(c["marketCapitalization"] / 1e9, 1)})
        except Exception as e:
            print(f"{name}: nicht verfügbar – {e}")
    with ThreadPoolExecutor(max_workers=6) as ex:
        trends = list(ex.map(lambda w: trend_aus_chart_eu(w["symbol"]), werte))
    for w, t in zip(werte, trends):
        if t:
            w.update(t)
    werte = [w for w in werte if w.get("trend")]
    stark = sorted([w for w in werte if w["trend"] == "Aufwärtstrend" and w.get("kgv") and 0 < w["kgv"] <= 35],
                   key=lambda w: -(w["perf_6m_pct"] or 0))[:top]
    ausverkauf = sorted([w for w in werte if (w.get("abstand_52w_hoch_pct") or 0) <= -25 and w.get("kgv") and 0 < w["kgv"] <= 20
                         and (w.get("mcap_mrd") or 0) >= 3], key=lambda w: w["abstand_52w_hoch_pct"])[:top]
    erg["europa_aufwaertstrend"], erg["europa_ausverkauf"] = stark, ausverkauf

    def druck_eu(w):
        print(f"  {w['isin']} {str(w['name'])[:28]:28} [{w['index']}] KGV {w.get('kgv')}, Div {w.get('div_pct')} %, "
              f"MCap {w.get('mcap_mrd')} Mrd | {w['trend']}, 6M {w['perf_6m_pct']:+.1f} %, 1J {w['perf_1j_pct']:+.1f} %, "
              f"{w['abstand_52w_hoch_pct']:+.1f} % vom 52W-Hoch")
    print(f"\nEuropa – Aufwärtstrend mit vernünftiger Bewertung (KGV ≤ 35), stärkste 6 Monate ({len(werte)} Werte geprüft, Quellen onvista + Yahoo):")
    for w in stark:
        druck_eu(w)
    print("\nEuropa – Qualität im Ausverkauf (≥ 25 % unter dem 52W-Hoch, KGV ≤ 20, ≥ 3 Mrd Marktkap.) – antizyklisch prüfen:")
    for w in ausverkauf:
        druck_eu(w)
    if not ausverkauf:
        print("  (keine)")

    # USA: Bewertungs- und Wachstums-Screener
    erg["usa"] = {}
    for titel, sid in [("Unterbewertetes Wachstum", "undervalued_growth_stocks"), ("Unterbewertete Großwerte", "undervalued_large_caps"),
                       ("Wachstums-Tech", "growth_technology_stocks")]:
        try:
            qs = [q for q in yahoo_screener(sid, 60) if (q.get("marketCap") or 0) >= 10e9]
        except Exception as e:
            print(f"\n{titel}: nicht verfügbar – {e}")
            continue
        zeilen = []
        for q in qs:
            z = us_zeile(q)
            z.update({"kgv_erwartet": q.get("forwardPE") and round(q["forwardPE"], 1), "analysten": q.get("averageAnalystRating"),
                      "div_pct": q.get("dividendYield")})
            zeilen.append(z)
        zeilen.sort(key=lambda z: (z["trend"] != "Aufwärtstrend", -(z.get("perf_52w_pct") or 0)))
        erg["usa"][sid] = zeilen[:top]
        print(f"\nUSA – {titel} (ab 10 Mrd $, Quelle Yahoo Finance; Aufwärtstrends zuerst):")
        for z in zeilen[:top]:
            print(f"  {z['symbol']:6} {str(z['name'])[:28]:28} erw. KGV {z.get('kgv_erwartet')}, Analysten {z.get('analysten') or '–'} | "
                  f"{z['trend']}, 1J {z.get('perf_52w_pct')} %, {z.get('abstand_52w_hoch_pct')} % vom 52W-Hoch, MCap {z['mcap_mrd']} Mrd")
        time.sleep(0.3)

    # ETF-Rotation: Stärke gegenüber dem MSCI World
    def etf_perf(e):
        try:
            _, s = ov_snapshot(e[0])
            return {p["timeSpan"]: p["performanceTimeSpanPct"] for p in ((s.get("fundsPerformanceList") or {}).get("list") or [])
                    if p.get("performanceTimeSpanPct") is not None}
        except Exception as ex:
            return {"fehler": str(ex)}
    with ThreadPoolExecutor(max_workers=4) as ex:
        perfs = list(ex.map(etf_perf, ETF_ROTATION))
    ref = perfs[0]
    rot = []
    for (isin, name), p in zip(ETF_ROTATION, perfs):
        if "fehler" in p or "3M" not in p:
            print(f"  ETF {isin} {name}: keine Daten ({p.get('fehler', 'unvollständig')})")
            continue
        rel3 = p["3M"] - ref.get("3M", 0)
        rel1 = p.get("1Y", 0) - ref.get("1Y", 0)
        rot.append({"isin": isin, "name": name, "perf_1m": round(p.get("1M", 0), 1), "perf_3m": round(p["3M"], 1),
                    "perf_1j": round(p.get("1Y", 0), 1), "rel_3m": round(rel3, 1), "rel_1j": round(rel1, 1),
                    "score": round(0.6 * rel3 + 0.4 * rel1 / 4, 2)})
    rot.sort(key=lambda r: -r["score"])
    erg["etf_rotation"] = rot
    print("\nETF-Rotation – Region/Sektor gegenüber dem MSCI World (Punkte = 0,6 × Vorsprung 3M + 0,1 × Vorsprung 1J; Quelle onvista):")
    for r in rot:
        print(f"  {r['isin']} {r['name'][:30]:30} 1M {r['perf_1m']:+6.1f} %  3M {r['perf_3m']:+6.1f} % ({r['rel_3m']:+5.1f})  "
              f"1J {r['perf_1j']:+6.1f} % ({r['rel_1j']:+6.1f})  Punkte {r['score']:+.2f}")
    print("  → Vor einem Kauf: python3 scripts/marktdaten.py etf ISIN (TER, Fondsgröße, Meldefonds, Replikation)")

    f = ROOT / "state/scan-langfrist.json"
    f.write_text(json.dumps(erg, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print("\nGespeichert: state/scan-langfrist.json – Steckbrief eines Kandidaten: python3 scripts/marktdaten.py fundamental ISIN")


def index_mitglieder(isin):
    q = json.loads(hole("https://api.onvista.de/api/v1/instruments/query?searchValue=" + isin))
    url = next(x["urls"]["WEBSITE"] for x in q["list"] if x.get("entityType") == "INDEX")
    h = hole(url.replace("/index/", "/index/einzelwerte/"))
    d = json.loads(re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', h, re.S).group(1))
    return d["props"]["pageProps"]["data"]["constituents"]["list"]


def cmd_isin(begriff):
    q = json.loads(hole("https://api.onvista.de/api/v1/instruments/query?searchValue=" + urllib.parse.quote(begriff)))
    for x in q.get("list", [])[:10]:
        print(f"  {x.get('isin') or '–':12} {x.get('entityType', ''):10} {x.get('name')}  ({x.get('symbol') or ''})  "
              f"{(x.get('urls') or {}).get('WEBSITE', '')}")


def main():
    a = sys.argv[1:]
    if not a:
        sys.exit(__doc__)
    cmd = a[0]
    if cmd == "depot" and len(a) >= 2 and a[1] in PROFILE:
        cmd_depot(a[1], "--uebernehmen" in a)
    elif cmd == "kurse" and len(a) >= 3 and a[1] in PROFILE:
        cmd_kurse(a[1], a[2:])
    elif cmd == "markt":
        cmd_markt()
    elif cmd == "spanne" and len(a) >= 2:
        seit = a[a.index("--seit") + 1] if "--seit" in a else None
        cmd_spanne(a[1], seit)
    elif cmd == "scan":
        prof = a[1] if len(a) >= 2 and a[1] in PROFILE else "trading"
        top = int(a[a.index("--top") + 1]) if "--top" in a else 10
        mm = float(a[a.index("--min-mcap") + 1]) if "--min-mcap" in a else 1.0
        if prof == "langfrist":
            cmd_scan_langfrist(top)
        else:
            cmd_scan(prof, top, mm)
    elif cmd == "fundamental" and len(a) >= 2:
        for i in a[1:]:
            try:
                druck_fundamental(fundamental(i))
            except Exception as e:
                print(f"\n{i}: kein Steckbrief – {e}")
            time.sleep(0.3)
    elif cmd == "etf" and len(a) >= 2:
        rolle = "Kern" if "--kern" in a else "Satellit"
        cmd_etf([x for x in a[1:] if not x.startswith("--")], rolle)
    elif cmd == "luecken":
        luecken(True)
    elif cmd == "isin" and len(a) >= 2:
        cmd_isin(" ".join(a[1:]))
    elif cmd == "sec" and len(a) >= 2:
        n = int(a[a.index("--anzahl") + 1]) if "--anzahl" in a else 8
        cmd_sec(a[1], n)
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
