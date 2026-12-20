"""Step 6: turn a hitter's report.md and stat sheet into one shareable HTML file.

Usage: .venv/bin/python scripts/build_page.py reports/sal-frelick-2026

The words come from report.md; the header and every chart come from the stat sheet.
Fonts and images go inside the file so it can be sent or hosted on its own.
"""
import base64
import json
import math
import re
import sys
from html import escape
from pathlib import Path
from statistics import median

sys.path.insert(0, str(Path(__file__).resolve().parent))
from check_numbers import passed_check  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
TEMPLATE = ROOT / "template"
NAVY, GOLD, SUB, LINE, MUTED, CREAM = (
    "#0E1A2B", "#C9A23A", "#565E6B", "#D8D1C1", "#C2BBAA", "#F3EEE3")
PARTS = ["Bulk/Role", "Offensive Quality", "Contact & Power", "Batted Ball Profile", "Plate Discipline"]
GROUPS = {"fastball": "Fastball", "breaking": "Breaking", "offspeed": "Offspeed"}


def sections(season):
    return ["Overview", "Performance", "Production by Pitch Type", "Strengths, Weaknesses, Style",
            f"What to Watch in {season + 1}", "Data & Methods"]


def data_uri(path, kind):
    return f"data:{kind};base64,{base64.b64encode(path.read_bytes()).decode()}"


def rate(v):
    return f"{v:.3f}".removeprefix("0")


# --- report.md -> HTML ---

def inline(text):
    out = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", escape(text, quote=False))
    return re.sub(r"\*(\S.*?)\*", r"<em>\1</em>", out)


def table_html(lines):
    rows = [[c.strip() for c in l.strip().strip("|").split("|")] for l in lines]
    head, body = rows[0], rows[2:]
    # Percentiles sit on their own line under the value
    cell = lambda c: re.sub(r" \((\d+(?:st|nd|rd|th))\)$", r"<span>\1 percentile</span>", inline(c))
    out = "<thead><tr>" + "".join(
        f'<th scope="col">{inline(c)}</th>' if c else "<td></td>" for c in head) + "</tr></thead><tbody>"
    for r in body:
        out += f'<tr><th scope="row">{inline(r[0])}</th>' + "".join(f"<td>{cell(c)}</td>" for c in r[1:]) + "</tr>"
    return f'<div class="table"><table>{out}</tbody></table></div>'


def label(line):
    """The text of a bold-only line such as **Bulk/Role:**, which is a small heading."""
    m = re.fullmatch(r"\*\*([^*]+?):?\*\*", line.strip())
    return m and m[1].strip()


def blocks(text):
    """Paragraphs, bullet lists, tables and bold-only lines: all report.md uses besides charts."""
    out = []
    for block in re.split(r"\n\s*\n", text.strip()):
        lines = block.splitlines()
        if not lines:
            continue
        if label(lines[0]):
            out.append(f"<h3>{escape(label(lines[0]))}</h3>")
            lines = lines[1:]
        if not lines:
            continue
        if lines[0].startswith("|"):
            out.append(table_html(lines))
        elif lines[0].startswith("- "):
            out.append("<ul>" + "".join(f"<li>{inline(l[2:])}</li>" for l in lines) + "</ul>")
        else:
            out.append(f"<p>{inline(' '.join(lines))}</p>")
    return "\n".join(out)


CHART = re.compile(r"^(?:\[chart\]|!\[\[.*\]\])\s*$", re.M)   # a pasted Obsidian image marks a chart's place too


def with_charts(name, text, charts):
    """A section's text, with each [chart] line replaced by the next chart that belongs there."""
    parts = CHART.split(text)
    if len(parts) - 1 != len(charts):
        sys.exit(f"'{name}' needs {len(charts)} [chart] lines and has {len(parts) - 1}.")
    return "".join(blocks(t) + c for t, c in zip(parts, charts + [""]))


def read_report(text, season):
    """The line under the title, and each section's text."""
    parts = re.split(r"^##+ +(.+)$", text, flags=re.M)
    found = {h.strip(): t for h, t in zip(parts[1::2], parts[2::2])}
    if list(found) != sections(season):
        sys.exit("report.md must have these sections, in this order:\n  " + "\n  ".join(sections(season))
                 + "\nIt has:\n  " + "\n  ".join(found))
    labels = [label(l) for l in found["Performance"].splitlines() if label(l)]
    if labels != PARTS:
        sys.exit(f"'Performance' must have these bold headings, in this order: {', '.join(PARTS)}.\n"
                 f"It has: {', '.join(labels)}")
    return parts[0].lstrip().partition("\n")[2], found


# --- charts ---

