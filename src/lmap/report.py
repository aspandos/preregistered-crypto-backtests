"""Write report/index.html: one self-contained page (inline SVG, inline CSS/JS, no network).

Until `lmap all` has scored the test period (out/eval_test.json), the page shows the train-period
numbers under a PREVIEW banner, so the layout can be checked without looking at the test period.
"""
from __future__ import annotations

import html
import json
import math
import subprocess
import tomllib

from .config import CACHE, OUT, REPORT, ROOT, assumption_sets, load_config, load_prereg

E = html.escape


def esc(x) -> str:
    return E(str(x))


def pp(x: float, d: int = 1) -> str:
    """Probability difference as signed percentage points (U+2212 minus); n/a when there is no estimate."""
    if x is None or not math.isfinite(x):
        return "n/a"
    return f"{x * 100:+.{d}f}".replace("-", "−") + " pp"


def pc(x: float, d: int = 1) -> str:
    if x is None or not math.isfinite(x):
        return "n/a"
    return f"{x * 100:+.{d}f}".replace("-", "−") + "%"


def pct(x: float, d: int = 1) -> str:
    return "n/a" if x is None or not math.isfinite(x) else f"{x * 100:.{d}f}%"


def num(x: float, d: int = 0) -> str:
    return f"{x:,.{d}f}".replace("-", "−")


def nice_ticks(lo: float, hi: float, n: int = 5) -> list[float]:
    span = hi - lo
    raw = span / max(n, 1)
    mag = 10 ** math.floor(math.log10(raw))
    step = min((s * mag for s in (1, 2, 2.5, 5, 10) if s * mag >= raw), default=10 * mag)
    first = math.ceil(lo / step) * step
    out, v = [], first
    while v <= hi + 1e-12:
        out.append(round(v, 12))
        v += step
    return out


# ------------------------------------------------------------------ charts (inline SVG)

def forest(rows: list[tuple[str, dict, dict | None]], fmt, axis: str, aria: str) -> str:
    """rows: (label, test-or-main {point,lo,hi}, train {point,lo,hi} or None). Dot + 95% interval."""
    W, left, right, top, rh = 680, 150, 24, 34, 34
    H = top + rh * len(rows) + 50
    fin = lambda r: r and all(math.isfinite(r[k]) for k in ("point", "lo", "hi"))
    vals = [v for _, a, b in rows for r in (a, b) if fin(r) for v in (r["lo"], r["hi"])] + [0.0]
    lo, hi = min(vals), max(vals)
    pad = (hi - lo) * 0.08 or 0.01
    lo, hi = lo - pad, hi + pad
    x = lambda v: left + (v - lo) / (hi - lo) * (W - left - right)
    s = [f'<svg viewBox="0 0 {W} {H}" role="img" aria-label="{esc(aria)}" class="chart">']
    for t in nice_ticks(lo, hi):
        s.append(f'<line x1="{x(t):.1f}" x2="{x(t):.1f}" y1="{top - 6}" y2="{H - 46}" class="grid"/>')
        s.append(f'<text x="{x(t):.1f}" y="{H - 28}" class="tick" text-anchor="middle">'
                 f'{"0" if abs(t) < 1e-12 else esc(fmt(t))}</text>')
    s.append(f'<line x1="{x(0):.1f}" x2="{x(0):.1f}" y1="{top - 10}" y2="{H - 46}" class="zero"/>')
    s.append(f'<text x="{(left + W - right) / 2:.0f}" y="{H - 8}" class="tick" text-anchor="middle">{esc(axis)}</text>')
    has_train = any(b for _, _, b in rows)
    # legend
    s.append(f'<circle cx="{left + 6}" cy="12" r="5" class="s1"/><text x="{left + 16}" y="16" class="lab">'
             f'{"Test period (held out)" if has_train else "Estimate"}</text>')
    if has_train:
        s.append(f'<circle cx="{left + 196}" cy="12" r="5" class="s0"/><text x="{left + 206}" y="16" class="lab">'
                 'Train period (development)</text>')
    for i, (label, a, b) in enumerate(rows):
        yc = top + rh * i + rh / 2
        s.append(f'<text x="{left - 12}" y="{yc + 4:.1f}" class="lab" text-anchor="end">{esc(label)}</text>')
        for r, cls, dy, name in ((a, "s1", -5 if b else 0, "test"), (b, "s0", 7, "train")):
            if not r:
                continue
            if not fin(r):
                s.append(f'<text x="{x(0) + 8:.1f}" y="{yc + dy + 4:.1f}" class="tick">{name}: no samples</text>')
                continue
            tip = f"{label} · {name}: {fmt(r['point'])} (95% CI {fmt(r['lo'])} to {fmt(r['hi'])})"
            s.append(f'<g class="mk" tabindex="0" data-tip="{esc(tip)}">'
                     f'<rect x="{x(r["lo"]) - 4:.1f}" y="{yc + dy - 9:.1f}" width="{x(r["hi"]) - x(r["lo"]) + 8:.1f}" '
                     f'height="18" class="hit"/>'
                     f'<line x1="{x(r["lo"]):.1f}" x2="{x(r["hi"]):.1f}" y1="{yc + dy:.1f}" y2="{yc + dy:.1f}" '
                     f'class="wh {cls}"/>'
                     f'<circle cx="{x(r["point"]):.1f}" cy="{yc + dy:.1f}" r="5" class="{cls} ring"/></g>')
    s.append("</svg>")
    return "".join(s)


