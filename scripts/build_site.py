#!/usr/bin/env python3
"""Erzeugt index.html aus data/depot.json (ohne externe Abhängigkeiten).

Aufruf (im Repo-Root):  python3 scripts/build_site.py

Das Datenformat von data/depot.json ist in README.md beschrieben.
"""
import html
import json
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
DATA = ROOT / "data" / "depot.json"
OUT = ROOT / "index.html"


def esc(v):
    return html.escape("" if v is None else str(v))


def num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def eur(v, dec=2):
    v = num(v)
    if v is None:
        return "–"
    s = f"{v:,.{dec}f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"{s} €"


def pct(v, sign=False):
    v = num(v)
    if v is None:
        return "–"
    s = f"{v * 100:+.2f}" if sign else f"{v * 100:.2f}"
    return s.replace(".", ",") + " %"


def qty(v):
    v = num(v)
    if v is None:
        return "–"
    return f"{v:,.0f}".replace(",", ".")


def cls(v):
    v = num(v)
    if v is None or abs(v) < 1e-12:
        return ""
    return "pos" if v > 0 else "neg"


def kpis(title, k):
    k = k or {}
    tiles = [
        ("Depotwert", eur(k.get("depotwert")), ""),
        ("Performance", f'{eur(k.get("perf_eur"))} · {pct(k.get("perf_pct"), True)}', cls(k.get("perf_eur"))),
        ("Cash", eur(k.get("cash")), ""),
        ("Investiert", pct(k.get("invest_quote")), ""),
        ("Gebühren", eur(k.get("gebuehren")), ""),
        ("KESt", eur(k.get("kest")), ""),
        ("Realisiert", eur(k.get("realisiert")), cls(k.get("realisiert"))),
        ("Orders / Positionen", f'{qty(k.get("orders"))} / {qty(k.get("positionen"))}', ""),
    ]
    cells = "".join(
        f'<div class="tile"><div class="lbl">{esc(l)}</div><div class="val {c}">{esc(v)}</div></div>'
        for l, v, c in tiles
    )
    return f'<section class="card"><h2>{esc(title)}</h2><div class="tiles">{cells}</div></section>'


def cell(label, content, klass=""):
    """Eine Tabellenzelle; data-label wird auf dem Handy als Beschriftung gezeigt."""
    return f"<td class='{klass}' data-label='{esc(label)}'><div class='cv'>{content}</div></td>"


def table(cols, rows):
    """cols: Liste (Label, CSS-Klasse); rows: Liste von Listen bereits erzeugter <td>."""
    head = "".join(f"<th class='{c}'>{esc(l)}</th>" for l, c in cols)
    body = "".join(f"<tr>{''.join(r)}</tr>" for r in rows)
    return f"<div class='tw'><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>"


def positions_table(rows, extra_label):
    if not rows:
        return '<p class="muted">Noch keine Positionen – Kapital liegt als Cash bereit.</p>'
    cols = [("Name", ""), ("Stück", "r"), ("Ø Kaufkurs", "r"), ("Kurs", "r"), ("Marktwert", "r"),
            ("G/V €", "r"), ("G/V %", "r"), ("Gewicht", "r"), (extra_label, ""), ("These", "")]
    out = []
    for p in sorted(rows, key=lambda r: -(num(r.get("marktwert")) or 0)):
        out.append([
            cell("Name", f"<strong>{esc(p.get('name'))}</strong><div class='muted small'>{esc(p.get('isin'))} · {esc(p.get('handelsplatz'))}</div>", "title"),
            cell("Stück", qty(p.get("stueck")), "r"),
            cell("Ø Kaufkurs", eur(p.get("kaufkurs")), "r"),
            cell("Kurs", f"{eur(p.get('kurs'))}<div class='muted small'>{esc(p.get('kursdatum'))}</div>", "r"),
            cell("Marktwert", f"<strong>{eur(p.get('marktwert'))}</strong>", "r"),
            cell("G/V €", eur(p.get("gv_eur")), f"r {cls(p.get('gv_eur'))}"),
            cell("G/V %", pct(p.get("gv_pct"), True), f"r {cls(p.get('gv_pct'))}"),
            cell("Gewicht", pct(p.get("gewicht")), "r"),
            cell(extra_label, esc(p.get("kategorie"))),
            cell("These", esc(p.get("these")), "these"),
        ])
    return table(cols, out)