def figure(title, note, inner):
    return f"<figure><figcaption>{escape(title)}<span>{escape(note)}</span></figcaption>{inner}</figure>"


def text(x, y, s, anchor="start", color=SUB, size=13, weight=400):
    # The cream outline keeps labels readable where they cross dots or lines
    return (f'<text x="{x:.1f}" y="{y:.1f}" text-anchor="{anchor}" fill="{color}" font-size="{size}" '
            f'font-weight="{weight}" stroke="{CREAM}" stroke-width="4" paint-order="stroke">{escape(s)}</text>')


def ordinal(n):
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def header_row(y, first, cols, W):
    return (text(0, y, first, color=NAVY, size=15, weight=600)
            + "".join(text(x, y, n, "end", NAVY, 13, 600) for x, n in cols)
            + f'<line x1="0" x2="{W}" y1="{y+10}" y2="{y+10}" stroke="{NAVY}" stroke-width="2"/>')


def playing_time_chart(sheet):
    rows, bats = sheet["playing_time"], sheet["player"]["bats"]
    # Until the nightly build has made the service time table, there are no days to show
    with_days = any(r["service_days"] is not None for r in rows)
    W, L = 680, 66
    R = 246 if with_days else 352
    cols = ([(296, "PA"), (392, "vs. RHP"), (488, "vs. LHP"), (572, "IL days"), (676, "Service")] if with_days
            else [(432, "PA"), (546, "vs. RHP"), (676, "vs. LHP")])
    kind = {"R": "right-handed", "L": "left-handed"}.get(bats, "switch-hitting")
    out = (f'<rect y="8" width="14" height="14" fill="{MUTED}"/>' + text(21, 20, "vs. RHP", color=NAVY)
           + f'<rect x="112" y="8" width="14" height="14" fill="{GOLD}"/>' + text(133, 20, "vs. LHP", color=NAVY)
           + f'<line x1="232" x2="232" y1="6" y2="24" stroke="{NAVY}" stroke-width="2"/>'
           + text(241, 20, f"Typical {kind} regular", color=NAVY) + header_row(64, "Season", cols, W))
    y, said = 54, []
    for r in rows:
        y += 50
        m, b = y - 5, 600 if r["season"] == sheet["season"] else 400
        cut = L + (R - L) * r["vs_rhp"] / r["pa"]
        out += (f'<rect x="{L}" y="{m-8}" width="{max(0, cut-L-1):.1f}" height="16" fill="{MUTED}"/>'
                f'<rect x="{cut+1:.1f}" y="{m-8}" width="{max(0, R-cut-1):.1f}" height="16" fill="{GOLD}"/>')
        if r["regulars_share_vs_lhp"]:
            x = L + (R - L) * (1 - r["regulars_share_vs_lhp"])
            out += f'<line x1="{x:.1f}" x2="{x:.1f}" y1="{m-13}" y2="{m+13}" stroke="{NAVY}" stroke-width="2"/>'
        out += text(0, y, str(r["season"]), color=NAVY, size=14, weight=b) + text(cols[0][0], y, str(r["pa"]), "end", NAVY, 14, b)
        for (x, _), n in zip(cols[1:], (r["vs_rhp"], r["vs_lhp"])):
            out += text(x, y, f"{100 * n / r['pa']:.1f}%", "end", NAVY, 14, b) + text(x, y + 19, f"{n} PA", "end", SUB, 12)
        if with_days:
            for (x, _), n in zip(cols[3:], (r["il_days"], r["service_days"])):
                out += text(x, y, "n/a" if n is None else str(n), "end", NAVY, 14, b)
            out += text(676, y + 19, "days", "end", SUB, 12)
        said.append(f"{r['season']}: {r['pa']} PA, {100 * r['vs_lhp'] / r['pa']:.1f}% vs. LHP")
    note = ("Share of PA against each side, days on the injured list and estimated service days (172 is a full year)."
            if with_days else "Share of PA against each side.")
    return figure("Playing time", note, f'<svg viewBox="0 0 {W} {y+26}" role="img" aria-label="{"; ".join(said)}">{out}</svg>')