def calib_chart(bins: list[dict], aria: str, xlab: str, ylab: str) -> str:
    if not bins:
        return '<p class="muted">Too few samples for a calibration curve.</p>'
    W, H, l, r, t, b = 440, 360, 56, 16, 16, 46
    vals = [v for d in bins for v in (d["pred"], d["obs"] - 1.96 * d["se"], d["obs"] + 1.96 * d["se"])]
    lo, hi = max(0.0, min(vals) - 0.03), min(1.0, max(vals) + 0.03)
    x = lambda v: l + (v - lo) / (hi - lo) * (W - l - r)
    y = lambda v: H - b - (v - lo) / (hi - lo) * (H - t - b)
    s = [f'<svg viewBox="0 0 {W} {H}" role="img" aria-label="{esc(aria)}" class="chart narrow">']
    for tk in nice_ticks(lo, hi, 5):
        s.append(f'<line x1="{l}" x2="{W - r}" y1="{y(tk):.1f}" y2="{y(tk):.1f}" class="grid"/>')
        s.append(f'<text x="{l - 8}" y="{y(tk) + 4:.1f}" class="tick" text-anchor="end">{tk * 100:.0f}%</text>')
        s.append(f'<text x="{x(tk):.1f}" y="{H - b + 18}" class="tick" text-anchor="middle">{tk * 100:.0f}%</text>')
    s.append(f'<line x1="{x(lo):.1f}" y1="{y(lo):.1f}" x2="{x(hi):.1f}" y2="{y(hi):.1f}" class="diag"/>')
    s.append(f'<text x="{(l + W - r) / 2:.0f}" y="{H - 6}" class="lab" text-anchor="middle">{esc(xlab)}</text>')
    s.append(f'<text x="14" y="{(t + H - b) / 2:.0f}" class="lab" text-anchor="middle" '
             f'transform="rotate(-90 14 {(t + H - b) / 2:.0f})">{esc(ylab)}</text>')
    for d in bins:
        tip = f"predicted {d['pred'] * 100:.1f}% · observed {d['obs'] * 100:.1f}% · n={d['n']}"
        y0, y1 = y(max(lo, d["obs"] - 1.96 * d["se"])), y(min(hi, d["obs"] + 1.96 * d["se"]))
        s.append(f'<g class="mk" tabindex="0" data-tip="{esc(tip)}"><rect x="{x(d["pred"]) - 12:.1f}" y="{y1 - 4:.1f}" '
                 f'width="24" height="{y0 - y1 + 8:.1f}" class="hit"/>'
                 f'<line x1="{x(d["pred"]):.1f}" x2="{x(d["pred"]):.1f}" y1="{y0:.1f}" y2="{y1:.1f}" class="wh s1"/>'
                 f'<circle cx="{x(d["pred"]):.1f}" cy="{y(d["obs"]):.1f}" r="5" class="s1 ring"/></g>')
    s.append("</svg>")
    return "".join(s)


def table(headers: list[str], rows: list[list], num_cols: set[int] | None = None, cls: str = "") -> str:
    num_cols = num_cols if num_cols is not None else set(range(1, len(headers)))
    h = "".join(f'<th{" class=n" if i in num_cols else ""}>{esc(c)}</th>' for i, c in enumerate(headers))
    body = "".join("<tr>" + "".join(f'<td{" class=n" if i in num_cols else ""}>{esc(c)}</td>'
                                    for i, c in enumerate(r)) + "</tr>" for r in rows)
    return f'<div class="tw"><table class="{cls}"><thead><tr>{h}</tr></thead><tbody>{body}</tbody></table></div>'


def ci(r: dict, f=pp) -> str:
    return f"{f(r['point'])} [{f(r['lo'])}, {f(r['hi'])}]"


# ------------------------------------------------------------------ page

CSS = """
:root{color-scheme:light;--page:#f9f9f7;--surface:#fcfcfb;--ink:#0b0b0b;--ink2:#52514e;--muted:#898781;
--grid:#e1e0d9;--axis:#c3c2b7;--border:rgba(11,11,11,.10);--s1:#2a78d6;--s2:#eb6834;--s0:#898781;
--zone:rgba(137,135,129,.16);--good:#006300;--warn-bg:#fff4d6;--warn-ink:#5a4100}
@media (prefers-color-scheme:dark){:root:where(:not([data-theme="light"])){color-scheme:dark;--page:#0d0d0d;
--surface:#1a1a19;--ink:#f0efec;--ink2:#c3c2b7;--muted:#898781;--grid:#2c2c2a;--axis:#383835;
--border:rgba(255,255,255,.10);--s1:#3987e5;--s2:#d95926;--s0:#898781;--zone:rgba(195,194,183,.14);
--good:#0ca30c;--warn-bg:#3a2f12;--warn-ink:#f3d58a}}
:root[data-theme="dark"]{color-scheme:dark;--page:#0d0d0d;--surface:#1a1a19;--ink:#f0efec;--ink2:#c3c2b7;
--muted:#898781;--grid:#2c2c2a;--axis:#383835;--border:rgba(255,255,255,.10);--s1:#3987e5;--s2:#d95926;
--s0:#898781;--zone:rgba(195,194,183,.14);--good:#0ca30c;--warn-bg:#3a2f12;--warn-ink:#f3d58a}
*{box-sizing:border-box}
body{margin:0;background:var(--page);color:var(--ink);font:15px/1.55 system-ui,-apple-system,"Segoe UI",sans-serif}
main{max-width:980px;margin:0 auto;padding:28px 16px 64px}
h1{font-size:26px;line-height:1.25;margin:0 0 6px;font-weight:650}
h2{font-size:19px;margin:40px 0 10px;font-weight:650}
h3{font-size:15px;margin:22px 0 6px;font-weight:650}
p{margin:6px 0 10px;max-width:72ch}
.lede{color:var(--ink2);margin-bottom:18px}
.muted{color:var(--muted)} .small{font-size:13px}
.banner{background:var(--warn-bg);color:var(--warn-ink);border-radius:8px;padding:10px 14px;margin:12px 0 18px;font-weight:600}
.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:14px}
.card{background:var(--surface);border:1px solid var(--border);border-radius:12px;padding:16px 18px}
.card .q{color:var(--ink2);font-size:14px;margin:0 0 8px}
.chip{display:inline-block;font-size:13px;font-weight:650;border-radius:999px;padding:2px 10px;border:1px solid var(--border);margin-bottom:6px}
.chip::before{content:"";display:inline-block;width:8px;height:8px;border-radius:50%;margin-right:6px;background:var(--muted);vertical-align:1px}
.chip.yes::before{background:var(--good)}
.big{font-size:34px;font-weight:650;line-height:1.1;margin:6px 0 2px}
.card ul{margin:8px 0 0;padding-left:18px} .card li{margin:3px 0}
.verdict{font-size:17px;font-weight:600;margin:4px 0 16px;max-width:80ch}
.chart{width:100%;height:auto;display:block;background:var(--surface);border:1px solid var(--border);border-radius:10px;margin:8px 0}
.chart.narrow{max-width:440px}
.chart text{font:12px system-ui,-apple-system,"Segoe UI",sans-serif;fill:var(--ink2)}
.chart .tick{fill:var(--muted);font-variant-numeric:tabular-nums} .chart .lab{fill:var(--ink2)} .chart .strong{font-weight:650;fill:var(--ink)}
.chart .grid{stroke:var(--grid);stroke-width:1} .chart .zero{stroke:var(--axis);stroke-width:1}
.chart .diag{stroke:var(--axis);stroke-width:1.5} .chart .price{stroke:var(--ink2);stroke-width:1}
.chart .s1{fill:var(--s1);stroke:var(--s1)} .chart .s2{fill:var(--s2)} .chart .s0{fill:var(--s0);stroke:var(--s0)}
.chart path.s1{stroke:none}
.chart .wh{stroke-width:2;stroke-linecap:round;fill:none}
.chart .ring{stroke:var(--surface);stroke-width:2}
.chart .hit{fill:transparent;stroke:none}
.chart .mk:hover circle,.chart .mk:focus circle{r:6.5}
.chart .mk:hover path,.chart .mk:focus path{opacity:.75}
.chart .mk:focus{outline:none}
.legend{display:flex;flex-wrap:wrap;gap:6px 18px;font-size:13px;color:var(--ink2);margin:4px 0}
.legend .sw{display:inline-block;width:12px;height:12px;border-radius:3px;margin-right:6px;vertical-align:-1px}
.legend .sw.s1{background:var(--s1)} .legend .sw.s2{background:var(--s2)}
.tw{overflow-x:auto;margin:8px 0 14px}
table{border-collapse:collapse;font-size:13px;min-width:100%}
th,td{padding:6px 10px;border-bottom:1px solid var(--grid);text-align:left;white-space:nowrap}
th{color:var(--ink2);font-weight:600} td.n,th.n{text-align:right;font-variant-numeric:tabular-nums}
details{background:var(--surface);border:1px solid var(--border);border-radius:10px;padding:8px 14px;margin:10px 0}
summary{cursor:pointer;font-weight:600}
pre{white-space:pre-wrap;font-size:12px;background:var(--page);padding:10px;border-radius:8px;overflow-x:auto}
code{font-size:13px}
#tip{position:fixed;pointer-events:none;background:var(--surface);color:var(--ink);border:1px solid var(--border);
border-radius:8px;padding:6px 10px;font-size:13px;box-shadow:0 4px 14px rgba(0,0,0,.12);display:none;max-width:320px;z-index:9}
footer{margin-top:48px;font-size:13px;color:var(--ink2);border-top:1px solid var(--grid);padding-top:14px}
"""

