"""Step 5: check every number in a hitter's report.md against his stat sheet.

    .venv/bin/python scripts/check_numbers.py reports/trevor-story-2026 --list   # worksheet for the labeler
    .venv/bin/python scripts/check_numbers.py reports/trevor-story-2026          # the check

The number-labeler agent reads the worksheet, never the stat sheet, and says what each
number claims to be. This script looks that claim up. Keeping the two apart is the point:
whoever labels a number can't bend the label until it matches.
"""
import hashlib
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from stat_sheet import CONTEXTS, LABELS, PRODUCTION, ordinal, show  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
RATES = {*PRODUCTION, "babip"}
COUNTS = {"pa": "Plate appearances", "hr": "HR", "hr_pulled_air": "HR pulled in the air", "batted_balls": "Batted balls",
          "pitches": "Pitches seen", "two_strike_pitches": "Pitches seen with two strikes", "swings": "Swings",
          "age": "Age", "wrc_plus": "wRC+", "days_active": "Days active", "days_injured": "Days on the injured list",
          "days_optioned": "Days in the minors on option", "service_days": "Service days"}
SHARES = {"share_of_pa": "Share of his PA against this pitcher hand",
          "regulars_share": "Share of PA against LHP for regulars who bat from his side"}
WORDS = dict(zip("one two three four five six seven eight nine ten eleven twelve".split(), range(1, 13)))

NUMBER = re.compile(r"(?<![\w.])(?:(?<=[\s(])-)?(?:\d{1,3}(?:,\d{3})+|\d+(?:\.\d+)?|\.\d+)(?:st|nd|rd|th)?(?![\w])"
                    r"|\b(?:" + "|".join(WORDS) + r")\b(?=(?: of (?:his|the|those))?(?: \d+)? HR\b)", re.I)
# Names and cutoffs, not claims about him. The season words still matter: a label has to
# carry the season, so a number under the wrong year fails.
NOT_CLAIMS = re.compile(r"\b20\d\d(?:-\d\d)?\b|\b3-year\b|\b(?:300|502)\+? PA(?: mark)?\b|\(502\+ PA\)"
                        r"|\b3 (?:seasons|years|subgroups|pitch types)\b|\b95\+|\bunder 95\b|\b95 MPH\b|\b\d-\d\b", re.I)
# A loose match is allowed only when the sentence itself is loose
HEDGE = re.compile(r"\b(about|around|roughly|near|nearly|close to|closer to|approximately|almost|some|mid)\b", re.I)
BOUND = re.compile(r"\b(or (?:better|worse|lower|higher|more|less|fewer)|at least|at most|more than|less than|fewer than|above|below|"
                   r"over|under|between|range|eclips\w+|past|beyond|top|bottom)\b|\+", re.I)


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


# --- what the stat sheet says ---