def production_chart(sheet):
    splits = [(n, sheet["production_by_hand"][k]) for k, n in
              (("all", "Overall"), ("vs_rhp", "vs. RHP"), ("vs_lhp", "vs. LHP")) if sheet["production_by_hand"][k]]
    plotted = lambda r: r["pa"] >= 50 and None not in (r["woba"]["value"], r["xwoba"]["value"])
    # Tiny samples can land anywhere, so they get numbers but no dots, and don't stretch the scale
    vals = [v for _, rows in splits for r in rows if plotted(r)
            for v in (r["woba"]["value"], r["xwoba"]["value"], r["league_woba"])] or [.28, .36]
    pad = max(.006, (.08 - (max(vals) - min(vals))) / 2)  # keeps small gaps from looking big
    lo, hi = min(vals) - pad, max(vals) + pad
    W, L, R = 680, 80, 352
    cols = [(432, "wOBA"), (512, "xwOBA"), (586, "OPS"), (676, "PA")]
    X = lambda v: L + (v - lo) / (hi - lo) * (R - L)
    out = (f'<circle cx="7" cy="15" r="7" fill="{GOLD}"/>' + text(21, 20, "wOBA", color=NAVY)
           + f'<circle cx="112" cy="15" r="6" fill="{CREAM}" stroke="{NAVY}" stroke-width="2"/>' + text(125, 20, "xwOBA", color=NAVY)
           + f'<line x1="222" x2="222" y1="6" y2="24" stroke="{SUB}" stroke-width="2"/>' + text(231, 20, "League wOBA", color=NAVY))
    y, faded, said = 32, False, []
    for i, (name, rows) in enumerate(splits):
        y += 32 if i == 0 else 62
        out += (header_row(y, name, cols, W) if i == 0 else text(0, y, name, color=NAVY, size=15, weight=600)
                + f'<line x1="0" x2="{W}" y1="{y+10}" y2="{y+10}" stroke="{LINE}"/>')
        y += 8
        for j, r in enumerate(rows):
            y += 32 if j == 0 else 50
            m, b = y - 5, 600 if j == 0 else 400
            w, xw = r["woba"]["value"], r["xwoba"]["value"]
            row = text(0, y, r["span"], color=NAVY, size=14, weight=b)
            if plotted(r):
                g = X(r["league_woba"])
                row += (f'<line x1="{L}" x2="{R}" y1="{m}" y2="{m}" stroke="{LINE}"/>'
                        f'<line x1="{X(w):.1f}" x2="{X(xw):.1f}" y1="{m}" y2="{m}" stroke="{NAVY}" stroke-width="3"/>'
                        f'<line x1="{g:.1f}" x2="{g:.1f}" y1="{m-10}" y2="{m+10}" stroke="{SUB}" stroke-width="2"/>'
                        f'<circle cx="{X(xw):.1f}" cy="{m}" r="6" fill="{CREAM}" stroke="{NAVY}" stroke-width="2"/>'
                        f'<circle cx="{X(w):.1f}" cy="{m}" r="7" fill="{GOLD}"/>')
            for (x, _), k in zip(cols, ("woba", "xwoba", "ops")):
                v, p = r[k]["value"], r[k]["percentile"]
                row += text(x, y, "n/a" if v is None else rate(v), "end", NAVY, 14, b)
                row += text(x, y + 19, ordinal(p), "end", SUB, 12) if p else ""
            row += text(676, y, f"{r['pa']:,}", "end", SUB, 14, b)
            out += f'<g opacity="{1 if r["enough_pa"] else .55}">{row}</g>'
            faded |= not r["enough_pa"]
            said.append(f"{name} {r['span']}: " + ", ".join(
                f"{'n/a' if r[k]['value'] is None else rate(r[k]['value'])} {n}" for k, n in (("woba", "wOBA"), ("xwoba", "xwOBA"), ("ops", "OPS"))))
    return figure("Production by pitcher hand", "Percentiles are under each number; 99 is best."
                  + (" Faded rows have too few PA to rank." if faded else ""),
                  f'<svg viewBox="0 0 {W} {y+26}" role="img" aria-label="{"; ".join(said)}">{out}</svg>')