JS = """
(function(){var tip=document.getElementById('tip');
function show(e,el){tip.textContent=el.getAttribute('data-tip');tip.style.display='block';
var r=el.getBoundingClientRect(),x=(e&&e.clientX)||r.left+r.width/2,y=(e&&e.clientY)||r.top;
var w=tip.offsetWidth;tip.style.left=Math.max(8,Math.min(window.innerWidth-w-8,x-w/2))+'px';
tip.style.top=Math.max(8,y-tip.offsetHeight-12)+'px';}
function hide(){tip.style.display='none';}
document.querySelectorAll('[data-tip]').forEach(function(el){
el.addEventListener('pointermove',function(e){show(e,el)});el.addEventListener('pointerleave',hide);
el.addEventListener('focus',function(){show(null,el)});el.addEventListener('blur',hide);});})();
"""


def git(*a) -> str:
    try:
        return subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True, timeout=20).stdout.strip()
    except Exception:
        return ""


def load_json(p):
    return json.loads(p.read_text()) if p.exists() else None


def h1_card(ev: dict, syn: dict | None, default: str, train: dict | None = None) -> tuple[str, str]:
    s = ev["summary"]["h1"]
    d = ev["sets"][default]["h1"]
    e = d["excess_hit_rate"]
    supported = s["supported"]
    agree = s["n_beats"] if supported else s["n_sets"] - s["n_beats"]
    det = syn and sum(v["h1"]["excess_hit_rate"]["lo"] > 0 for v in syn["planted"].values())
    det3 = syn and sum(v["h1"]["excess_hit_rate"]["lo"] > 0 for v in syn["power"]["x3"].values())
    n_inc = s.get("n_inconclusive", 0)
    label = ("Supported" if supported else "Not supported") + (" · too few samples" if n_inc else "")
    ns = ", ".join(f"{k} {v['h1']['n_resolved']}" for k, v in ev["sets"].items())
    other = train if train and ev is not train else None
    fmt = lambda h: (f"{pp(h['excess_hit_rate']['point'])} [{pp(h['excess_hit_rate']['lo'])}, "
                     f"{pp(h['excess_hit_rate']['hi'])}], n = {num(h['n_resolved'])}")
    conc = [k for k, v in ev["sets"].items() if not v["h1"].get("power", {}).get("inconclusive", True)]
    sentence = (f"{'Supported' if supported else 'Not supported'}: {s['n_beats']} of {s['n_sets']} assumption sets "
                f"beat the distance baseline, and the pre-registered rule needs all {s['n_sets']}.")
    conc_li = ""
    if conc:
        here = "; ".join(f"{k} {fmt(ev['sets'][k]['h1'])}" for k in conc)
        sentence += (f" Only {' and '.join(conc)} {'has' if len(conc) == 1 else 'have'} enough samples to count: "
                     f"{here}")
        if other:
            there = "; ".join(f"{fmt(other['sets'][k]['h1'])}" for k in conc)
            vt = [ev["summary"]["h1"]["verdicts"][k] for k in conc]
            vo = [other["summary"]["h1"]["verdicts"][k] for k in conc]
            sentence += f". In the train period the same {'set' if len(conc) == 1 else 'sets'} gave {there}"
            if vt != vo:
                sentence += ", so the two periods disagree"
        sentence += "."
        conc_li = f"<li>Sets with enough samples: {esc(here)}.</li>"
    # Sets that only the 30-sample floor labels inconclusive (Claude's floor, written after the crashed first scoring).
    floor_only = {k: v["h1"]["power"]["needed_for_observed_effect"] for k, v in ev["sets"].items()
                  if v["h1"].get("power", {}).get("inconclusive") and v["h1"]["n_resolved"]
                  and v["h1"]["power"].get("needed_for_observed_effect") is not None
                  and v["h1"]["n_resolved"] >= v["h1"]["power"]["needed_for_observed_effect"]}
    floor_txt = ("; the floor alone makes " + ", ".join(
        f"{k} ({ev['sets'][k]['h1']['n_resolved']} samples, {need} needed)" for k, need in floor_only.items())
        + " inconclusive") if floor_only else ""
    if d.get("power", {}).get("inconclusive", True) and d["n_resolved"]:
        sentence += (f" The default set's {pp(e['point'])} rests on {d['n_resolved']} resolved samples, "
                     + ("under the 30-sample floor (the owner's power rule alone would count it)."
                        if default in floor_only else "too few to count."))
    tr = ""
    if other:
        tr = "<li>Train period: " + esc("; ".join(f"{k} {fmt(v['h1'])}" for k, v in other["sets"].items())) + ".</li>"
    tr = conc_li + tr
    card = f"""<div class="card"><p class="q">H1 · Is the larger nearby liquidation cluster reached first, more often than its distance predicts?</p>
<span class="chip{' yes' if supported else ''}">{label}</span>
<div class="big">{pp(e['point'])}</div><div class="muted small">excess hit rate vs b/(a+b), default set, n = {d['n_resolved']} · 95% CI {pp(e['lo'])} to {pp(e['hi'])}</div>
<ul><li>Larger cluster reached first in {pct(d['hit_rate_larger'])} of {d['n_resolved']} resolved samples; distance alone predicted {pct(d['mean_p0_larger'])}.</li>
<li>Resolved samples per set: {esc(ns)}. Under the count the observed effect needs, a set is inconclusive (owner's scoring rule 4). Under 30 too: a floor Claude added after the first, crashed test scoring had printed three sets' results{esc(floor_txt)}.</li>
{tr}<li>Assumption sets agreeing with this verdict: <b>{agree} of {s['n_sets']}</b> ({s['n_beats']} beat the baseline; the pre-registered rule needs all 6).</li>
<li>Power check: a planted magnet of the pre-registered size was detected in {det} of 6 sets, one 3&times; stronger in {det3} of 6.</li></ul></div>"""
    return card, sentence