def depot_section(key, title, positions, extra_label, cash):
    labels = [p.get("name", "") for p in positions] + ["Cash"]
    values = [round(num(p.get("marktwert")) or 0, 2) for p in positions] + [round(num(cash) or 0, 2)]
    chart = json.dumps({"labels": labels, "values": values}, ensure_ascii=False)
    return (
        f'<section class="card"><h2>{esc(title)}</h2>'
        f'<div class="split"><div class="donut"><canvas id="donut-{key}"></canvas></div>'
        f'<div class="grow">{positions_table(positions, extra_label)}</div></div>'
        f'<script type="application/json" id="data-{key}">{chart}</script></section>'
    )


def transactions(rows):
    if not rows:
        return '<p class="muted">Keine Transaktionen.</p>'
    cols = [("Datum", ""), ("Depot", ""), ("Typ", ""), ("Name", ""), ("Stück", "r"), ("Kurs", "r"),
            ("Kurswert", "r"), ("Gebühren", "r"), ("KESt", "r"), ("Cash-Wirkung", "r"), ("Begründung", "")]
    out = []
    for t in sorted(rows, key=lambda r: str(r.get("datum", "")), reverse=True):
        fees = (num(t.get("ordergebuehr")) or 0) + (num(t.get("fremdspesen")) or 0)
        typ = str(t.get("typ", ""))
        out.append([
            cell("Datum", esc(t.get("datum")), "nw"),
            cell("Depot", esc(t.get("depot"))),
            cell("Typ", f"<span class='tag t-{esc(typ.lower())}'>{esc(typ)}</span>"),
            cell("Name", f"{esc(t.get('name'))}<div class='muted small'>{esc(t.get('isin'))} {esc(t.get('handelsplatz'))}</div>", "title"),
            cell("Stück", qty(t.get("stueck")), "r"),
            cell("Kurs", eur(t.get("kurs")), "r"),
            cell("Kurswert", eur(t.get("kurswert")), "r"),
            cell("Gebühren", eur(fees), "r"),
            cell("KESt", eur(t.get("kest")), "r"),
            cell("Cash-Wirkung", eur(t.get("cash")), f"r {cls(t.get('cash'))}"),
            cell("Begründung", esc(t.get("begruendung")), "these"),
        ])
    return table(cols, out)


def journal(rows):
    if not rows:
        return '<p class="muted">Noch keine Einträge.</p>'
    items = ""
    for j in sorted(rows, key=lambda r: str(r.get("datum", "")), reverse=True)[:30]:
        items += (
            f"<li><div class='jh'><span class='nw'>{esc(j.get('datum'))}</span> · {esc(j.get('depot'))} · "
            f"<strong>{esc(j.get('entscheidung'))}</strong></div><div>{esc(j.get('text'))}</div></li>"
        )
    return f"<ul class='journal'>{items}</ul>"


def watchlist(rows):
    if not rows:
        return '<p class="muted">Watchlist ist leer.</p>'
    cols = [("Name", ""), ("Datum", ""), ("Depot", ""), ("These / Katalysator", ""), ("Einstieg", ""), ("Status", "")]
    out = [[
        cell("Name", f"<strong>{esc(w.get('name'))}</strong><div class='muted small'>{esc(w.get('isin'))}</div>", "title"),
        cell("Datum", esc(w.get("datum")), "nw"),
        cell("Depot", esc(w.get("depot"))),
        cell("These", esc(w.get("these")), "these"),
        cell("Einstieg", esc(w.get("einstieg")), "these"),
        cell("Status", esc(w.get("status"))),
    ] for w in rows]
    return table(cols, out)