def contact_chart(sheet):
    spans = sheet["trends"]["all"]
    spans = [spans[-2], spans[-1]] if len(spans) > 1 else spans  # this season, then three combined
    W, PW = 680, 320
    out = (f'<rect y="8" width="14" height="14" fill="{GOLD}"/>' + text(21, 20, "Actual", color=NAVY)
           + f'<rect x="100" y="8" width="14" height="14" fill="{GOLD}" fill-opacity=".45"/>'
           + text(121, 20, "Expected", color=NAVY))
    said = []
    for px, r in zip((0, 360), spans):
        y = 84
        out += (text(px, 58, r["span"], color=NAVY, size=15, weight=600) + text(px + PW, 58, f"{r['pa']:,} PA", "end")
                + f'<line x1="{px}" x2="{px+PW}" y1="68" y2="68" stroke="{NAVY}" stroke-width="2"/>')
        for pair in (("avg", "xba"), ("slg", "xslg"), ("iso", "xiso")):
            for k, fade, b in zip(pair, (1, .45), (600, 400)):
                v, p = r["stats"][k]["value"], r["stats"][k]["percentile"]
                name = {"avg": "AVG", "xba": "xBA", "slg": "SLG", "xslg": "xSLG", "iso": "ISO", "xiso": "xISO"}[k]
                shown = "n/a" if v is None else rate(v)
                out += text(px, y + 16, name, color=NAVY, size=14, weight=b) + text(px + 97, y + 16, shown, "end", NAVY, 14, b)
                out += f'<rect x="{px+108}" y="{y+2}" width="160" height="18" fill="{LINE}" fill-opacity=".5"/>'
                if p:
                    out += (f'<rect x="{px+108}" y="{y+2}" width="{1.6*p:.1f}" height="18" fill="{GOLD}" fill-opacity="{fade}"/>'
                            + text(px + PW, y + 16, ordinal(p), "end", NAVY, 14, b))
                said.append(f"{r['span']} {name} {shown}" + (f", {ordinal(p)} percentile" if p else ""))
                y += 26
            y += 14
    few = any(not r["enough_pa"] for r in spans)
    return figure("Contact and power", "Bars show MLB percentile; 99 is best."
                  + (" No bar means too few PA to rank." if few else ""),
                  f'<svg viewBox="0 0 {W} {y}" role="img" aria-label="{"; ".join(said)}">{out}</svg>')


def league_chart(sheet):
    """Each batted-ball stat as the spread of MLB hitters, with his dots on it."""
    spans, season = sheet["trends"]["all"], str(sheet["season"])
    now = next(r for r in spans if r["span"] == season)
    three = spans[-1] if len(spans) > 1 else None
    shapes = sheet["league_shapes"]
    names = {"ev90": "EV90", "median_la": "Launch angle", "sd_la": "Launch angle SD", "air_pct": "Air%",
             "pull_pct": "Pull%", "center_pct": "Center%", "oppo_pct": "Oppo%"}
    show = lambda k, v: ("n/a" if v is None else f"{v:.1f}" if k == "ev90" else f"{v:.1f}°" if k.endswith("_la")
                         else f"{100*v:.0f}%")
    W, x0, x1, y = 680, 166, 516, 30
    out = (f'<circle cx="8" cy="15" r="7" fill="{GOLD}" stroke="{NAVY}" stroke-width="1.5"/>' + text(21, 20, season, color=NAVY)
           + text(572, 20, season, "end", NAVY, 13, 600))
    if three:
        out += (f'<circle cx="86" cy="15" r="6" fill="{CREAM}" stroke="{NAVY}" stroke-width="2"/>'
                + text(99, 20, three["span"], color=NAVY) + text(676, 20, three["span"], "end", NAVY, 13, 600))
    out += (f'<rect x="190" y="8" width="14" height="14" fill="{MUTED}" fill-opacity=".7"/>'
            + text(211, 20, f"Hitters with {shapes['minimum_pa']}+ PA, {season}", color=NAVY))
    said = []
    for k, name in names.items():
        s = shapes["stats"][k]
        # Under 50 batted balls a rate can land anywhere, so he gets numbers but no dot
        dots = [(r, r["stats"].get(k, {"value": None, "percentile": None})) for r in (now, three) if r]
        plotted = [(r, v) for r, v in dots if v["value"] is not None and r["batted_balls"] >= 50]
        lo = min([s["low"]] + [v["value"] for _, v in plotted])
        hi = max([s["high"]] + [v["value"] for _, v in plotted])
        flip = k == "sd_la"  # a tighter spread is better, so it goes on the right
        X = lambda v: x1 - (v - lo) / (hi - lo) * (x1 - x0) if flip else x0 + (v - lo) / (hi - lo) * (x1 - x0)
        base, n = y + 46, len(s["heights"]) - 1
        curve = " ".join(f"{X(s['low'] + (s['high'] - s['low']) * i / n):.1f},{base - 36 * h:.1f}" for i, h in enumerate(s["heights"]))
        out += (f'<polygon points="{X(s["low"]):.1f},{base} {curve} {X(s["high"]):.1f},{base}" fill="{MUTED}" fill-opacity=".7"/>'
                f'<line x1="{X(s["median"]):.1f}" x2="{X(s["median"]):.1f}" y1="{base-36}" y2="{base}" stroke="{CREAM}" stroke-width="2"/>'
                f'<line x1="{x0}" x2="{x1}" y1="{base}" y2="{base}" stroke="{SUB}"/>' + text(0, base - 2, name, color=NAVY, size=14, weight=600))
        if flip:
            out += text(0, base + 18, "99th = tightest", size=12)
        at = [X(v["value"]) for _, v in plotted]
        together = len(at) == 2 and abs(at[0] - at[1]) < 3
        for r, v in reversed(plotted):  # this season goes on top
            first = r is now
            out += (f'<circle cx="{X(v["value"]):.1f}" cy="{base}" r="{7 if first else 11 if together else 6}" '
                    f'fill="{GOLD if first else CREAM}" stroke="{NAVY}" stroke-width="{1.5 if first else 2}"/>')
        close = len(at) == 2 and abs(at[0] - at[1]) < 52  # push the two labels apart
        for i, (r, v) in enumerate(plotted):
            if not v["percentile"]:
                continue
            left = close and (i == 0 if together else at[i] < at[1 - i])
            x, anchor = (at[i], "middle") if not close else (at[i] - 3, "end") if left else (at[i] + 3, "start")
            out += text(x, base + 26, ordinal(v["percentile"]), anchor, NAVY, 13, 600 if r is now else 400)
        for (r, v), x in zip(dots, (572, 676)):
            out += text(x, base - 2, show(k, v["value"]), "end", NAVY, 15, 600 if r is now else 400)
            said.append(f"{r['span']} {name} {show(k, v['value'])}" + (f", {ordinal(v['percentile'])} percentile" if v["percentile"] else ""))
        y += 72
    few = any(not r["enough_pa"] for r in (now, three) if r)
    return figure("Where he sits in the league", ("Percentiles are under each dot. Taller means more hitters there."
                  + (" No percentile means too few PA to rank." if few else "")
                  + (" No dot means under 50 batted balls." if now["batted_balls"] < 50 else "")),
                  f'<svg viewBox="0 0 {W} {y+14}" role="img" aria-label="{"; ".join(said)}">{out}</svg>')