def h2_card(ev: dict, syn: dict | None, default: str) -> tuple[str, str]:
    s = ev["summary"]["h2"]
    d = ev["sets"][default]["h2"]
    e = d["oos_mse_reduction"]
    supported = s["supported"]
    agree = s["n_beats"] if supported else s["n_sets"] - s["n_beats"]
    null_ok = syn and sum(v["h2"]["oos_mse_reduction"]["lo"] <= 0 for v in syn["null"].values())
    sentence = (f"{'Supported' if supported else 'Not supported'}: adding cluster density near price to the "
                f"volatility controls {'cut' if e['point'] >= 0 else 'raised'} out-of-sample squared error by "
                f"{pc(abs(e['point']), 2).lstrip('+')} in the default set (reduction 95% CI {pc(e['lo'], 2)} to "
                f"{pc(e['hi'], 2)}{', so possibly no change at all' if e['lo'] <= 0 <= e['hi'] else ''}); "
                f"{s['n_beats']} of {s['n_sets']} assumption sets beat the controls.")
    card = f"""<div class="card"><p class="q">H2 · Does a dense cluster near price predict a bigger next-24h range than the controls do?</p>
<span class="chip{' yes' if supported else ''}">{'Supported' if supported else 'Not supported'}</span>
<div class="big">{pc(e['point'], 2)}</div><div class="muted small">out-of-sample MSE reduction from adding the map, default set · 95% CI {pc(e['lo'], 2)} to {pc(e['hi'], 2)}</div>
<ul><li>{d['n']} days, next-24h log range; controls: past range, 7-day volatility, funding, OI change, weekend.</li>
<li>Assumption sets agreeing with this verdict: <b>{agree} of {s['n_sets']}</b> ({s['n_beats']} beat the controls; the pre-registered rule needs all 6).</li>
<li>Null check: on shuffled bars the map added nothing in {null_ok} of 6 sets (no false positive).</li></ul></div>"""
    return card, sentence