def sheet_index(d):
    """{(stat, pitch, hand, span): {"value", "percentile", "average", "league", "rank", "group"}}"""
    season, index = str(d["season"]), {}

    def put(stat, pitch, hand, span, **facts):
        index.setdefault((stat, pitch, hand, str(span)), {}).update({k: v for k, v in facts.items() if v is not None})

    three = f"{d['season'] - 2}-{d['season'] % 100:02d}"
    put("age", "all", "all", season, value=d["player"]["age"])
    put("batted_balls", "all", "all", season, value=d["batted_balls"])
    for section in d["sections"].values():
        for k, s in section.items():
            put(k, "all", "all", season, value=s["value"], percentile=s.get("percentile"))
    for hand, v in (d["by_hand"] or {}).items():
        hand = hand[3:]
        put("share_of_pa", "all", hand, season, value=v["share_of_pa"]["value"])
        league = v.get("league_xwoba_same_batting_side")  # hitters who bat from his side, this season
        if league and league != "n/a":
            put("xwoba", "all", hand, season, league=float(league))
        for span, stats in ((season, v["this_season"]), (three, v["three_seasons"]["stats"])):
            for k, s in stats.items():
                put(k, "all", hand, span, value=s["value"], percentile=s.get("percentile"))
    for source in (d["production_by_hand"], d["trends"]):
        for split, rows in source.items():
            hand = "all" if split == "all" else split[3:]
            for r in rows:
                for k in ("pa", "hr", "hr_pulled_air", "batted_balls"):
                    put(k, "all", hand, r["span"], value=r.get(k))
                for k, s in (r.get("stats") or {k: r[k] for k in ("woba", "xwoba", "ops")}).items():
                    put(k, "all", hand, r["span"], value=s["value"], percentile=s["percentile"])
    for r in d["playing_time"]:
        for hand in ("rhp", "lhp"):
            put("share_of_pa", "all", hand, r["season"], value=r[f"vs_{hand}"] / r["pa"])
        for hand in ("all", "lhp"):  # only ever against lefties, so the hand is easy to leave out
            put("regulars_share", "all", hand, r["season"], value=r["regulars_share_vs_lhp"])
    for pitch, rows in d["pitch_groups"].items():
        for r in rows:
            put("pitches", pitch, "all", r["span"], value=r["pitches"])
            put("two_strike_pitches", pitch, "all", r["span"], value=r["two_strike_pitches"])
            if pitch != "all":
                put("pa", pitch, "all", r["span"], value=r["pa"])
            for k, s in r["stats"].items():
                put(k, pitch, "all", r["span"], value=s["value"], percentile=s["percentile"], average=s.get("matched_average"))
    cuts = [(p, "all", d["fastball_velocity"][c]) for p, c in (("95_plus", "95_plus"), ("under_95", "under_95"))]
    cuts += [(p, h[3:], c) for p, e in d["by_pitch"].items() for h, c in e["by_hand"].items()]
    for pitch, hand, c in cuts:
        put("swings", pitch, hand, season, value=c["swings"])
        for k, s in c["stats"].items():
            if s:
                put(k, pitch, hand, season, value=s["value"], percentile=s.get("percentile"))
    names = {"velo_95_plus": "95_plus", "velo_under_95": "under_95"}
    for context, rows in (d["contexts"] or {}).items():
        for r in rows:
            place = names.get(context, context)
            put("pa", place, "all", r["span"], value=r["pa"])
            put("hr", place, "all", r["span"], value=r["hr"])
            for k, s in r["stats"].items():
                put(k, place, "all", r["span"], value=s["value"], percentile=s["percentile"])
    v = d["value"]
    for r in v["career"]:
        put("wrc_plus", "all", "all", r["season"], value=r["wrc_plus"])
        put("pa", "all", "all", r["season"], value=r["pa"])
    put("wrc_plus", "all", "all", season, value=v.get("wrc_plus"), rank=v.get("rank"), group=v.get("ranked_hitters"))
    for r in (d["service_time"] or {}).get("seasons", []):
        for k in ("days_active", "days_injured", "days_optioned", "service_days"):
            put(k, "all", "all", r["season"], value=r[k])
    return index


# --- the numbers in the report ---

def paragraphs(words):
    """Every line a reader sees that can hold a claim, with its heading. Data & Methods is
    fixed text, so it's compared with the example instead."""
    heading, sub, out = "", "", []
    for line in words.splitlines():
        line = line.strip()
        if line.startswith("#"):
            heading, sub = line.lstrip("# "), ""
        elif m := re.fullmatch(r"\*\*([^*]+?):?\*\*", line):
            sub = m[1]
        elif line and line != "[chart]" and not line.startswith("![[") and not heading.startswith("Data & Methods") and not line.startswith("*Percentiles run"):
            out.append((f"{heading} / {sub}" if sub else heading, line))
    return out