# title, x, y, then what kind of hitter sits in each corner: top left, top right, bottom left, bottom right
SCATTERS = [
    ("What he swings at", "chase_pct", "iz_swing_pct", ("Selective, aggressive", "Swings at everything", "Patient", "Chases, takes strikes")),
    ("Swings and misses", "swing_pct", "whiff_pct", ("Low swing, misses", "High swing, misses", "Low swing, contact", "High swing, contact")),
    ("The counts he gets to", "two_strike_pct", "ahead_pct", ("Gets ahead", "Deep counts", "Ends it early", "Falls behind")),
    ("How it ends", "k_pct", "bb_pct", ("Walks, few Ks", "Walks and Ks", "Puts it in play", "Ks, few walks"))]
AXES = {"chase_pct": "Chase%", "iz_swing_pct": "IZ-Swing%", "swing_pct": "Swing%", "whiff_pct": "Whiff%", "k_pct": "K%",
        "bb_pct": "BB%", "two_strike_pct": "PA to two strikes", "ahead_pct": "PA to 2-0, 3-0, 3-1"}


def scatter(title, kx, ky, corners, league, now, three):
    W, H, L, R, T, B = 320, 392, 34, 319, 66, 336
    league = [p for p in league if p[kx] is not None and p[ky] is not None]
    # Under 50 PA he could land anywhere, so he gets numbers but no dot
    dots = [(r["stats"][kx]["value"], r["stats"][ky]["value"]) if r and r["pa"] >= 50 and kx in r["stats"]
            and None not in (r["stats"][kx]["value"], r["stats"][ky]["value"]) else None for r in (now, three)]
    points = [(p[kx], p[ky]) for p in league] + [p for p in dots if p]

    def scale(values, pad, a, b):
        lo, hi = min(values), max(values)
        lo, hi = lo - (hi - lo) * pad, hi + (hi - lo) * pad
        step = next(s for s in (.02, .05, .1, .2) if (hi - lo) / s <= 5)
        ticks = [i * step for i in range(math.ceil(lo / step), int(hi / step) + 1)]
        return (lambda v: a + (v - lo) / (hi - lo) * (b - a)), ticks
    X, xticks = scale([p[0] for p in points], .04, L, R)
    Y, yticks = scale([p[1] for p in points], .1, B, T)
    brief = {"two_strike_pct": "Two strikes", "ahead_pct": "Ahead"}
    numbers = []
    for k in (ky, kx):
        s = now["stats"].get(k, {"value": None, "percentile": None})
        numbers.append(f"{brief.get(k, AXES[k])} " + ("n/a" if s["value"] is None else f"{100 * s['value']:.1f}%")
                       + (f" ({ordinal(s['percentile'])})" if s["percentile"] else ""))
    out = (text(0, 14, title, color=NAVY, size=15, weight=600) + text(0, 34, f"{now['span']}: " + " · ".join(numbers), size=12)
           + f'<rect x="{L}" y="{T}" width="{R-L}" height="{B-T}" fill="none" stroke="{LINE}"/>')
    for p in league:
        out += f'<circle cx="{X(p[kx]):.1f}" cy="{Y(p[ky]):.1f}" r="3.2" fill="{MUTED}" fill-opacity=".75"/>'
    mx, my = X(median(p[kx] for p in league)), Y(median(p[ky] for p in league))
    out += (f'<line x1="{mx:.1f}" x2="{mx:.1f}" y1="{T}" y2="{B}" stroke="{SUB}" stroke-dasharray="4 3"/>'
            f'<line x1="{L}" x2="{R}" y1="{my:.1f}" y2="{my:.1f}" stroke="{SUB}" stroke-dasharray="4 3"/>')
    for label, (x, y, anchor) in zip(corners, ((L + 6, T + 16, "start"), (R - 6, T + 16, "end"),
                                               (L + 6, B - 8, "start"), (R - 6, B - 8, "end"))):
        out += text(x, y, label, anchor, NAVY, 12, 600)
    out += "".join(text(X(v), B + 17, f"{100 * v:.0f}%", "middle", size=11) for v in xticks)
    out += "".join(text(L - 5, Y(v) + 4, f"{100 * v:.0f}%", "end", size=11) for v in yticks)
    out += text((L + R) / 2, B + 36, AXES[kx], "middle", NAVY, 13, 600) + text(0, T - 8, AXES[ky], color=NAVY, size=13, weight=600)
    if dots[1]:
        out += f'<circle cx="{X(dots[1][0]):.1f}" cy="{Y(dots[1][1]):.1f}" r="6.5" fill="{CREAM}" stroke="{NAVY}" stroke-width="2"/>'
    if dots[0]:
        out += f'<circle cx="{X(dots[0][0]):.1f}" cy="{Y(dots[0][1]):.1f}" r="8" fill="{GOLD}" stroke="{NAVY}" stroke-width="2"/>'
    return f'<svg class="panel" viewBox="0 0 {W} {H}" role="img" aria-label="{title}. {", ".join(numbers)}">{out}</svg>'


