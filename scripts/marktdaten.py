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
            if k["rolle"] != "Position" or k.get("fehler"):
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
        cmd_scan(prof, top, mm)
    elif cmd == "isin" and len(a) >= 2:
        cmd_isin(" ".join(a[1:]))
    elif cmd == "sec" and len(a) >= 2:
        n = int(a[a.index("--anzahl") + 1]) if "--anzahl" in a else 8
        cmd_sec(a[1], n)
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