def numbers(words):
    """One entry per number. The id comes from the paragraph with its claimed numbers blanked
    out, so fixing a wrong number keeps its label, and rewording the paragraph asks for new ones."""
    out = []
    for where, text in paragraphs(words):
        skip = [m.span() for m in NOT_CLAIMS.finditer(text)]
        found = [m for m in NUMBER.finditer(text) if not any(a < m.end() and m.start() < b for a, b in skip)]
        blank, last = "", 0
        for m in found:
            blank, last = blank + text[last:m.start()] + "#", m.end()
        key = digest(where + "|" + blank + text[last:])[:6]
        for i, m in enumerate(found, 1):
            # The words around this number, up to the numbers on either side, for the hedge tests
            a = found[i - 2].end() if i > 1 else 0
            b = found[i].start() if i < len(found) else len(text)
            start = max(a, text.rfind(". ", 0, m.start()) + 1)
            stop = text.find(". ", m.end())
            stop = min(b, stop if stop > -1 else b)
            out.append({"id": f"{key}.{i}", "where": where, "text": text, "span": m.span(), "said": m[0],
                        "before": text[start:m.start()], "after": text[m.end():stop],
                        "sentence": text[text.rfind(". ", 0, m.start()) + 1:stop if text.find(". ", m.end()) > -1 else len(text)].strip()})
    return out


def worksheet(d, words, todo):
    """The report with a tag on each number that needs a label, plus the names to use.
    It holds no facts from the stat sheet."""
    index = sheet_index(d)
    stats = {k[0] for k in index}
    names = {**LABELS, **COUNTS, **SHARES}
    need = {n["id"] for n in todo}
    out = [f"# Numbers to label: {d['player']['name']}, {d['season']}", "",
           f"This season is {d['season']}. The 3-year look is {d['season'] - 2}-{d['season'] % 100:02d}.", "",
           "## Stat names", ""]
    out += [f"- `{k}`: {names[k]}" for k in names if k in stats or k == "babip"]
    out += ["", "## Report", ""]
    by_text = {}
    for n in numbers(words):
        by_text.setdefault((n["where"], n["text"]), []).append(n)
    for where, text in paragraphs(words):
        marked, last = "", 0
        for n in by_text.get((where, text), []):
            if n["id"] in need:
                marked += text[last:n["span"][0]] + f"[{n['id']}: {n['said']}]"
                last = n["span"][1]
        out += [f"({where}) {marked}{text[last:]}", ""]
    return "\n".join(out)


# --- comparing the two ---

def said_number(said):
    s = said.lower()
    if s in WORDS:
        return float(WORDS[s]), 0
    s = re.sub(r"(st|nd|rd|th)$", "", s).replace(",", "")
    return float(s), len(s.partition(".")[2])


def scale(stat, kind):
    """What to multiply a sheet value by to get the way it's written in a report."""
    if kind not in ("value", "average", "league") or stat in RATES or stat in COUNTS or stat in ("ev90", "median_la", "sd_la"):
        return 1
    return 100


def spans_of(label, season):
    spans = label.get("span", str(season))
    return [str(s) for s in (spans if isinstance(spans, list) else [spans])]


class Unknown(Exception):
    """The label names something the stat sheet doesn't have, or can't be used."""


def look_up(index, label, season):
    """[(raw, as printed on the sheet, description)], one for each season in the label."""
    stat, kind = label.get("stat"), label.get("kind", "value")
    pitch, hand = label.get("pitch", "all"), label.get("hand", "all")
    out = []
    for span in spans_of(label, season):
        facts = index.get((stat, pitch, hand, span))
        name = " ".join(x for x in (stat, kind if kind != "value" else "", "" if pitch == "all" else pitch,
                                    "" if hand == "all" else f"vs {hand.upper()}", span) if x)
        if facts is None:
            raise Unknown(f"the stat sheet has no {name}")
        if kind not in facts:
            raise Unknown(f"the stat sheet has no {name}" + (": he isn't ranked there" if kind == "percentile" else ""))
        raw = facts[kind] * scale(stat, kind)
        if kind in ("value", "average", "league") and stat not in COUNTS and stat not in SHARES:
            printed = float(re.search(r"-?[\d.]+", show(stat, facts[kind]))[0])
        else:
            printed = round(raw, 0 if stat in COUNTS or kind not in ("value", "average", "league") else 1)
        out.append((raw, printed, name))
    return out