def discipline_chart(sheet):
    spans, season = sheet["trends"]["all"], str(sheet["season"])
    now = next(r for r in spans if r["span"] == season)
    three = spans[-1] if len(spans) > 1 else None
    key = (f'<circle cx="8" cy="15" r="7" fill="{GOLD}" stroke="{NAVY}" stroke-width="1.5"/>' + text(21, 20, season, color=NAVY)
           + (f'<circle cx="86" cy="15" r="6" fill="{CREAM}" stroke="{NAVY}" stroke-width="2"/>' + text(99, 20, three["span"], color=NAVY)
              if three else "")
           + f'<circle cx="196" cy="15" r="4" fill="{MUTED}"/>'
           + text(207, 20, f"Hitters with {sheet['league_shapes']['minimum_pa']}+ PA, {season}", color=NAVY)
           + f'<line x1="480" x2="502" y1="15" y2="15" stroke="{SUB}" stroke-dasharray="4 3"/>' + text(509, 20, "League median", color=NAVY))
    few = "" if now["enough_pa"] else " No percentile means too few PA to rank."
    return figure("Plate discipline", "Each gray dot is a hitter. The corners say what kind of hitter sits there." + few,
                  f'<svg viewBox="0 0 680 28" aria-hidden="true">{key}</svg><div class="pair">'
                  + "".join(scatter(*s, sheet["league_discipline"], now, three) for s in SCATTERS) + "</div>")


def gold(share, pale="#EBE4D3"):
    """Pale to full gold: 0 to 1."""
    mix = lambda h: [int(h[n:n+2], 16) for n in (1, 3, 5)]
    return "#" + "".join(f"{round(a + (b - a) * share):02x}" for a, b in zip(mix(pale), mix(GOLD)))


def pitch_spans(sheet):
    """This season, then all three combined, as {group: row}."""
    season = str(sheet["season"])
    rows = {g: {r["span"]: r for r in sheet["pitch_groups"].get(g, [])} for g in GROUPS}
    names = list(dict.fromkeys(s for r in sheet["pitch_groups"]["all"] for s in [r["span"]]))
    return [(s, {g: rows[g].get(s) for g in GROUPS})
            for s in dict.fromkeys([season, names[-1]]) if any(s in rows[g] for g in GROUPS)]