CSS = """
:root{--bg:#f6f7f9;--card:#fff;--fg:#1b1f24;--mut:#6b7280;--line:#e5e7eb;--pos:#0f7b3f;--neg:#b42318;--acc:#2563eb;--acc2:#d97706}
@media (prefers-color-scheme:dark){:root{--bg:#0f1115;--card:#171a21;--fg:#e6e8eb;--mut:#9aa3af;--line:#2a2f3a;--pos:#4ade80;--neg:#f87171;--acc:#60a5fa;--acc2:#fbbf24}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--fg);font:15px/1.5 system-ui,-apple-system,Segoe UI,Roboto,sans-serif}
header{padding:28px 20px 8px;max-width:1280px;margin:auto}h1{margin:0;font-size:26px}
.sub{color:var(--mut);margin-top:4px}.warn{display:inline-block;margin-top:10px;padding:4px 10px;border-radius:999px;background:rgba(217,119,6,.12);color:var(--acc2);font-size:13px}
main{max-width:1280px;margin:auto;padding:8px 20px 40px;display:grid;grid-template-columns:minmax(0,1fr);gap:18px}
.card{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:18px 20px}
h2{margin:0 0 14px;font-size:18px}.grid3{display:grid;gap:18px;grid-template-columns:repeat(auto-fit,minmax(min(360px,100%),1fr))}.grid3>*{min-width:0}
.tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px}
.tile{border:1px solid var(--line);border-radius:10px;padding:10px 12px}.lbl{color:var(--mut);font-size:12px;text-transform:uppercase;letter-spacing:.04em}
.val{font-size:17px;font-weight:600;font-variant-numeric:tabular-nums}
.pos{color:var(--pos)}.neg{color:var(--neg)}.muted{color:var(--mut)}.small{font-size:12px}.nw{white-space:nowrap}
.tw{overflow-x:auto}table{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums}
th,td{padding:8px 10px;border-bottom:1px solid var(--line);text-align:left;vertical-align:top}th{font-size:12px;color:var(--mut);text-transform:uppercase;letter-spacing:.04em;white-space:nowrap}
.r{text-align:right;white-space:nowrap}.these{min-width:170px;max-width:420px}
.split{display:flex;gap:20px;flex-wrap:wrap}.donut{width:200px;max-width:100%}.grow{flex:1 1 300px;min-width:0}
.chartbox{position:relative;height:320px}canvas{max-width:100%}
.tag{font-size:12px;padding:2px 8px;border-radius:999px;background:var(--line)}.t-kauf{background:rgba(37,99,235,.15);color:var(--acc)}.t-verkauf{background:rgba(217,119,6,.15);color:var(--acc2)}
.journal{list-style:none;margin:0;padding:0}.journal li{padding:10px 0;border-bottom:1px solid var(--line)}.jh{color:var(--mut);font-size:13px}
footer{color:var(--mut);font-size:12px;text-align:center;padding:0 20px 30px}
@media (max-width:860px){
 body{font-size:14px}header{padding:18px 14px 4px}h1{font-size:21px}main{padding:6px 10px 28px;gap:12px}
 .card{padding:14px 12px;border-radius:12px}h2{font-size:16px;margin-bottom:10px}
 .tiles{grid-template-columns:1fr 1fr;gap:8px}.tile{padding:8px 10px}.val{font-size:15px}
 .split{flex-direction:column;gap:12px}.donut{width:190px;margin:0 auto}
 .chartbox{height:240px}
 .tw{overflow:visible}.tw table,.tw tbody,.tw tr,.tw td{display:block;width:100%}.tw thead{display:none}
 .tw tr{display:flex;flex-direction:column;border:1px solid var(--line);border-radius:10px;padding:6px 12px;margin-bottom:10px}
 .tw td{display:flex;justify-content:space-between;align-items:baseline;gap:14px;padding:5px 0;border:0;text-align:right;white-space:normal}
 .tw td::before{content:attr(data-label);color:var(--mut);font-size:11px;text-transform:uppercase;letter-spacing:.04em;text-align:left;flex-shrink:0}
 .tw td.title{display:block;text-align:left;font-size:15px;padding:6px 0 8px;margin-bottom:2px;border-bottom:1px solid var(--line)}
 .tw td.title{order:-1}.tw td.title::before{content:none}
 .tw td.these{display:block;text-align:left;min-width:0;max-width:none}.tw td.these::before{display:block;margin-bottom:2px}
 .tw td:has(> .cv:empty){display:none}
}
"""