def compare(n, label, index, season):
    """None if the number holds up, otherwise what the sheet says."""
    if "all" in label:  # one number said of several stats: "wOBA and xwOBA both in the 1st percentile"
        if not label["all"]:
            raise Unknown("the label names no stat")
        shared = {k: v for k, v in label.items() if k not in ("id", "all")}  # "above" covers every stat in the list
        return next((w for w in (compare(n, {**shared, **x}, index, season) for x in label["all"]) if w), None)
    said, places = said_number(n["said"])
    if "within" in label:  # "has stayed within 1 MPH of that for three seasons"
        values = [r[1] for r in look_up(index, label["within"], season)]
        gap = max(values) - min(values)
        return None if gap <= said + 1e-6 else f"the seasons are {gap:g} apart"
    is_percentile = bool(re.search(r"\d(st|nd|rd|th)$", n["said"].lower()))
    how = label.get("compare", "is")
    if how not in ("is", "about", "at_least", "at_most"):
        raise Unknown(f"the label uses '{how}', which isn't a comparison")
    near = n["before"][-60:] + " | " + n["after"][:40]
    if how == "about" and not HEDGE.search(near):
        how = "is"
    if how in ("at_least", "at_most") and not BOUND.search(n["sentence"]):
        how = "is"

    if "difference" in label:
        pair = label["difference"]
        if len(pair) != 2:
            raise Unknown("a difference needs two stats")
        (a, pa, na), (b, pb, nb) = (look_up(index, x, season)[0] for x in pair)
        if any(x.get("stat") in RATES and x.get("kind", "value") == "value" for x in pair) and places == 0:
            a, pa, b, pb = (1000 * x for x in (a, pa, b, pb))  # "71 points" of wOBA is .071
        facts = [(abs(a - b), abs(pa - pb), f"{na} minus {nb}")]
    elif label.get("total"):
        if label.get("stat") not in COUNTS or label["stat"] in ("age", "wrc_plus"):
            raise Unknown("only counts such as PA and HR can be added up")
        rows = look_up(index, label, season)
        facts = [(sum(r[0] for r in rows), sum(r[1] for r in rows), " plus ".join(r[2] for r in rows))]
    else:
        facts = look_up(index, label, season)
        if label.get("pick") in ("lowest", "highest"):  # "a range of 66 to 82 over the prior four seasons"
            facts = [(min if label["pick"] == "lowest" else max)(facts)]
            how = "is"
        kind = label.get("kind", "value")
        if is_percentile and kind not in ("percentile", "rank"):
            raise Unknown(f"it's written as a ranking but labeled as a {kind}")
        if not is_percentile and kind == "rank":
            raise Unknown("it's labeled as a rank but isn't written as one")
        if label.get("from_100"):
            facts = [(100 - a, 100 - b, f"100 minus {c}") for a, b, c in facts]

    unit = 10 ** -places
    for raw, printed, name in facts:
        # A writer rounds from the printed sheet, which is itself rounded, so either one counts
        off = min(abs(said - raw), abs(said - printed))
        slack = unit / 2 + 1e-6
        if how == "about":
            middle = 5 if re.search(r"mid-$", n["before"]) else 0
            off = min(abs(said + middle - raw), abs(said + middle - printed))
            slack = 3 if is_percentile else 1.5 * unit
        ok = (off <= slack if how in ("is", "about") else
              max(raw, printed) >= said - slack if how == "at_least" else min(raw, printed) <= said + slack)
        if not ok:
            text = f"{printed:.3f}".removeprefix("0") if abs(printed) < 2 and printed % 1 else f"{printed:g}"
            return f"{name} is {ordinal(int(printed)) if is_percentile else text}"
    return None