def pitch_type_chart(sheet):
    """A grid of results against each pitch group; the deeper the gold, the better the percentile."""
    stats = {"woba": ("wOBA", rate), "xwoba": ("xwOBA", rate), "ev90": ("EV90", lambda v: f"{v:.1f}"),
             "whiff_pct": ("Whiff%", lambda v: f"{100*v:.1f}%"), "chase_pct": ("Chase%", lambda v: f"{100*v:.1f}%")}
    W, x0, cw, rh, few, said = 680, 92, 196, 44, False, []
    shade = lambda p: gold((p / 99) ** 1.35, "#EFE8D8")
    out = (text(0, 17, "Percentile", color=NAVY)
           + "".join(f'<rect x="{x0+i*22}" y="4" width="22" height="16" fill="{shade(p)}"/>'
                     for i, p in enumerate((1, 15, 30, 45, 60, 75, 90, 99)))
           + text(x0 + 188, 17, "1st to 99th; darker is better", color=NAVY))
    spans = pitch_spans(sheet)
    for n, (span, row) in enumerate(spans):
        y = 44 + n * 312
        out += text(0, y + 18, span, color=NAVY, size=18, weight=700)
        for c, (g, name) in enumerate(GROUPS.items()):
            x, r = x0 + c * cw, row[g]
            out += text(x + 14, y + 13, name, color=NAVY, size=16, weight=700)
            if r:
                # "of pitches" drops out on a phone, where the labels grow
                out += (f'<text x="{x+14}" y="{y+36}" fill="{SUB}" font-size="12">{100*r["stats"]["share_seen"]["value"]:.0f}%'
                        f'<tspan class="wide"> of pitches</tspan> · {r["pa"]} PA</text>')
            for m, (k, (stat, show)) in enumerate(stats.items()):
                yy = y + 46 + m * rh
                v, p = (r["stats"][k]["value"], r["stats"][k]["percentile"]) if r else (None, None)
                few |= v is not None and not p
                out += (f'<rect x="{x}" y="{yy}" width="{cw}" height="{rh}" fill="{shade(p) if p else CREAM}" '
                        f'stroke="{CREAM if p else LINE}" stroke-width="{2 if p else 1}"/>'
                        + text(x + 14, yy + 29, "n/a" if v is None else show(v), color=NAVY, size=20, weight=700)
                        + (text(x + cw - 14, yy + 28, ordinal(p), "end", NAVY, 14, 600) if p else ""))
                if c == 0:
                    out += text(0, yy + 28, stat, color=NAVY, size=15, weight=600)
                said.append(f"{span} {name} {stat} {'n/a' if v is None else show(v)}" + (f", {ordinal(p)} percentile" if p else ""))
        out += f'<line x1="0" x2="{W}" y1="{y+45}" y2="{y+45}" stroke="{NAVY}" stroke-width="2"/>'
    return figure("Results by pitch type", "Percentiles compare him with other hitters on the same pitches."
                  + (" No percentile means too few PA to rank." if few else ""),
                  f'<svg class="plain" viewBox="0 0 {W} {44 + len(spans) * 312 - 44}" role="img" aria-label="{"; ".join(said)}">{out}</svg>')