JS = """
const css=n=>getComputedStyle(document.documentElement).getPropertyValue(n).trim();
const fmt=v=>v.toLocaleString('de-AT',{style:'currency',currency:'EUR'});
const pal=['#2563eb','#d97706','#0f766e','#9333ea','#dc2626','#0891b2','#65a30d','#db2777','#4f46e5','#ca8a04','#059669','#7c3aed','#ea580c','#0284c7','#16a34a','#be123c','#6d28d9','#b45309','#0e7490','#4d7c0f'];
Chart.defaults.color=css('--mut');Chart.defaults.borderColor=css('--line');
const v=JSON.parse(document.getElementById('data-verlauf').textContent);
new Chart(document.getElementById('verlauf'),{type:'line',data:{labels:v.labels,datasets:[
 {label:'Aktien-Depot',data:v.aktien,borderColor:css('--acc'),backgroundColor:css('--acc'),tension:.2,pointRadius:v.labels.length>40?0:3},
 {label:'ETF-Depot',data:v.etf,borderColor:css('--acc2'),backgroundColor:css('--acc2'),tension:.2,pointRadius:v.labels.length>40?0:3}]},
 options:{maintainAspectRatio:false,interaction:{mode:'index',intersect:false},plugins:{tooltip:{callbacks:{label:c=>c.dataset.label+': '+fmt(c.parsed.y)}}},scales:{y:{ticks:{callback:x=>fmt(x)}}}}});
for(const k of ['aktien','etf']){const d=JSON.parse(document.getElementById('data-'+k).textContent);
 const colors=d.labels.map((l,i)=>l==='Cash'?css('--line'):pal[i%pal.length]);
 new Chart(document.getElementById('donut-'+k),{type:'doughnut',data:{labels:d.labels,datasets:[{data:d.values,backgroundColor:colors,borderWidth:0}]},
 options:{cutout:'62%',plugins:{legend:{display:false},tooltip:{callbacks:{label:c=>c.label+': '+fmt(c.parsed)}}}}});}
"""


def main():
    d = json.loads(DATA.read_text(encoding="utf-8"))
    u = d.get("uebersicht", {})
    pos = d.get("positionen", {})
    verlauf = sorted(d.get("verlauf", []), key=lambda r: str(r.get("datum", "")))
    vdata = json.dumps(
        {
            "labels": [r.get("datum") for r in verlauf],
            "aktien": [num(r.get("aktien")) for r in verlauf],
            "etf": [num(r.get("etf")) for r in verlauf],
        }
    )
    page = f"""<!DOCTYPE html>
<html lang="de"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Börsen-Depot Simulation – Stand {esc(d.get('stand'))}</title>
<style>{CSS}</style></head><body>
<header><h1>Börsen-Depot Simulation</h1>
<div class="sub">2 Depots à 100.000 € Startkapital · Gebühren und KESt nach flatex Österreich · Stand: <strong>{esc(d.get('stand'))}</strong></div>
<div class="warn">Simulation – keine echten Orders, keine Anlageberatung</div></header>
<main>
{kpis('Gesamt (beide Depots)', u.get('gesamt'))}
<div class="grid3">{kpis('Aktien-Depot', u.get('aktien'))}{kpis('ETF-Depot', u.get('etf'))}</div>
<section class="card"><h2>Wertverlauf</h2><div class="chartbox"><canvas id="verlauf"></canvas></div>
<script type="application/json" id="data-verlauf">{vdata}</script></section>
{depot_section('aktien', 'Aktien-Depot: Positionen', pos.get('aktien', []), 'Sektor', (u.get('aktien') or {}).get('cash'))}
{depot_section('etf', 'ETF-Depot: Positionen', pos.get('etf', []), 'Rolle', (u.get('etf') or {}).get('cash'))}
<section class="card"><h2>Transaktionen</h2>{transactions(d.get('transaktionen', []))}</section>
<div class="grid3"><section class="card"><h2>Journal</h2>{journal(d.get('journal', []))}</section>
<section class="card"><h2>Watchlist</h2>{watchlist(d.get('watchlist', []))}</section></div>
</main>
<footer>Automatisch erzeugt vom Börsen-Depot-Agent · Kurse aus öffentlichen Quellen zum Zeitpunkt des Laufs</footer>
<script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.1/dist/chart.umd.min.js"></script>
<script>{JS}</script>
</body></html>
"""
    OUT.write_text(page, encoding="utf-8")
    print(f"index.html geschrieben ({len(page):,} Bytes)")


if __name__ == "__main__":
    main()