def load_labels(path):
    """One JSON label per line. A bad line is reported, not skipped."""
    out = {}
    for i, line in enumerate(path.read_text().splitlines() if path.exists() else [], 1):
        line = line.strip()
        if not line or line.startswith("```"):
            continue
        try:
            row = json.loads(line)
            out[row["id"]] = row
        except (ValueError, KeyError, TypeError):
            sys.exit(f"{path.name} line {i} isn't a label: {line[:100]}")
    return out


def methods(words):
    tail = re.split(r"^#+ *\**Data & Methods\**.*$", words, flags=re.M)
    return [l.strip() for l in tail[1].splitlines() if l.strip()] if len(tail) == 2 else None


def check(d, words, labels, example):
    index, bad, unsure, ok = sheet_index(d), [], [], 0
    for n in numbers(words):
        row = {"id": n["id"], "said": n["said"], "sentence": n["sentence"]}
        label = labels.get(n["id"])
        if not label:
            unsure.append({**row, "why": "no label"})
        elif "unclear" in label:
            unsure.append({**row, "why": label["unclear"]})
        else:
            try:
                wrong = compare(n, label, index, d["season"])
            except Unknown as e:
                unsure.append({**row, "why": str(e)})
            except (KeyError, TypeError, IndexError, AttributeError, ValueError):
                unsure.append({**row, "why": "the label is malformed"})
            else:
                if wrong:
                    bad.append({**row, "sheet": wrong})
                else:
                    ok += 1
    if methods(words) != methods(example):
        bad.append({"id": "methods", "said": "Data & Methods", "sentence": "", "sheet": "different from the example's wording"})
    return {"matched": ok, "wrong": bad, "not_checked": unsure}


def passed_check(folder):
    """For the page: did this exact text pass against this exact stat sheet?"""
    path = folder / "number-check.json"
    if not path.exists():
        return False
    result = json.loads(path.read_text())
    return (result["passed"] is True and result["report"] == digest((folder / "report.md").read_text())
            and result["stat_sheet"] == digest((folder / "stat-sheet.json").read_text()))


def main():
    args = [a for a in sys.argv[1:] if a != "--list"]
    if len(args) != 1:
        sys.exit(__doc__)
    folder = Path(args[0]).resolve()
    words, raw = (folder / "report.md").read_text(), (folder / "stat-sheet.json").read_text()
    d = json.loads(raw)
    saved, new = folder / "labels.jsonl", folder / "labels-new.jsonl"
    every = {n["id"] for n in numbers(words)}
    labels = {k: v for k, v in {**load_labels(saved), **load_labels(new)}.items() if k in every}

    if "--list" in sys.argv:
        todo = [n for n in numbers(words) if n["id"] not in labels]
        (folder / "numbers-to-label.md").write_text(worksheet(d, words, todo))
        print(f"{len(todo)} of {len(every)} numbers need a label: {folder / 'numbers-to-label.md'}")
        return

    result = check(d, words, labels, (ROOT / "context" / "profile-example.md").read_text())
    result = {"passed": not result["wrong"] and not result["not_checked"], "report": digest(words),
              "stat_sheet": digest(raw), **result}
    saved.write_text("".join(json.dumps(v) + "\n" for v in labels.values()))
    new.unlink(missing_ok=True)
    (folder / "number-check.json").write_text(json.dumps(result, indent=1, ensure_ascii=False))
    print(f"{result['matched']} of {len(every)} numbers match the stat sheet.")
    for r in result["wrong"]:
        print(f"\nWRONG  {r['said']}  ({r['id']}): {r['sheet']}\n       {r['sentence']}")
    for r in result["not_checked"]:
        print(f"\nCOULDN'T CHECK  {r['said']}  ({r['id']}): {r['why']}\n       {r['sentence']}")
    sys.exit(0 if result["passed"] else 1)


if __name__ == "__main__":
    main()