def location_chart(sheet):
    """Where he sees more or fewer pitches than hitters who bat from his side."""
    bats = sheet["player"]["bats"]
    S, W, said = 38, 680, []
    out, spans = "", pitch_spans(sheet)
    for n, (span, row) in enumerate(spans):
        y = n * 314
        out += (text(0, y + 16, span, color=NAVY, size=18, weight=700)
                + f'<line x1="0" x2="{W}" y1="{y+26}" y2="{y+26}" stroke="{NAVY}" stroke-width="2"/>')
        for c, (g, name) in enumerate(GROUPS.items()):
            x, r = c * 240, row[g]
            out += text(x, y + 47, name, color=NAVY, size=15, weight=700)
            if r:
                share = r["stats"]["share_seen"]
                out += text(x, y + 70, f"{100*share['value']:.0f}% of pitches"
                            + (f" ({ordinal(share['percentile'])})" if share["percentile"] else ""), color=NAVY)
            if not r or not r["more_than_others"]:
                out += (f'<rect x="{x}" y="{y+84}" width="{5*S}" height="{5*S}" fill="none" stroke="{LINE}"/>'
                        + text(x + 2.5 * S, y + 84 + 2.5 * S + 5, "Too few pitches", "middle"))
                continue
            for i, v in enumerate(r["more_than_others"]):
                col, up = divmod(i, 5)
                # From behind the plate, away is on the right for a righty and on the left for a lefty
                left, top = x + (4 - col if bats == "L" else col) * S, y + 84 + (4 - up) * S
                out += (f'<rect x="{left}" y="{top}" width="{S}" height="{S}" fill="{gold(max(0, min(1, v / 5)))}" '
                        f'stroke="{CREAM}" stroke-width="2"/>'
                        + text(left + S / 2, top + 24, f"{v:+.0f}".replace("-", "−") if abs(v) >= .5 else "0", "middle",
                               NAVY if v >= .5 else SUB, 13, 700 if v >= 2 else 400))
            ends = ("Away", "Inside") if bats == "L" else ("Inside", "Away")
            out += (f'<rect x="{x+S}" y="{y+84+S}" width="{3*S}" height="{3*S}" fill="none" stroke="{NAVY}" stroke-width="2.5"/>'
                    + text(x, y + 84 + 5 * S + 17, ends[0], size=12) + text(x + 5 * S, y + 84 + 5 * S + 17, ends[1], "end", size=12))
            low = 100 * r["stats"]["low_away_pct"]["value"]
            said.append(f"{span} {name}: {low:.0f}% low and away off the plate, {100*r['stats']['low_away_pct']['matched_average']:.0f}% for others")
    mix = "facing the same mix of right- and left-handed pitchers."
    who, note = {"R": ("other righties", f"other right-handed hitters {mix} Catcher's view."),
                 "L": ("other lefties", f"other left-handed hitters {mix} Catcher's view.")}.get(
        bats, ("other hitters", f"other hitters {mix} Both of his sides are combined, so away is always on the right."))
    return figure(f"Where he sees more pitches than {who}", f"Percentage points above or below {note}"
                  " Percentiles for share of pitches are against all hitters.",
                  f'<svg class="plain" viewBox="0 0 {W} {len(spans) * 314 - 12}" role="img" aria-label="{"; ".join(said)}">{out}</svg>')


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    folder = Path(sys.argv[1]).resolve()
    sheet = json.loads((folder / "stat-sheet.json").read_text())
    who, season = sheet["player"], sheet["season"]
    words = (folder / "report.md").read_text().lstrip()
    title = words.splitlines()[0]
    if title != f"# {who['name']}: {season} Hitter Profile":
        sys.exit(f"The text and the stats don't match. report.md is titled '{title}', "
                 f"but the stat sheet is for {who['name']}, {season}.")

    if "more_than_others" not in next(iter(sheet["pitch_groups"]["fastball"]), {}):
        sys.exit("This stat sheet is from before the latest charts. Run scripts/stat_sheet.py for him again.")
    intro, report = read_report(words, season)
    charts = {
        "Performance": [playing_time_chart(sheet), production_chart(sheet), contact_chart(sheet),
                        league_chart(sheet), discipline_chart(sheet)],
        "Production by Pitch Type": [pitch_type_chart(sheet), location_chart(sheet)]}
    body = f'<div class="intro">{blocks(intro)}</div>' if intro.strip() else ""
    for name in sections(season):
        inner = with_charts(name, report[name], charts.get(name, []))
        if name.startswith("Strengths"):
            groups = "".join(f"<div>{g}</div>" for g in re.split(r"(?=<h3>)", inner) if g.strip())
            body += f'<section class="traits"><h2>{name}</h2>{groups}</section>'
        else:
            kind = {"Overview": " lead", "Data & Methods": " methods"}.get(name, "")
            body += f'<section class="part{kind}"><h2>{escape(name)}</h2><div>{inner}</div></section>'

    side = {"L": "Left", "R": "Right", "S": "Switch"}
    facts = [("Team", who["team"]), ("Position", who["position"]), ("Age", who["age"]),
             ("Bats", side.get(who["bats"], who["bats"])), ("Plate appearances", sheet["pa"])]
    fonts = "\n".join(
        f"@font-face {{ font-family:Inter; font-weight:{w}; src:url({data_uri(TEMPLATE / 'fonts' / f'Inter-{n}.woff', 'font/woff')}); }}"
        for n, w in (("Regular", 400), ("SemiBold", 600), ("Bold", 700)))
    y, mo, d = sheet["regular_season_through"].split("-")
    months = "January February March April May June July August September October November December".split()
    page = (TEMPLATE / "report.html").read_text()
    checked = passed_check(folder)
    fill = {
        "title": escape(f"{who['name']}: {season} Hitter Profile"), "fonts": fonts,
        "icon": data_uri(TEMPLATE / "icon.png", "image/png"),
        # Comes back if the words or the stats change after the check
        "draft": "" if checked else '<div class="draft"><div class="wrap">Draft. The numbers in this report have not been through the automated check.</div></div>',
        "name": escape(who["name"]), "season": str(season),
        "facts": "".join(f"<div><dt>{k}</dt><dd>{escape(str(v))}</dd></div>" for k, v in facts),
        "body": body,
        "footer": f"<p>Regular season through {months[int(mo)-1]} {int(d)}, {y}.</p>"}
    page = re.sub(r"\{\{(\w+)\}\}", lambda m: fill[m[1]], page)
    out = folder / "report.html"
    out.write_text(page)
    print(f"Page: {out}  ({len(page) // 1024} KB)")
    print("Numbers checked: no draft banner." if checked else "Draft banner on: these numbers haven't passed the check.")


if __name__ == "__main__":
    main()