def run() -> None:
    cfg = load_config()
    pre = load_prereg()
    names = [s["name"] for s in assumption_sets(cfg)]
    default = names[0]
    test = load_json(OUT / "eval_test.json")
    train = load_json(OUT / "eval_train.json")
    syn = load_json(OUT / "synthetic.json")
    qa = load_json(OUT / "qa.json")
    binfo = load_json(CACHE / "build_info.json") or {}
    runs = [json.loads(x) for x in (OUT / "test_runs.jsonl").read_text().splitlines()] \
        if (OUT / "test_runs.jsonl").exists() else []
    preview = test is None
    ev = train if preview else test
    if ev is None:
        raise SystemExit("run `lmap evaluate --period train` first")

    c1, s1 = h1_card(ev, syn, default, train)
    c2, s2 = h2_card(ev, syn, default)
    period_txt = (f"train period {pre['periods']['train'][0]} to {pre['periods']['train'][1]}" if preview else
                  f"held-out test period {pre['periods']['test'][0]} to {pre['periods']['test'][1]}")
    parts = [f'<!doctype html><html lang="en"><head><meta charset="utf-8">'
             f'<meta name="viewport" content="width=device-width,initial-scale=1">'
             f'<title>BTC liquidation-map test</title><style>{CSS}</style></head><body><main>',
             '<h1>Does a BTC liquidation map predict price?</h1>',
             f'<p class="lede">A liquidation map rebuilt point in time from free Binance data (Sep 2020 to Oct 2026), '
             f'scored on the {period_txt}, against baselines fixed before any data was downloaded.</p>']
    if preview:
        parts.append('<div class="banner">PREVIEW: the test period has not been scored yet. '
                     'These are train-period numbers (development only). Run <code>lmap all</code>.</div>')
    parts.append(f'<p class="verdict"><b>H1</b> {esc(s1)}<br><b>H2</b> {esc(s2)}</p>')
    parts.append(f'<div class="cards">{c1}{c2}</div>')
    parts.append('<p class="small muted">Research only: no trading, no advice. Each verdict is the pre-registered '
                 'rule: the effect counts only if its whole 95% interval is above zero in all six assumption sets.</p>')

    # ---------------- H1 detail
    parts.append('<h2>H1 · Which cluster does price reach first?</h2>')
    parts.append('<p>At every 4-hour mark the map gives the nearest notable short-liquidation band above price '
                 '(0.3&ndash;8% away) and the nearest notable long-liquidation band below. A driftless random walk reaches '
                 'the upper one first with probability b/(a+b) (a, b: log distances). If clusters pull price, the larger '
                 'one should be reached first more often than that.</p>')
    rows = [(n, ev["sets"][n]["h1"]["excess_hit_rate"], None if preview else train["sets"][n]["h1"]["excess_hit_rate"])
            for n in names]
    parts.append(forest(rows, lambda v: pp(v, 0).replace(" pp", ""), "excess hit rate, percentage points",
                        "H1 excess hit rate with 95% intervals per assumption set"))
    hdr = ["Assumption set", "Decision times", "No cluster pair", "Resolved", "Unresolved 7d", "Ties", "Censored",
           "Larger hit first", "Distance predicts", "Excess [95% CI]", "Samples needed (observed / 5 pp)",
           "Brier skill vs empirical [95% CI]"]
    trs = []
    for n in names:
        h = ev["sets"][n]["h1"]
        c = h["counts"]
        pw = h.get("power", {})
        need = (f"{pw.get('needed_for_observed_effect') or 'n/a'} / {pw.get('needed_for_5pp', 'n/a')}"
                + (" · inconclusive" if pw.get("inconclusive") else ""))
        trs.append([n, num(c.get("decision_times", 0)), num(c.get("no_pair", 0) + c.get("empty_map", 0)),
                    num(h["n_resolved"]), num(c.get("unresolved", 0)), num(c.get("tie", 0)), num(c.get("censored", 0)),
                    pct(h["hit_rate_larger"]), pct(h["mean_p0_larger"]), ci(h["excess_hit_rate"]), need,
                    ci(h["brier"]["skill_map_vs_empirical"], pc)])
    parts.append(table(hdr, trs))
    parts.append('<p class="small muted">Cluster pairs are rare under the pre-registered rule (a band must hold at least 3&times; '
                 'the mean band mass within &plusmn;15%), so most decision times give no sample; the low-leverage sets give '
                 'very few. Brier skill compares the map model logit(P) = c0 + c1&middot;logit(b/(a+b)) + c2&middot;ln(mass up / mass down) '
                 'with the same model without the mass term, both refitted every quarter on outcomes already resolved.</p>')
    cal = ev["sets"][default]["h1"]["calibration_theory"]
    parts.append('<h3>Distance baseline vs what happened (default set)</h3>')
    parts.append(calib_chart(cal, "Calibration of the distance baseline for the larger cluster",
                             "distance-only probability that the larger cluster is hit first",
                             "share hit first"))
    parts.append('<p class="small muted">Dots: decile bins of b/(a+b) for the larger side, with 95% intervals. '
                 'The diagonal is perfect calibration; dots above it would mean the larger cluster attracts price.</p>')

    # ---------------- H2 detail
    parts.append('<h2>H2 · Does cluster density near price predict volatility?</h2>')
    parts.append('<p>Every day at 00:00 UTC: OLS of the next-24h log range on six controls, with and without '
                 'ln(share of map mass within &plusmn;2% of price). Refitted every quarter on days already resolved.</p>')
    rows = [(n, ev["sets"][n]["h2"]["oos_mse_reduction"], None if preview else train["sets"][n]["h2"]["oos_mse_reduction"])
            for n in names]
    parts.append(forest(rows, lambda v: pc(v, 1), "out-of-sample MSE reduction",
                        "H2 MSE reduction with 95% intervals per assumption set"))
    trs = []
    for n in names:
        h, a = ev["sets"][n]["h2"], ev["sets"][n]["h2_alt_1pct"]
        trs.append([n, num(h["n"]), f"{h['mse_controls'] * 1e4:.3f}", f"{h['mse_map'] * 1e4:.3f}",
                    ci(h["oos_mse_reduction"], lambda v: pc(v, 2)), ci(a["oos_mse_reduction"], lambda v: pc(v, 2)),
                    f"{h['map_coef_by_quarter'][-1]:+.4f}" if h["map_coef_by_quarter"] else "-"])
    parts.append(table(["Assumption set", "Days", "MSE controls (×1e-4)", "MSE + map (×1e-4)",
                        "Reduction ±2% [95% CI]", "Alt. ±1% [95% CI]", "Map coef. (last fit)"], trs))

    # ---------------- synthetic
    if syn:
        parts.append('<h2>Does the method work at all? Synthetic checks</h2>')
        parts.append(f'<p>Null: whole 5-minute bars shuffled, so the map cannot know the future. Planted: the same '
                     f'path plus a drift of &mu; = {syn["planted_mu"] * 100:.4f}% per bar toward the larger cluster '
                     f'whenever the generator\'s own map shows a pair ({syn["planted_period"][0]} to '
                     f'{syn["planted_period"][1]}). &times;3 and &times;10 were added after the pre-registration '
                     f'as a power curve.</p>')
        trs = []
        for n in names:
            nl = syn["null"][n]
            row = [n, ci(nl["h1"]["excess_hit_rate"]), ci(nl["h2"]["oos_mse_reduction"], lambda v: pc(v, 2))]
            for k in ("x1", "x3", "x10"):
                r = syn["planted"][n] if k == "x1" else syn["power"][k][n]
                e = r["h1"]["excess_hit_rate"]
                row.append(f"{pp(e['point'])} {'detected' if e['lo'] > 0 else 'missed'} (n={r['h1']['n_resolved']})")
            trs.append(row)
        parts.append(table(["Assumption set", "Null: H1 excess", "Null: H2 reduction", "Planted ×1 (pre-reg.)",
                            "Planted ×3", "Planted ×10"], trs))

    # ---------------- map validity (not pre-registered)
    val = load_json(OUT / "validity.json")
    if val:
        parts.append('<h2>Is the map itself right? Validity checks</h2>')
        parts.append('<p>Not pre-registered: added at the owner\'s request, and it does not change the verdicts above. '
                     'Before every 5-minute bar, the map built from earlier bars says whether the bar\'s mark-price range will '
                     'reach a notable band (longs below the open, shorts above). Crossing bars are compared with bars of the '
                     'same size and direction that cross none: cells of ln(range) in 0.05 steps (about 5%) &times; '
                     '|return|/range in quarters &times; direction. 95% intervals from a 7-day block bootstrap. The '
                     '"size gap" column checks the matching: crossing bars minus their controls in ln(range), where 0 '
                     'means the same size.</p>')
        parts.append('<p class="small">A first version matched on |return| and range deciles. 95% of crossing bars then sat '
                     'in the top range decile with about twice the range of their controls (ln gap +0.70), so it mostly '
                     'measured bar size: it showed +18.5 liquidation seconds per bar for the default set instead of the '
                     '+8 below. The cells were refined before anything was reported.</p>')
        d0v = val["sets"].get(default)
        if d0v:
            o = d0v["oi_drop_bp"]
            c = d0v["coinm_liq_seconds"]["either"] if val.get("coinm_days") else None
            ci_pos = lambda r: r["lo"] > 0
            sg = lambda x: f"{x:+.1f}".replace("-", "−")
            n_oi = sum(ci_pos(v["oi_drop_bp"]) for v in val["sets"].values())
            line = (f'<p class="verdict"><b>Result.</b> Bars that reach a notable band show '
                    f'{"no" if not ci_pos(o) else "an"} extra OI drop compared with same-size bars '
                    f'(default set {sg(o["effect"])} bp, 95% CI {sg(o["lo"])} to {sg(o["hi"])}; {n_oi} of '
                    f'{len(val["sets"])} sets above zero)')
            if c:
                n_c = sum(ci_pos(v["coinm_liq_seconds"]["either"]) for v in val["sets"].values())
                line += (f', but on COIN-M days they carry more real liquidations: {c["control_mean"]:.1f} → '
                         f'{c["treated_mean"]:.1f} seconds with a liquidation per bar (default set, '
                         f'{sg(c["effect"])}, 95% CI {sg(c["lo"])} to {sg(c["hi"])}; {n_c} of {len(val["sets"])} '
                         f'sets above zero). So the map\'s notable bands sit where liquidations happen more often '
                         f'than bar size alone explains, on a contract it was not built from; breakouts to new highs or '
                         f'lows may explain part of it (see the limits below)')
            parts.append(line + '.</p>')
        rows = [(n, {"point": v["oi_drop_bp"]["effect"], "lo": v["oi_drop_bp"]["lo"], "hi": v["oi_drop_bp"]["hi"]}, None)
                for n, v in val["sets"].items()]
        parts.append(forest(rows, lambda v: f"{v:+.1f}".replace("-", "−"),
                            "extra open-interest drop in crossing bars, basis points of OI",
                            "Extra OI drop when a bar crosses a notable cluster, per assumption set"))
        trs = []
        for n, v in val["sets"].items():
            o, oL, oS = v["oi_drop_bp"], v["oi_drop_bp_long_side"], v["oi_drop_bp_short_side"]
            bp = lambda r: f"{r['effect']:+.2f} [{r['lo']:+.2f}, {r['hi']:+.2f}]".replace("-", "−")
            trs.append([n, f"{v['share_bars_crossing'] * 100:.2f}%", num(o["n_treated"]),
                        f"{v.get('balance_log_range', float('nan')):+.3f}".replace("-", "−"),
                        f"{o['control_mean']:+.2f}".replace("-", "−"), f"{o['treated_mean']:+.2f}".replace("-", "−"),
                        bp(o), bp(oL), bp(oS)])
        parts.append(table(["Assumption set", "Bars crossing", "Crossing bars", "Size gap (ln range)",
                            "OI drop, matched others (bp)", "OI drop, crossing (bp)", "Extra drop [95% CI]",
                            "Long side only", "Short side only"], trs))
        if val.get("oi_data_error_bars"):
            parts.append(f'<p class="small muted">OI data errors left out: {len(val["oi_data_error_bars"])} bars with a '
                         f'5-minute OI change beyond &plusmn;20%, all on 2021-05-22 05:15&ndash;05:30 UTC, when the feed came '
                         f'back from an outage at 2,772 contracts and ramped up to about 28,000. The map build itself '
                         f'reads this episode as a 90% OI fall and refill; see Data quality.</p>')
        if val.get("coinm_days"):
            sc = val["coinm_side_check"]
            trs = []
            for n, v in val["sets"].items():
                c = v["coinm_liq_seconds"]
                f3 = lambda r: (f"{r['control_mean']:.3f} → {r['treated_mean']:.3f} "
                                f"({r['effect']:+.3f} [{r['lo']:+.3f}, {r['hi']:+.3f}])").replace("-", "−")
                trs.append([n, f'{num(c["either"].get("n_treated_matched", c["either"]["n_treated"]))} of '
                               f'{num(c["either"]["n_treated"])}', f3(c["either"]), f3(c["long"]), f3(c["short"])])
            parts.append(f'<h3>Real liquidations: Binance COIN-M BTCUSD_PERP, {val["coinm_days"]} days '
                         f'({val["coinm_range"][0]} to {val["coinm_range"][1]})</h3>')
            rows = [(n, {k: v["coinm_liq_seconds"]["either"][s] for k, s in (("point", "effect"), ("lo", "lo"), ("hi", "hi"))},
                     None) for n, v in val["sets"].items()]
            parts.append(forest(rows, lambda v: f"{v:+.1f}".replace("-", "−"),
                                "extra seconds with a liquidation per 5-minute bar",
                                "Extra real liquidations when a bar crosses a notable cluster, per assumption set"))
            parts.append(table(["Assumption set", "Crossing bars (matched of all)",
                                "Liquidation seconds per bar: others → crossing (diff [95% CI])",
                                "Long liquidations, long bands", "Short liquidations, short bands"], trs, num_cols={1}))
            parts.append(f'<p class="small muted">Binance\'s liquidation stream sends at most one order per second, so the '
                         f'outcome is seconds with at least one liquidation, not size. COIN-M is the inverse BTCUSD contract, '
                         f'not the USDT-M contract the map is built from. Side check: in down bars '
                         f'{sc.get("long_share_in_down_bars", float("nan")) * 100:.0f}% of liquidation seconds are longs, in up bars '
                         f'{sc.get("long_share_in_up_bars", float("nan")) * 100:.0f}%.</p>')
        d0 = val["sets"].get(default, {})
        if "spearman_cleared_mass_vs_oi_drop" in d0:
            parts.append(f'<p class="small">Dose check, default set: across bars where the map clears any mass, the amount '
                         f'cleared and the OI drop have Spearman {d0["spearman_cleared_mass_vs_oi_drop"]:+.2f}; the bar\'s '
                         f'range alone gives {d0["spearman_range_vs_oi_drop_same_bars"]:+.2f} on the same bars.</p>')
        parts.append('<p class="small muted">Limits: matching on size and direction does not remove every confounder '
                     '(crossing bars are often breakouts to new local highs or lows). The default and low-leverage sets have '
                     'only a few dozen crossing bars on COIN-M days, so their intervals rest on few bars. A cross-check on Tardis sample days '
                     '(Binance USD-M and Bybit) exists only in a private local appendix, because Tardis\'s terms forbid '
                     'sharing anything derived from their data.</p>')

    # ---------------- extra checks (not pre-registered; DVOL results stay private)
    xt, xr = load_json(OUT / "extra_ls_test.json"), load_json(OUT / "extra_ls_train.json")
    has_dvol = any((OUT / f"extra_dvol_{p}_private.json").exists() for p in ("train", "test"))
    if xt or xr:
        xe = xt or xr
        parts.append('<h2>Extra checks (not pre-registered)</h2>')
        parts.append('<p>Two checks the owner approved on 28 Nov 2026, after the test scoring above. Each was written into '
                     '<code>backtest_variants.toml</code> (commit 3ba841b) before it ran, scored on the train period, and then '
                     'scored once on the held-out period (see the scoring log). They do not change the H1 and H2 verdicts.</p>')
        parts.append('<h3>Crowded positioning: does the top-trader long/short ratio help H1?</h3>')
        parts.append('<p>z<sub>ls</sub> is the 30-day z-score of ln(top-trader long/short position ratio), read from the '
                     'metrics snapshot at &tau; &minus; 5 minutes, the same snapshot the map uses. It is added to the H1 map '
                     'model as c<sub>3</sub>&middot;z<sub>ls</sub> and compared with the map model without it on the same '
                     'samples: Brier skill, quarterly refits on outcomes already resolved, 7-day block bootstrap. Expected sign, '
                     'written down before running: when top traders are crowded long, the long cluster below is hit first, so '
                     'c<sub>3</sub> &lt; 0. A set supports the idea only if its interval is above zero and c<sub>3</sub> is '
                     'negative in most quarterly fits.</p>')
        big = [n for n in names if not xe["sets"][n]["inconclusive"]]
        small = [n for n in names if xe["sets"][n]["inconclusive"]]
        k = sum(xe["sets"][n]["supported"] for n in big)
        neg = sum(xe["sets"][n]["c3_negative"] for n in big)
        fits = sum(xe["sets"][n]["c3_fits"] for n in big)
        sup = bool(xe["supported"]) and not small
        per = "held-out period" if xt else "train period"
        parts.append(f'<p class="verdict"><b>Result ({per}).</b> {"Supported" if sup else "Not supported"}: the long/short '
                     f'term improves the map model in {k} of {len(big)} sets with at least 30 samples ('
                     + ", ".join(f'{n} {pc(xe["sets"][n]["skill_ls_vs_map"]["point"])}' for n in big) +
                     f'), and c<sub>3</sub> has the expected negative sign in {neg} of {fits} of their quarterly fits. '
                     f'{len(small)} sets have fewer than 30 samples (' +
                     ", ".join(f'{n} {xe["sets"][n]["n"]}' for n in small) + ') and are inconclusive.</p>')

        def ls_cells(v: dict | None) -> list[str]:
            if v is None:
                return ["-", "-", "-"]
            s = v["skill_ls_vs_map"]
            return [num(v["n"]), ci(s, pc) if v["n"] >= 2 else "too few samples", f'{v["c3_negative"]} of {v["c3_fits"]}']

        def reading(v: dict) -> str:
            if v["inconclusive"]:
                return "inconclusive (n < 30)"
            if v["supported"]:
                return "supports it"
            s = v["skill_ls_vs_map"]["verdict"]
            return s + ("" if v["sign_as_expected"] else "; c3 mostly positive")

        trs = []
        for n in names:
            t = xt["sets"][n] if xt else None
            r = xr["sets"][n] if xr else None
            trs.append([n, *ls_cells(t), reading(t) if t else "-", *ls_cells(r)])
        parts.append(table(["Assumption set", "Samples, test", "Brier skill, test [95% CI]", "c3 < 0, test fits", "Reading",
                            "Samples, train", "Brier skill, train [95% CI]", "c3 < 0, train fits"], trs,
                           num_cols={1, 2, 3, 5, 6, 7}))
        d0 = (xr or xe)["sets"][default]
        parts.append(f'<p class="small muted">Data gap: Binance Vision\'s metrics files leave the top-trader ratios blank for '
                     f'most of 2022 (about 0&ndash;31% of snapshots per quarter), while open interest is complete. Following the '
                     f'logged rule, samples without a snapshot at &tau; &minus; 5 minutes or with under 80% of the 30-day window '
                     f'are dropped and counted: {num(d0["dropped_no_z"])} train samples in the default set. The held-out period '
                     f'is fully covered. Only one ratio column and one window were tried; any other would be a new variant.</p>')
        if has_dvol:
            parts.append('<h3>Implied volatility as an extra H2 control</h3>')
            parts.append('<p>A second check adds Deribit\'s DVOL index (BTC implied volatility, hourly, from Deribit\'s public '
                         'API), taken from the last hourly bar that ended at or before &tau; &minus; 5 minutes, as a seventh H2 '
                         'control, and asks again whether the map term lowers the out-of-sample error. Deribit\'s terms allow '
                         'its market data for personal use only, so the results of this check are kept in a private local '
                         'appendix and are not shown here.</p>')

    # ---------------- scoring rules, variants, untested
    parts.append('<h2>Variants tried and what was not tested</h2>')
    main_runs = [r for r in (runs or []) if not r.get("scope")]
    extra_runs = [r for r in (runs or []) if r.get("scope")]
    n_attempts = sum(r.get("event") in ("started", "crashed") for r in main_runs)
    n_extra = sum(r.get("event") in ("started", "crashed") for r in extra_runs)
    try:
        n_var = tomllib.loads((ROOT / "backtest_variants.toml").read_text(encoding="utf-8")).get("tried", "?")
    except (OSError, tomllib.TOMLDecodeError):
        n_var = "?"
    parts.append(f'<p>Variants of the H1/H2 backtest run so far: {n_var} of 10, the six pre-registered assumption sets and '
                 'the two extra checks above (log in <code>backtest_variants.toml</code>). Scoring attempts on the held-out '
                 f'period: {n_attempts} for the six sets together' +
                 (f', plus {n_extra} for the extra checks' if n_extra else '') + ' (see the scoring log). The backtest '
                 'tests predictions, not a trading rule, so profit per trade after costs, profit factor and drawdown do not '
                 'apply here; the paper trader reports those for its rules.</p>')
    parts.append('<p>Not tested (round two, only if round one had beaten its baseline): order-flow confirmation at entry; '
                 'crowded funding plus a cluster on the crowded side; cascade exhaustion after a liquidation spike; '
                 'map-based exits; a regime filter. Also untested: a rebuild that skips the 2021-05-22 OI data error '
                 '(see Data quality); other long/short ratio columns or windows.</p>')

    # ---------------- data QA
    if qa:
        fr = qa["frame"]
        parts.append('<h2>Data quality</h2>')
        kg = fr["gaps"]["klines"]
        trs = [["5m klines", num(qa["klines"]["files"]), num(fr["days_with_288"]["kl"]) + f" of {fr['days']}",
                num(kg["missing_bars"]),
                f"{kg['longest_bars']} bars from {str(kg['longest_at'])[:10]}" if kg["longest_bars"] else "none"],
               ["5m mark-price klines", num(qa["mark"]["files"]), num(fr["days_with_288"]["mk"]) + f" of {fr['days']}",
                num(fr["gaps"]["mark"]["missing_bars"]),
                f"{fr['gaps']['mark']['longest_bars']} bars from {fr['gaps']['mark']['longest_at'][:10]}"],
               ["Open interest (metrics)", num(qa["metrics"]["files"]), num(fr["days_with_288"]["oi"]) + f" of {fr['days']}",
                num(fr["gaps"]["oi"]["missing_bars"]),
                f"{fr['gaps']['oi']['longest_bars']} bars from {fr['gaps']['oi']['longest_at'][:10]}"],
               ["Funding (8-hourly)", num(qa["funding"]["files"]), f"{num(qa['funding']['rows'])} rows", "-", "-"]]
        parts.append(table(["Dataset", "Zip files", "Days with 288 bars", "Missing bars", "Longest gap"], trs,
                           num_cols={1, 3}))
        lag = fr["oi_alignment_spearman_absdOI_vs_volume_by_lag"]
        mg = qa["metrics"]
        parts.append(f'<p class="small">OI timestamp alignment: |&Delta;OI| over each bar correlates best with that same '
                     f'bar\'s volume (Spearman, train period: lag &minus;1 {lag["-1"]:.2f}, lag 0 <b>{lag["0"]:.2f}</b>, '
                     f'lag +1 {lag["1"]:.2f}), so a metrics row stamped T is the snapshot at T. The metrics files held '
                     f'{num(mg["duplicate_rows"])} duplicate rows (identical copies, {mg["conflicting_duplicates"]} '
                     f'conflicting) and are not always sorted; both handled. Missing mark-price bars fall back to traded '
                     f'high/low for clearing; OI changes across gaps longer than 1 hour are not applied '
                     f'({binfo.get(default, {}).get("oi_gaps_skipped", "?")} such gaps).</p>')
        parts.append('<p class="small"><b>Known OI data error, found after the first test scoring and left in the '
                     'build:</b> on 2021-05-22 the OI feed stayed at 26,168 contracts for about four hours, was missing for '
                     '40 minutes, came back at 2,772 and climbed to about 28,000 by 05:35 UTC. The build reads that as a '
                     '90% fall in OI (most of the map decays away) followed by about 25,000 new contracts at 35,500&ndash;'
                     '35,900 USD. Their shorts were all cleared by 26 July 2021; the lowest 5&times; longs (liquidation near '
                     '28,600) stayed on the map, shrinking with OI turnover, until price reached them on 11 May 2022. So the '
                     'error touches training-period features in 2021 and the first half of 2022 (and, through them, the '
                     'refitted coefficients), not the map in the test period (2025&ndash;2026). Not fixed, because changing '
                     'the build after test numbers had been printed would be a method change chosen with test results in '
                     'view; a rebuild without it is listed as untested.</p>')

    # ---------------- method, pre-registration, provenance
    parts.append('<h2>Method and pre-registration</h2>')
    parts.append('<p>The map: every 5-minute OI increase is new contracts at the bar\'s VWAP, split between longs and '
                 'shorts (evenly, or tilted by the taker buy share) and over leverage tiers 5/10/25/50/100x; each lands '
                 'at its liquidation price, entry&middot;(1 &minus; 1/L + 0.4%) for longs and entry&middot;(1 + 1/L &minus; 0.4%) '
                 'for shorts. A level is cleared when the mark price crosses it; an OI decrease shrinks every open '
                 'position proportionally. A decision at time &tau; sees the map after the bar that closed at &tau; &minus; 5 '
                 'minutes (one bar of publication delay) and the price at &tau;; outcomes use only bars from &tau; on. '
                 'Six assumption sets vary the leverage mix and the side split.</p>')
    pr = git("log", "--format=%h %ad %s", "--date=short", "--", "preregistration.toml")
    cf = git("log", "--format=%h %ad %s", "--date=short", "--", "config.toml")
    def block(txt: str) -> str:
        return txt[txt.index("[periods]"):txt.index("# ----", txt.index("[robustness]"))]
    h12 = block((ROOT / "preregistration.toml").read_text(encoding="utf-8"))
    orig = git("show", "3b3be25:preregistration.toml")
    same = bool(orig) and block(orig).strip() == h12.strip()
    status = ("not compared: commit 3b3be25 is in a history that isn't published" if not orig else
              "identical to the version committed in 3b3be25, before any data was downloaded" if same else
              "CHANGED since 3b3be25; see the file history")
    parts.append(f'<details><summary>Pre-registered definitions: periods, H1, H2, robustness ({status})</summary>'
                 f'<p class="small">History of preregistration.toml (later commits may add paper-trading sections): '
                 f'<code>{esc(pr)}</code></p><pre>{esc(h12)}</pre></details>')
    parts.append('<details><summary>Changes and interpretations after registration</summary><ul>'
                 f'<li>config.toml map bin width 0.001 &rarr; 0.0005, so a 0.25% band is exactly 5 bins (docs/design.md '
                 f'already said so; changed before any data was parsed). History: <code>{esc(cf)}</code></li>'
                 '<li>"ln(range past 24h)" is read as ln(high/low) of the past 24 hours, the same construction as the target.</li>'
                 '<li>A notable band compares the side mass (short above price, long below) with 3&times; the mean of '
                 'long + short mass per band within &plusmn;15%.</li>'
                 '<li>Funding control: the last rate settled at or before &tau; &minus; 5 minutes.</li>'
                 '<li>H1 samples whose two clusters hold exactly equal mass are excluded and counted (none so far).</li>'
                 '<li>Train-period scoring starts with OOS predictions in the first quarter after one year of train data.</li>'
                 '<li>Synthetic power curve (planted &times;3, &times;10) added; the pre-registered check is &times;1.</li>'
                 '<li>Owner\'s scoring rule (27 Nov 2026, after registration, before the final test scoring): H1 sets '
                 'with fewer resolved samples than the observed effect needs (80% power, two-sided 5%) are marked '
                 'inconclusive. Claude added a second condition, fewer than 30 resolved samples, at 22:06 UTC, after '
                 'the first, crashed test scoring had printed the test results of three sets (found by the lookahead '
                 'double check, 28 Nov 2026). These add labels; they change no estimate and no pre-registered verdict.</li>'
                 '<li>A set with no resolved test samples now gets "no samples" instead of crashing the scoring '
                 '(see the scoring log).</li></ul></details>')
    if runs:
        lines = "".join(f"<li>{esc(r['utc'])} · {esc(r.get('event', 'finished'))}"
                        f"{' · ' + esc(r['scope']) if r.get('scope') else ''} at commit {esc(r['commit'])}"
                        f"{' (uncommitted: ' + esc(', '.join(r.get('dirty_files') or ['?'])) + ')' if r.get('dirty') else ''}"
                        f"{'<br><span class=small>' + esc(r['note']) + '</span>' if r.get('note') else ''}</li>"
                        for r in runs)
        attempts = sum(r.get("event") in ("started", "crashed") for r in runs if not r.get("scope"))
        extra_n = sum(r.get("event") in ("started", "crashed") for r in runs if r.get("scope"))
        parts.append(f'<details open><summary>Test-period scoring log ({attempts} attempt{"s" if attempts != 1 else ""}'
                     f'{f" for the pre-registered sets, {extra_n} for the extra checks" if extra_n else ""})'
                     f'</summary><ul>{lines}</ul><p class="small">Every scoring of the held-out period is logged here, '
                     f'crashed attempts included.</p></details>')
    parts.append(f'<footer><p>Data: <b>Binance Vision</b> (data.binance.vision), USD-M futures BTCUSDT 5m klines, 5m mark-price '
                 f'klines, daily metrics (open interest), funding rates; November 2026 from the Binance public REST API. '
                 f'Used under the Vision Dataset Terms v1.0 (26 Aug 2026): CC BY-NC-SA 4.0, personal backtesting (cl. 4.1); '
                 f'raw files are not redistributed (cl. 4.3). This report is a derived work: '
                 f'<a href="https://creativecommons.org/licenses/by-nc-sa/4.0/">CC BY-NC-SA 4.0</a>, credit Binance Vision '
                 f'(cl. 2.4, 4.5). Research only; nothing here is trading or investment advice.</p>'
                 f'<p>Scored {esc(ev["created_utc"])} at commit {esc(ev["git"]["commit"])}'
                 f'{" (uncommitted: " + esc(", ".join(ev["git"].get("dirty_files", []))) + ")" if ev["git"]["dirty"] else ""}. '
                 f'Rebuild: <code>lmap all</code>.</p></footer>')
    parts.append(f'<div id="tip" role="tooltip"></div><script>{JS}</script></main></body></html>')
    REPORT.mkdir(exist_ok=True)
    (REPORT / "index.html").write_text("".join(parts), encoding="utf-8")
    print("wrote", REPORT / "index.html", "(preview)" if preview else "")
