"""Step 1 of the workflow: a hitter's name in, every number the report may use out.

    .venv/bin/python scripts/stat_sheet.py "Trevor Story" [--season 2026] [--id 596115]

Writes reports/<name>-<season>/stat-sheet.json (for the next steps) and
stat-sheet.md (for people). The definitions follow context/metric-definitions.md.
"""
import argparse
import bisect
import difflib
import json
import math
import re
import statistics
import sys
import unicodedata
from datetime import date, timedelta
from pathlib import Path

import psycopg
from psycopg.rows import dict_row

ROOT = Path(__file__).resolve().parents[1]
# Percentile standard (2026-12-19): the groups are about the same size, so a
# percentile means the same thing overall and on each side. Full-season minimums.
GROUP_PA = 300                              # overall
SIDE_PA = {"vs_rhp": 200, "vs_lhp": 100}    # against that side
# Who gets a percentile (2026-12-20). Lower than the group he's compared with, so
# part-time hitters can be ranked without joining the group and moving everyone else.
SHOW_PA = {"all": 200, "vs_rhp": 100, "vs_lhp": 100}
SHOW_PA_3YR = {"all": 400, "vs_rhp": 200, "vs_lhp": 200}
PITCH_PA = 50         # results against a pitch group, in any span
PITCH_RESULTS = {"woba", "xwoba", "ev90", "whiff_pct", "chase_pct"}
REGULAR_PA = 502      # "regulars", for the normal share of PA against lefties
EARLY_PA = 100
GROUP_PITCHES = 200   # under this in a pitch group, use three seasons combined
MIN_SWINGS = 50       # for velocity and by-hand whiff rates
MIN_OUTSIDE = 50      # pitches off the plate, for by-hand chase rates
MIN_BBE = 30          # batted balls, for by-hand and velocity EV90
MAP_PITCHES = 100     # under this, one pitch moves a spot on the location map by over a point
CONTEXT_PA = 30       # PA in a context (such as against 95+ mph) to rank or be ranked there

SWINGS = {"S", "W", "M", "Q", "T", "O", "F", "L", "X", "D", "E"}
WHIFFS = {"S", "W", "M", "Q", "T", "O"}
PITCH_GROUPS = {
    "fastball": {"FF", "SI", "FC", "FA"},
    "breaking": {"SL", "ST", "CU", "KC", "SV", "CS"},
    "offspeed": {"CH", "FS", "FO", "SC"},
}
LOW_IS_GOOD = {"whiff_pct", "chase_pct", "k_pct", "sd_la"}
# High or low describes these; neither is good or bad.
STYLE = {"median_la", "pull_pct", "center_pct", "oppo_pct", "air_pct", "pulled_air_pct", "swing_pct", "iz_swing_pct",
         "first_pitch_swing_pct", "two_strike_pct", "ahead_pct", "share_seen", "in_zone_pct",
         "two_strike_zone_pct", "low_away_pct"}

LABELS = {
    "woba": "wOBA", "xwoba": "xwOBA", "xba": "xBA", "xslg": "xSLG", "xiso": "xISO",
    "iso": "ISO", "ops": "OPS", "avg": "AVG", "slg": "SLG", "ev90": "EV90", "median_la": "Median launch angle",
    "sd_la": "Launch angle spread (SD; 99th = tightest, 1st = widest)", "pull_pct": "Pull%",
    "center_pct": "Center%", "oppo_pct": "Oppo%", "air_pct": "Air%",
    "pulled_air_pct": "Pulled Air%", "swing_pct": "Swing%",
    "first_pitch_swing_pct": "First-pitch swing%", "iz_swing_pct": "IZ-Swing%",
    "chase_pct": "Chase%", "swing_decisions": "IZ-Swing% - Chase%", "whiff_pct": "Whiff%", "k_pct": "K%", "bb_pct": "BB%",
    "two_strike_pct": "PA reaching two strikes", "ahead_pct": "PA reaching 2-0, 3-0 or 3-1",
    "share_seen": "Share of pitches seen", "babip": "BABIP", "in_zone_pct": "In the zone",
    "two_strike_zone_pct": "In the zone with two strikes", "low_away_pct": "Low and away, off the plate",
}
CONTEXTS = {"home": "Home", "road": "Road", "velo_under_95": "Four-seamers and sinkers under 95 mph",
            "velo_95_plus": "Four-seamers and sinkers 95+ mph"}
CONTEXT_STATS = ["woba", "xwoba", "babip", "whiff_pct", "k_pct", "bb_pct", "pull_pct"]
PITCH_STATS = ["share_seen", "woba", "xwoba", "ev90", "whiff_pct", "chase_pct", "in_zone_pct",
               "two_strike_zone_pct", "low_away_pct"]


# Stats for each section (context/report-stats.md)
PRODUCTION = ["woba", "xwoba", "ops", "avg", "xba", "slg", "xslg", "iso", "xiso"]
BATTED = ["ev90", "median_la", "sd_la", "pull_pct", "center_pct", "oppo_pct", "air_pct", "pulled_air_pct"]
DISCIPLINE = ["swing_pct", "first_pitch_swing_pct", "iz_swing_pct", "chase_pct", "swing_decisions", "whiff_pct",
              "two_strike_pct", "ahead_pct", "k_pct", "bb_pct"]


def show(key, v):
    if v is None:
        return "n/a"
    if key in PRODUCTION or key == "babip":
        return re.sub(r"^(-?)0\.", r"\1.", f"{v:.3f}")
    if key == "ev90":
        return f"{v:.1f} mph"
    if key in {"median_la", "sd_la"}:
        return f"{v:.1f}°"
    if key == "swing_decisions":
        return f"{100 * v:.1f} pts"
    return f"{100 * v:.1f}%"


def percentile(value, others, low_is_good=False):
    """Share of the other hitters he beats, kept within 1-99."""
    # Subtracting decimals leaves dust in the last digits, which would break ties
    others = sorted(round(o, 6) for o in others if o is not None)
    if value is None or not others:
        return None
    value = round(value, 6)
    if low_is_good:
        beats = len(others) - bisect.bisect_right(others, value)
    else:
        beats = bisect.bisect_left(others, value)
    return min(99, max(1, round(100 * beats / len(others))))


def season_share(conn, season):
    """How much of a 162-game season teams have played, so minimums shrink in short ones.

    Postponed games keep a blank score even once they're made up, so this counts games
    scheduled through the last one played rather than games with a score."""
    games = conn.execute("""SELECT count(DISTINCT game_pk) n FROM mlb_games
        WHERE season=%s AND game_type='R' AND game_date <= (SELECT max(game_date) FROM mlb_games
            WHERE season=%s AND game_type='R' AND home_score IS NOT NULL)""",
                         (season, season)).fetchone()["n"]
    return min(1, games * 2 / 30 / 162)


def pa_to_rank(split, shares):
    """PA he needs for a percentile in these seasons, given how much of each was played."""
    full = SHOW_PA if len(shares) == 1 else SHOW_PA_3YR
    return round(full[split] * sum(shares) / len(shares))


def stat(key, value, others=None, n=None):
    s = {"label": LABELS[key], "value": None if value is None else round(value, 4),
         "display": show(key, value)}
    if n is not None:
        s["sample"] = n
    if others is not None:
        s["percentile"] = percentile(value, others, key in LOW_IS_GOOD)
        s["percentile_means"] = ("high or low, not good or bad" if key in STYLE
                                 else "99 is best")
    return s


# ---------- finding the hitter ----------

def plain(name):
    return unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower().strip()


def current_team(conn, pid, season, teams):
    """The club he last batted for that season. The season table lists every club he played for."""
    if " / " not in (teams or ""):
        return teams
    row = conn.execute("""
        SELECT p.batting_team FROM pbp p JOIN mlb_games g ON g.game_pk = p.game_pk
        WHERE p."matchup.batter.id" = %s AND g.season = %s AND g.game_type = 'R'
        ORDER BY p.game_date DESC, p."atBatIndex" DESC LIMIT 1""", (pid, season)).fetchone()
    return row["batting_team"] if row else teams


def season_position(listed, statcast, fangraphs):
    """Where he played that season. MLB lists one position per player, which can be out of date.

    FanGraphs lists every position but can lag too, so it's used only when Statcast's
    fielding data, which doesn't cover catchers, backs up one of them. Otherwise MLB's stands.
    """
    if not statcast or not fangraphs:
        return listed
    spots = fangraphs.split("/")
    if statcast in {"LF", "CF", "RF"}:
        spots = [statcast if s == "OF" else s for s in spots]
    return "/".join(spots) if statcast in spots else listed


def positions(conn, pid, season, listed):
    def one(table, column, key):
        row = conn.execute(f"SELECT {column} AS pos FROM {table} WHERE season=%s AND {key}=%s LIMIT 1",
                           (season, pid)).fetchone()
        return row["pos"] if row else None
    statcast, fangraphs = one("fielding_oaa", "pos", "player_id"), one("fangraphs_batting", "position", "mlbamid")
    return {"position": season_position(listed, statcast, fangraphs),
            "position_sources": {"MLB": listed, "Statcast fielding": statcast, "FanGraphs": fangraphs}}


def find_hitter(conn, name, season, pid=None):
    rows = conn.execute(
        "SELECT batter_id, name, teams, pos, age, bats, throws, pa, sprint_speed "
        "FROM batter_season WHERE season=%s AND split='all'", (season,)).fetchall()
    if pid:
        hits = [r for r in rows if r["batter_id"] == pid]
        if not hits:
            sys.exit(f"No hitter with ID {pid} batted in {season}.")
        return hits[0]
    hits = [r for r in rows if plain(r["name"]) == plain(name)]
    if len(hits) == 1:
        return hits[0]
    if hits:
        options = "\n".join(f"  --id {r['batter_id']}  {r['name']}, {r['teams']}, {r['pos']}, "
                            f"{r['pa']} PA" for r in hits)
        sys.exit(f"{len(hits)} hitters named {name} in {season}. Run it again with one of:\n{options}")
    close = difflib.get_close_matches(plain(name), [plain(r["name"]) for r in rows], n=3, cutoff=0.6)
    names = sorted({r["name"] for r in rows if plain(r["name"]) in close})
    hint = f" Did you mean: {', '.join(names)}?" if names else ""
    sys.exit(f"No hitter named {name!r} batted in {season}.{hint}")


# ---------- league-wide counts from pitch data ----------

def league_counts(conn, season):
    """Swings, misses, zone pitches and counts reached for every hitter.

    Most of these aren't in a season table, and rates can't be averaged across
    seasons without the counts behind them. A full season of pitches is too slow for
    one query, so this reads two weeks at a time and saves the totals."""
    last = conn.execute("SELECT max(game_date) d FROM mlb_games WHERE season=%s AND game_type='R'",
                        (season,)).fetchone()["d"]
    path = ROOT / "cache" / f"league-pitches-{season}-{last}.json"
    if path.exists():
        return {int(k): v for k, v in json.loads(path.read_text()).items()}
    print(f"Reading every {season} pitch once for league comparisons...", file=sys.stderr)
    totals, start = {}, date(season, 3, 1)
    while start <= last:
        end = start + timedelta(days=13)
        for r in conn.execute("""
            WITH p AS (
              SELECT p.game_pk, p."atBatIndex" ab, p."matchup.batter.id" b, p."pitchNumber"::int pn,
                     p."details.call.code" = ANY(%s) sw, p."details.call.code" = ANY(%s) wh,
                     -- the same zone rule as in_zone() below
                     CASE WHEN p."pitchData.coordinates.pX" IS NOT NULL AND p."pitchData.coordinates.pZ" IS NOT NULL
                            AND p."pitchData.strikeZoneTop" IS NOT NULL AND p."pitchData.strikeZoneBottom" IS NOT NULL
                       THEN abs(p."pitchData.coordinates.pX"::float) <= 8.5/12 + 1.45/12
                        AND p."pitchData.coordinates.pZ"::float BETWEEN p."pitchData.strikeZoneBottom"::float - 1.45/12
                                                                    AND p."pitchData.strikeZoneTop"::float + 1.45/12
                       ELSE p."pitchData.zone"::int <= 9 END inz,
                     p."count.balls.start"::int bl, p."count.strikes.start"::int st
              FROM pbp p JOIN mlb_games g ON g.game_pk = p.game_pk
              WHERE p.game_date BETWEEN %s AND %s AND p."isPitch" = true AND g.game_type = 'R'),
            a AS (
              SELECT b, count(*) n, count(*) FILTER (WHERE sw) sw, count(*) FILTER (WHERE wh) wh,
                     count(*) FILTER (WHERE inz) zone, count(*) FILTER (WHERE inz AND sw) zone_sw,
                     count(*) FILTER (WHERE NOT inz) off, count(*) FILTER (WHERE NOT inz AND sw) chases, bool_or(pn = 1 AND sw) fp,
                     bool_or(st >= 2) k2, bool_or((bl, st) IN ((2,0),(3,0),(3,1))) ahead
              FROM p GROUP BY b, game_pk, ab)
            SELECT b, sum(n)::int pitches, sum(sw)::int swings, sum(wh)::int whiffs, sum(zone)::int zone,
                   sum(zone_sw)::int zone_swings, sum(off)::int off_plate, sum(chases)::int chases, count(*) pas,
                   count(*) FILTER (WHERE fp) fp, count(*) FILTER (WHERE k2) k2,
                   count(*) FILTER (WHERE ahead) ahead
            FROM a GROUP BY b""", (sorted(SWINGS), sorted(WHIFFS), str(start), str(end))):
            t = totals.setdefault(r.pop("b"), dict.fromkeys(r, 0))
            for k, v in r.items():
                t[k] += v
        start = end + timedelta(days=1)
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(totals))
    return totals


def count_rates(t):
    share = lambda part, whole: t[part] / t[whole] if t[whole] else None
    iz, chase = share("zone_swings", "zone"), share("chases", "off_plate")
    return {"iz_swing_pct": iz, "chase_pct": chase, "swing_decisions": None if None in (iz, chase) else iz - chase,
            "whiff_pct": share("whiffs", "swings"), "swing_pct": t["swings"] / t["pitches"], "first_pitch_swing_pct": t["fp"] / t["pas"],
            "two_strike_pct": t["k2"] / t["pas"], "ahead_pct": t["ahead"] / t["pas"]}


def league_balls(conn, season):
    """Every hitter's batted balls in one season: exit speeds, launch angles, and counts
    by direction and height. The season tables can't give three-year EV90 or launch
    angle spread, because those can't be averaged across seasons. Saved between runs.

    The rules match build_batter_season.sql: pulled means more than 16 degrees to the
    pull side, and bunts count for direction and height but not for speed or angle."""
    last = conn.execute("""SELECT max(game_date) d FROM mlb_games WHERE season=%s AND game_type='R'
                           AND home_score IS NOT NULL""", (season,)).fetchone()["d"]
    path = ROOT / "cache" / f"league-balls-{season}-{last}.json"
    if path.exists():
        return {int(k): v for k, v in json.loads(path.read_text()).items()}
    print(f"Reading every {season} batted ball once for league comparisons...", file=sys.stderr)
    totals, start = {}, date(season, 3, 1)
    while start <= last:
        end = start + timedelta(days=27)
        for r in conn.execute("""
            WITH b AS (
              SELECT p."matchup.batter.id" b, p."hitData.launchSpeed"::float ev, p."hitData.launchAngle"::float la,
                     p."hitData.trajectory" traj, p."result.eventType" = 'home_run' hr,
                     degrees(atan2(p."hitData.coordinates.coordX"::float - 125.42,
                                   198.27 - p."hitData.coordinates.coordY"::float))
                       * CASE p."matchup.batSide.code" WHEN 'R' THEN -1 ELSE 1 END pull
              FROM pbp p JOIN mlb_games g ON g.game_pk = p.game_pk
              WHERE p.game_date BETWEEN %s AND %s AND g.game_type = 'R' AND g.season = %s
                AND p."isPitch" = true AND p."details.isInPlay" = true),
            c AS (SELECT *, traj NOT LIKE 'bunt%%' swung, ev IS NOT NULL AND pull IS NOT NULL dir,
                         traj NOT IN ('ground_ball', 'bunt_grounder') air FROM b)
            SELECT b, coalesce(array_agg(ev) FILTER (WHERE swung AND ev IS NOT NULL), '{}') ev,
                   coalesce(array_agg(la) FILTER (WHERE swung AND la IS NOT NULL), '{}') la,
                   count(ev) bbe, count(*) FILTER (WHERE dir) dir, count(*) FILTER (WHERE dir AND pull > 16) pulled,
                   count(*) FILTER (WHERE dir AND pull < -16) oppo, count(traj) heights,
                   count(*) FILTER (WHERE air) air, count(*) FILTER (WHERE dir AND pull > 16 AND air) pulled_air,
                   count(*) FILTER (WHERE hr AND dir AND pull > 16 AND air) hr_pulled_air
            FROM c GROUP BY b""", (str(start), str(end), season)):
            add_counts(totals, r.pop("b"), r)
        start = end + timedelta(days=1)
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(totals))
    return totals


def add_counts(totals, batter, r):
    t = totals.setdefault(batter, {k: [] if isinstance(v, list) else 0 for k, v in r.items()})
    for k, v in r.items():
        t[k] = t[k] + v


def ball_rates(t):
    share = lambda part, whole: t[part] / t[whole] if t[whole] else None
    pull, oppo = share("pulled", "dir"), share("oppo", "dir")
    return {"ev90": quantile(t["ev"], 0.9), "median_la": quantile(t["la"], 0.5),
            "sd_la": statistics.stdev(t["la"]) if len(t["la"]) > 1 else None,
            "pull_pct": pull, "center_pct": None if pull is None else 1 - pull - oppo, "oppo_pct": oppo,
            "air_pct": share("air", "heights"), "pulled_air_pct": share("pulled_air", "dir")}


def league_pitched(conn, season):
    """How every hitter is pitched and what he does with it, by pitch group and the side he
    bats from: pitches seen, where they go, swings, misses and exit speeds. Saved between runs.

    count.strikes.start holds the count AFTER a pitch, so the count before it is the one
    after the previous pitch."""
    last = conn.execute("SELECT max(game_date) d FROM mlb_games WHERE season=%s AND game_type='R'",
                        (season,)).fetchone()["d"]
    path = ROOT / "cache" / f"league-pitched-hands-{season}-{last}.json"
    if not path.exists():
        print(f"Reading every {season} pitch once for how hitters are pitched...", file=sys.stderr)
        group_of = " ".join(f"WHEN p.\"details.type.code\" IN ({','.join(repr(t) for t in sorted(types))}) THEN '{g}'"
                            for g, types in PITCH_GROUPS.items())
        # opp_ counts only pitches from an opposite-handed pitcher
        spots = ",\n".join(f"count(*) FILTER (WHERE located AND spot = {i})::int spot_{i},\n"
                           f"count(*) FILTER (WHERE located AND opp AND spot = {i})::int opp_spot_{i}" for i in range(25))
        totals, start = {}, date(season, 3, 1)
        while start <= last:
            end = start + timedelta(days=13)
            for r in conn.execute(f"""
                WITH p AS (
                  SELECT p."matchup.batter.id" b, p."matchup.batSide.code" side,
                         p."matchup.batSide.code" <> p."matchup.pitchHand.code" opp, CASE {group_of} ELSE 'other' END g,
                         p."details.call.code" = ANY(%s) sw, p."details.call.code" = ANY(%s) wh,
                         lag(p."count.strikes.start"::int) OVER w >= 2 k2,
                         p."pitchData.coordinates.pX"::float * CASE p."matchup.batSide.code" WHEN 'R' THEN 1 ELSE -1 END away,
                         p."pitchData.coordinates.pZ"::float z, p."pitchData.strikeZoneTop"::float top,
                         p."pitchData.strikeZoneBottom"::float bot, p."pitchData.zone"::int api_zone,
                         CASE WHEN p."details.isInPlay" AND p."hitData.trajectory" NOT LIKE 'bunt%%'
                              THEN p."hitData.launchSpeed"::float END ev
                  FROM pbp p JOIN mlb_games g ON g.game_pk = p.game_pk
                  WHERE p.game_date BETWEEN %s AND %s AND p."isPitch" = true AND g.game_type = 'R'
                  WINDOW w AS (PARTITION BY p.game_pk, p."atBatIndex" ORDER BY p."pitchNumber"::int, p."index"::int)),
                q AS (
                  SELECT *, away IS NOT NULL AND z IS NOT NULL AND top > bot located,
                         -- the same zone rule as in_zone() below
                         CASE WHEN away IS NOT NULL AND z IS NOT NULL AND top IS NOT NULL AND bot IS NOT NULL
                              THEN abs(away) <= 8.5/12 + 1.45/12 AND z BETWEEN bot - 1.45/12 AND top + 1.45/12
                              ELSE api_zone <= 9 END inz,
                         -- five columns (inside to away) by five rows (low to high); the middle 3x3 is the zone
                         5 * width_bucket(away / (17.0/24), ARRAY[-1, -1.0/3, 1.0/3, 1]::float[])
                           + width_bucket((z - bot) / nullif(top - bot, 0), ARRAY[0, 1.0/3, 2.0/3, 1]::float[]) spot
                  FROM p)
                SELECT b, side, g, count(*)::int pitches, count(*) FILTER (WHERE inz)::int zone,
                       count(*) FILTER (WHERE NOT inz)::int off_plate, count(*) FILTER (WHERE NOT inz AND sw)::int chases,
                       count(*) FILTER (WHERE sw)::int swings, count(*) FILTER (WHERE wh)::int whiffs,
                       count(*) FILTER (WHERE k2)::int k2, count(*) FILTER (WHERE k2 AND inz)::int k2_zone,
                       count(*) FILTER (WHERE located)::int located,
                       -- past the outside edge, and in the bottom third of the zone or lower
                       count(*) FILTER (WHERE located AND away >= 17.0/24 AND z < bot + (top - bot) / 3)::int low_away,
                       count(*) FILTER (WHERE located AND opp)::int opp_located,
                       count(*) FILTER (WHERE located AND opp AND away >= 17.0/24 AND z < bot + (top - bot) / 3)::int opp_low_away,
                       {spots},
                       coalesce(array_agg(ev) FILTER (WHERE ev IS NOT NULL), '{{}}') ev
                FROM q GROUP BY b, side, g""", (sorted(SWINGS), sorted(WHIFFS), str(start), str(end))):
                add_counts(totals, f"{r.pop('b')}|{r.pop('side')}|{r.pop('g')}", r)
            start = end + timedelta(days=1)
        path.parent.mkdir(exist_ok=True)
        path.write_text(json.dumps(totals))
    out = {}
    for k, v in json.loads(path.read_text()).items():
        b, side, g = k.split("|")
        out.setdefault(int(b), {})[side, g] = v
    return out


def location_baseline(pooled, league, b, g):
    """Where hitters who bat from his side see this pitch group, in his own mix of pitcher hands.
    That mix matters: breaking balls go low and away about 31% of the time to same-handed
    hitters and 5% to opposite-handed ones. Returns the share in each spot, and low and away."""
    mine, spots, low = 0, [0] * 25, 0
    for side in "LR":
        me = pooled[b].get((side, g))
        if not me:
            continue
        rest = {k: v - me[k] for k, v in league[side, g].items()}
        for hand in ("opp", "same"):
            pick = lambda t, k: t["opp_" + k] if hand == "opp" else t[k] - t["opp_" + k]
            n, seen = pick(me, "located"), pick(rest, "located")
            if n and seen:
                mine += n
                low += n * pick(rest, "low_away") / seen
                spots = [u + n * pick(rest, f"spot_{i}") / seen for i, u in enumerate(spots)]
    return ([u / mine for u in spots], low / mine) if mine else (None, None)


def pitched_rates(total, group):
    """One hitter's rates against one pitch group, or against everything (group=None)."""
    t = {}
    for (side, g), v in total.items():
        if group in (None, g):
            add_counts(t, "t", v)
    if not t:
        return {}, None
    t = t["t"]
    share = lambda part, whole: t[part] / t[whole] if t[whole] else None
    seen = sum(v["pitches"] for v in total.values())
    return {"share_seen": t["pitches"] / seen, "whiff_pct": share("whiffs", "swings"),
            "chase_pct": share("chases", "off_plate"), "in_zone_pct": share("zone", "pitches"),
            "two_strike_zone_pct": share("k2_zone", "k2"), "low_away_pct": share("low_away", "located"),
            "ev90": quantile(t["ev"], 0.9)}, t


def context_rows(conn, seasons):
    """Home/road and fastball velocity, from the nightly build. None until that table exists."""
    if not conn.execute("SELECT to_regclass('main.batter_context_season') AS t").fetchone()["t"]:
        return None
    return conn.execute("""SELECT season, batter_id, context, pa, ab, h, hr, sf, so, bb, woba_num::float woba_num,
        woba_den::float woba_den, x_woba_num::float x_woba_num, swings, whiffs, dir_n, pulled
        FROM batter_context_season WHERE season = ANY(%s)""", (seasons,)).fetchall()


def context_rates(rows):
    total = lambda k: float(sum(r[k] or 0 for r in rows))
    div = lambda a, b: a / b if b else None
    return {"woba": div(total("woba_num"), total("woba_den")), "xwoba": div(total("x_woba_num"), total("woba_den")),
            "babip": div(total("h") - total("hr"), total("ab") - total("so") - total("hr") + total("sf")),
            "whiff_pct": div(total("whiffs"), total("swings")), "k_pct": div(total("so"), total("pa")),
            "bb_pct": div(total("bb"), total("pa")), "pull_pct": div(total("pulled"), total("dir_n"))}


def extras(conn, pid, bats, season):
    """What the piece needs beyond the season tables: wRC+ history, home/road, fastball
    velocity, and each pitch group with how he's pitched. Every season plus all three combined."""
    seasons = [season - 2, season - 1, season]
    shares = {s: season_share(conn, s) for s in seasons}
    need = {s: round(GROUP_PA * shares[s]) for s in seasons}
    table = conn.execute("SELECT season, batter_id, pa, bats FROM batter_season WHERE split='all' AND season = ANY(%s)",
                         (seasons,)).fetchall()
    pa = {(r["season"], r["batter_id"]): r["pa"] for r in table}
    sides = {r["batter_id"]: r["bats"] for r in sorted(table, key=lambda r: r["season"])}
    spans = [(str(s), [s]) for s in seasons if (s, pid) in pa]
    if len(spans) > 1:
        spans.append((f"{seasons[0]}-{season % 100:02d}", seasons))

    fg = conn.execute("SELECT season, mlbamid, team, pa::int pa, wrc_plus::float w FROM fangraphs_batting").fetchall()
    career = sorted(({"season": r["season"], "team": r["team"], "pa": r["pa"], "wrc_plus": None if r["w"] is None else round(r["w"], 1)}
                     for r in fg if r["mlbamid"] == pid and r["season"] <= season), key=lambda r: r["season"])
    now = next((r for r in career if r["season"] == season), None)
    field = [r["w"] for r in fg if r["season"] == season and r["pa"] >= need[season] and r["w"] is not None]
    mine = next((r["w"] for r in fg if r["mlbamid"] == pid and r["season"] == season), None)
    value = {"source": "FanGraphs", "career": career}
    if now and mine is not None:
        value["wrc_plus"] = round(mine)
        if now["pa"] >= need[season]:
            value.update(rank=1 + sum(w > mine for w in field), ranked_hitters=len(field), minimum_pa=need[season])

    context_table = context_rows(conn, seasons)
    contexts = None if context_table is None else {}
    by_hitter = {}
    for r in context_table or []:
        by_hitter.setdefault((r["batter_id"], r["context"]), {})[r["season"]] = r
    pitched = {s: league_pitched(conn, s) for s in seasons}
    results = {}
    for r in conn.execute("""SELECT season, batter_id, pitch_group g, pa, woba::float woba, xwoba::float xwoba
                             FROM batter_pitch_group_season WHERE season = ANY(%s)""", (seasons,)):
        results.setdefault((r["batter_id"], r["g"]), {})[r["season"]] = r
    groups = {}
    for label, years in spans:
        floor = sum(need[s] for s in years)
        enough = sum(pa.get((s, pid), 0) for s in years) >= pa_to_rank("all", [shares[s] for s in years])
        peers = [b for b in {b for _, b in pa} if b != pid and sum(pa.get((s, b), 0) for s in years) >= floor]
        ranked = lambda k, v, others: {"value": v, "percentile": percentile(v, others, k in LOW_IS_GOOD) if enough else None}

        if contexts is not None:
            for c in CONTEXTS:
                pick = lambda b: [r for s, r in by_hitter.get((b, c), {}).items() if s in years]
                his = pick(pid)
                n = sum(r["pa"] for r in his)
                if not n:
                    continue
                theirs = [context_rates(x) for x in map(pick, peers) if sum(r["pa"] for r in x) >= CONTEXT_PA]
                rates = context_rates(his)
                contexts.setdefault(c, []).append({
                    "span": label, "pa": n, "hr": sum(r["hr"] or 0 for r in his), "compared_with": len(theirs),
                    "stats": {k: ranked(k, v, [t[k] for t in theirs]) if n >= CONTEXT_PA else {"value": v, "percentile": None}
                              for k, v in rates.items()}})

        pooled = {}
        for s in years:
            for b, cells in pitched[s].items():
                for cell_key, v in cells.items():
                    add_counts(pooled.setdefault(b, {}), cell_key, v)
        league = {}  # every hitter's location counts together, by side and pitch group
        for cells in pooled.values():
            for cell_key, v in cells.items():
                add_counts(league, cell_key, {k: n for k, n in v.items() if k in ("located", "low_away")
                                              or k.startswith(("spot_", "opp_"))})
        for g in (None, *PITCH_GROUPS):
            def rates_for(b):
                out, t = pitched_rates(pooled.get(b, {}), g)
                rows = [r for s, r in results.get((b, g), {}).items() if s in years]
                if g:
                    out.update({k: weighted(rows, k, "pa") for k in ("woba", "xwoba")})
                return out, t, sum(r["pa"] for r in rows)
            his, t, n = rates_for(pid)
            if not t:
                continue
            everyone = {b: rates_for(b)[0] for b in peers}
            # Results need enough PA on the pitch; how often and where he sees it doesn't
            results_ok = not g or n >= PITCH_PA
            stats = {k: ranked(k, his.get(k), [everyone[b].get(k) for b in peers])
                     if results_ok or k not in PITCH_RESULTS else {"value": his.get(k), "percentile": None}
                     for k in (PITCH_STATS if g else ["in_zone_pct", "two_strike_zone_pct"])}
            if g:
                # Low and away is ranked on how far each hitter sits from his own matched average
                spots, low = location_baseline(pooled, league, pid, g)
                over = lambda b, v: None if None in (v, e := location_baseline(pooled, league, b, g)[1]) else v - e
                gap = over(pid, his["low_away_pct"])
                stats["low_away_pct"] = {"value": his["low_away_pct"], "matched_average": low, "percentile": ranked(
                    "low_away_pct", gap, [over(b, everyone[b].get("low_away_pct")) for b in peers if pooled.get(b)])["percentile"]}
                # points above or below them in each spot: the location map
                where = ([100 * (t[f"spot_{i}"] / t["located"] - u) for i, u in enumerate(spots)]
                         if spots and t["located"] >= MAP_PITCHES else None)
            groups.setdefault(g or "all", []).append({**({"more_than_others": where} if g else {}), "span": label, "pitches": t["pitches"], "pa": n,
                                                      "two_strike_pitches": t["k2"], "compared_with": len(peers), "stats": stats})
    return {"value": value, "contexts": contexts, "pitch_groups": groups}


# ---------- one hitter's pitches ----------

def in_zone(r):
    """Any part of the ball touching the zone counts, as in the season tables and on
    Savant. MLB's own zone number is stricter and runs chase rates high."""
    ball = 1.45 / 12
    if None not in (r["px"], r["pz"], r["top"], r["bottom"]):
        return abs(r["px"]) <= 8.5 / 12 + ball and r["bottom"] - ball <= r["pz"] <= r["top"] + ball
    return None if r["api_zone"] is None else r["api_zone"] <= 9


def his_pitches(conn, pid, seasons):
    rows = conn.execute("""
        SELECT g.season, p."matchup.pitchHand.code" hand, p."details.type.code" type,
               p."details.call.code" call, p."pitchData.zone"::int api_zone,
               p."pitchData.coordinates.pX"::float px, p."pitchData.coordinates.pZ"::float pz,
               p."pitchData.strikeZoneTop"::float top, p."pitchData.strikeZoneBottom"::float bottom,
               p."pitchData.startSpeed"::float velo, p."details.isInPlay" in_play,
               p."hitData.launchSpeed"::float ev, p."hitData.launchAngle"::float la,
               p."hitData.trajectory" traj
        FROM pbp p JOIN mlb_games g ON g.game_pk = p.game_pk
        WHERE p."matchup.batter.id" = %s AND p."isPitch" = true
          AND g.season = ANY(%s) AND g.game_type = 'R'""", (pid, seasons)).fetchall()
    for r in rows:
        r["group"] = next((g for g, types in PITCH_GROUPS.items() if r["type"] in types), "other")
        r["in_zone"] = in_zone(r)
    return rows


def quantile(values, q):
    """Matches Postgres percentile_cont, which the season tables use."""
    if not values:
        return None
    v = sorted(values)
    i = q * (len(v) - 1)
    lo = int(i)
    hi = min(lo + 1, len(v) - 1)
    return v[lo] + (v[hi] - v[lo]) * (i - lo)


def pitch_rates(rows):
    """Rates from raw pitches, with the counts behind each one."""
    swings = [r for r in rows if r["call"] in SWINGS]
    inside = [r for r in rows if r["in_zone"]]
    outside = [r for r in rows if r["in_zone"] is False]
    balls = [r for r in rows if r["in_play"] and not (r["traj"] or "").startswith("bunt")]
    ev = [r["ev"] for r in balls if r["ev"] is not None]
    la = [r["la"] for r in balls if r["la"] is not None]
    rate = lambda part, whole: len(part) / len(whole) if whole else None
    return {
        "n": {"pitches": len(rows), "swings": len(swings), "outside": len(outside), "bbe": len(ev)},
        "whiff_pct": rate([r for r in swings if r["call"] in WHIFFS], swings),
        "iz_swing_pct": rate([r for r in inside if r["call"] in SWINGS], inside),
        "chase_pct": rate([r for r in outside if r["call"] in SWINGS], outside),
        "ev90": quantile(ev, 0.9),
        "median_la": quantile(la, 0.5),
        "sd_la": statistics.stdev(la) if len(la) > 1 else None,
    }


def weighted(rows, key, weight):
    pairs = [(r[key], r[weight]) for r in rows if r[key] is not None and r[weight]]
    total = sum(w for _, w in pairs)
    return sum(v * w for v, w in pairs) / total if total else None


def tier(pa):
    return "reliable" if pa >= EARLY_PA else "early read"


# ---------- the sheet ----------

def build(conn, who, season):
    pid = who["batter_id"]
    seasons = [season - 2, season - 1, season]
    table = [{k: float(v) if k not in {"season", "batter_id", "split", "bats", "pa", "ab", "bbe"}
              and v is not None else v for k, v in r.items()}
             for r in conn.execute("""
        SELECT season, batter_id, split, bats, pa, ab, bbe, woba, xwoba, xba, xslg,
               xslg - xba AS xiso, (singles + 2*doubles + 3*triples + 4*hr - h)::float / nullif(ab, 0) AS iso, ev90, median_la, sd_la, pull_pct,
               oppo_pct, 1 - gb_pct AS air_pct, pulled_fb_pct AS pulled_air_pct, z_swing_pct AS iz_swing_pct, chase_pct,
               z_swing_pct - chase_pct AS swing_decisions, whiff_pct,
               so::float / nullif(pa, 0) AS k_pct, bb::float / nullif(pa, 0) AS bb_pct
        FROM batter_season WHERE season = ANY(%s)""", (seasons,))]
    his = {(r["season"], r["split"]): r for r in table if r["batter_id"] == pid}
    now = [r for r in table if r["season"] == season]
    me = his[(season, "all")]
    share = season_share(conn, season)
    group_pa = round(GROUP_PA * share)
    ranked = me["pa"] >= pa_to_rank("all", [share])

    group = [r for r in now if r["split"] == "all" and r["pa"] >= group_pa and r["batter_id"] != pid]
    group_ids = {r["batter_id"] for r in group}
    against = lambda rows, key: [r[key] for r in rows] if ranked else None

    counts = {s: league_counts(conn, s) for s in seasons}
    rates = {b: count_rates(t) for b, t in counts[season].items()}
    pitches = his_pitches(conn, pid, seasons)
    this_year = [r for r in pitches if r["season"] == season]

    season_keys = {
        "role": ["xwoba", "woba"],
        "production": ["xba", "xslg", "xiso", "iso"],
        "discipline": ["k_pct", "bb_pct"],
    }
    sections = {name: {k: stat(k, me[k], against(group, k)) for k in keys}
                for name, keys in season_keys.items()}
    # From every ball rather than the season table's rounded numbers, as in the chart
    balls = {s: league_balls(conn, s) for s in seasons}
    batted = {b: ball_rates(t) for b, t in balls[season].items() if b in group_ids or b == pid}
    nothing = dict.fromkeys(BATTED)
    sections["batted_ball"] = {k: stat(k, batted.get(pid, nothing)[k], [batted.get(b, nothing)[k] for b in group_ids]
                                       if ranked else None) for k in BATTED}
    for k, v in rates[pid].items():
        others = [rates[b][k] for b in group_ids if b in rates] if ranked else None
        sections["discipline"][k] = stat(k, v, others)
    sections["discipline"] = {k: sections["discipline"][k] for k in DISCIPLINE}

    gap = round(me["woba"], 3) - round(me["xwoba"], 3)
    sections["role"]["woba_minus_xwoba"] = {
        "label": "wOBA minus xwOBA", "value": round(gap, 3), "display": f"{1000 * gap:+.0f} points"}

    # --- by pitcher hand ---
    by_hand = {}
    for split, hand in (("vs_lhp", "L"), ("vs_rhp", "R")):
        row = his.get((season, split))
        past = [his[(s, split)] for s in seasons if (s, split) in his]
        pa3 = sum(r["pa"] for r in past)
        if not pa3:
            continue
        raw3 = pitch_rates([r for r in pitches if r["hand"] == hand])
        combined = {k: weighted(past, k, "pa") for k in ("xwoba", "woba")}
        xba3, xslg3 = weighted(past, "xba", "ab"), weighted(past, "xslg", "ab")
        combined["xiso"] = None if xba3 is None else xslg3 - xba3
        combined["pulled_air_pct"] = weighted(past, "pulled_air_pct", "bbe")
        combined.update({k: raw3[k] for k in ("ev90", "median_la", "iz_swing_pct", "chase_pct", "whiff_pct")})
        order = ["xwoba", "woba", "xiso", "ev90", "median_la", "pulled_air_pct",
                 "iz_swing_pct", "chase_pct", "whiff_pct"]
        pa = row["pa"] if row else 0
        side_pa = round(SIDE_PA[split] * share)
        peers = [r for r in now if r["split"] == split and r["pa"] >= side_pa and r["batter_id"] != pid]
        same_side = [r for r in now if r["split"] == split and r["bats"] == me["bats"] and r["pa"]]
        by_hand[split] = {
            "pa": pa, "sample": tier(pa),
            "share_of_pa": {"value": round(pa / me["pa"], 4), "display": f"{100 * pa / me['pa']:.1f}%"},
            "compared_with": f"{len(peers)} other hitters with {side_pa}+ PA on that side",
            "this_season": {k: stat(k, row[k], [p[k] for p in peers] if pa >= pa_to_rank(split, [share]) else None)
                            for k in order} if row else {},
            "three_seasons": {"pa": pa3, "sample": tier(pa3),
                              "stats": {k: stat(k, combined[k]) for k in order}},
            "league_xwoba_same_batting_side": show("xwoba", weighted(same_side, "xwoba", "pa")),
        }
    regulars = {r["batter_id"] for r in now
                if r["split"] == "all" and r["bats"] == me["bats"] and r["pa"] >= REGULAR_PA}
    reg_pa = sum(r["pa"] for r in now if r["split"] == "all" and r["batter_id"] in regulars)
    reg_l = sum(r["pa"] for r in now if r["split"] == "vs_lhp" and r["batter_id"] in regulars)

    # --- by pitch type ---
    ptable = conn.execute("""
        SELECT season, batter_id, pitch_group, pitches, pa, pitch_share::float share_seen,
               xwoba::float xwoba, whiff_pct::float whiff_pct, chase_pct::float chase_pct,
               z_swing_pct::float iz_swing_pct, ev90::float ev90
        FROM batter_pitch_group_season WHERE season = ANY(%s)""", (seasons,)).fetchall()
    by_pitch = {}
    for g in PITCH_GROUPS:
        mine = {r["season"]: r for r in ptable if r["batter_id"] == pid and r["pitch_group"] == g}
        row = mine.get(season)
        n = row["pitches"] if row else 0
        keys = ["share_seen", "xwoba", "whiff_pct", "chase_pct", "iz_swing_pct", "ev90"]
        peers = [r for r in ptable if r["season"] == season and r["pitch_group"] == g
                 and r["batter_id"] in group_ids]
        entry = {"pitches": n, "pa": row["pa"] if row else 0}
        if n >= GROUP_PITCHES:
            entry["seasons_used"] = str(season)
            entry["stats"] = {k: stat(k, row[k], against(peers, k) if k == "share_seen" or row["pa"] >= PITCH_PA else None) for k in keys}
        else:
            raw = pitch_rates([r for r in pitches if r["group"] == g])
            raw["xwoba"] = weighted(list(mine.values()), "xwoba", "pa")
            raw["share_seen"] = raw["n"]["pitches"] / len(pitches)
            years = sorted({r["season"] for r in pitches})
            span = f"{years[0]}-{season} combined" if len(years) > 1 else f"{season} only"
            entry["seasons_used"] = f"{span} (under {GROUP_PITCHES} pitches in {season})"
            entry["combined_pitches"] = raw["n"]["pitches"]
            entry["combined_pa"] = sum(r["pa"] for r in mine.values())
            if raw["n"]["pitches"] >= GROUP_PITCHES:
                entry["stats"] = {k: stat(k, raw[k]) for k in keys}
            else:
                entry["stats"] = {}
                entry["note"] = "Too few pitches, even with every available season"
        entry["by_hand"] = {f"vs_{h.lower()}hp": finer([r for r in this_year if r["group"] == g and r["hand"] == h])
                            for h in "LR"}
        by_pitch[g] = entry
    heaters = [r for r in this_year if r["type"] in {"FF", "SI"} and r["velo"]]
    velocity = {"95_plus": finer([r for r in heaters if r["velo"] >= 95]),
                "under_95": finer([r for r in heaters if r["velo"] < 95])}

    last = conn.execute("SELECT max(game_date) d FROM mlb_games WHERE season=%s AND game_type='R'",
                        (season,)).fetchone()["d"]
    service = service_time(conn, pid, season)
    return {
        "player": {"id": pid, "name": who["name"], "team": current_team(conn, pid, season, who["teams"]), "teams": who["teams"],
                   **positions(conn, pid, season, who["pos"]),
                   "age": who["age"], "bats": who["bats"], "throws": who["throws"],
                   "sprint_speed": None if who["sprint_speed"] is None else float(who["sprint_speed"])},
        "season": season, "regular_season_through": str(last),
        "pa": me["pa"], "batted_balls": me["bbe"], "sample": tier(me["pa"]),
        "compared_with": f"{len(group)} other hitters with {group_pa}+ PA in {season}",
        "sections": sections,
        "by_hand": by_hand,
        "regulars_share_vs_lhp": {"display": f"{100 * reg_l / reg_pa:.1f}%",
                                  "who": f"{len(regulars)} hitters batting {me['bats']} with {REGULAR_PA}+ PA"},
        "by_pitch": by_pitch, "fastball_velocity": velocity,
        "service_time": service,
        "career": rookie_status(conn, pid, season, service),
        **role(conn, pid, me["bats"], season, service, balls, counts),
        **extras(conn, pid, me["bats"], season),
        "checks": self_check(me, this_year, ptable, pid, season, batted.get(pid, nothing)),
    }


def role(conn, pid, bats, season, service, balls, counts):
    """Numbers behind the role, contact and power, batted-ball and plate discipline charts:
    playing time, and results for each season and the last three combined."""
    seasons = [season - 2, season - 1, season]
    shares = {s: season_share(conn, s) for s in seasons}
    mins = {"all": GROUP_PA, **SIDE_PA}
    need = {(split, span): sum(round(m * shares[s]) for s in (seasons if span is None else [span]))
            for split, m in mins.items() for span in (*seasons, None)}
    to_rank = {(split, span): pa_to_rank(split, [shares[s] for s in (seasons if span is None else [span])])
               for split in mins for span in (*seasons, None)}
    select = """sum(pa)::int pa, (sum(woba*pa)/nullif(sum(pa) FILTER (WHERE woba IS NOT NULL),0))::float woba,
        (sum(xwoba*pa)/nullif(sum(pa) FILTER (WHERE xwoba IS NOT NULL),0))::float xwoba,
        sum(h+bb+hbp)::float/nullif(sum(ab+bb+hbp+sf),0)
          + sum(singles+2*doubles+3*triples+4*hr)::float/nullif(sum(ab),0) ops,
        sum(hr)::int hr, sum(so)::float/nullif(sum(pa),0) k_pct, sum(bb)::float/nullif(sum(pa),0) bb_pct, sum(h)::float/nullif(sum(ab),0) "avg",
        sum(singles+2*doubles+3*triples+4*hr)::float/nullif(sum(ab),0) slg,
        sum(singles+2*doubles+3*triples+4*hr-h)::float/nullif(sum(ab),0) iso,
        (sum(xba*ab)/nullif(sum(ab) FILTER (WHERE xba IS NOT NULL),0))::float xba,
        (sum(xslg*ab)/nullif(sum(ab) FILTER (WHERE xslg IS NOT NULL),0))::float xslg,
        (sum((xslg-xba)*ab)/nullif(sum(ab) FILTER (WHERE xslg IS NOT NULL),0))::float xiso
        FROM batter_season WHERE season = ANY(%s) GROUP BY"""
    # ROLLUP adds the three seasons combined, with a blank season
    rows = conn.execute(f"SELECT batter_id, split, season, {select} batter_id, split, ROLLUP(season)",
                        (seasons,)).fetchall()
    league = {(r["split"], r["season"]): r["woba"] for r in conn.execute(
        f"SELECT split, season, {select} split, ROLLUP(season)", (seasons,))}
    his = {(r["split"], r["season"]): r for r in rows if r["batter_id"] == pid}
    years = [s for s in seasons if ("all", s) in his]
    production = {}
    for split in ("all", "vs_rhp", "vs_lhp"):
        production[split] = []
        for span in ([season, None] if len(years) > 1 else [season]):
            r = his.get((split, span))
            if not r:
                continue
            enough = r["pa"] >= to_rank[split, span]
            peers = [p for p in rows if p["split"] == split and p["season"] == span
                     and p["batter_id"] != pid and p["pa"] >= need[split, span]]
            production[split].append({
                "span": str(span) if span else f"{seasons[0]}-{season % 100:02d}", "pa": r["pa"],
                "enough_pa": enough, "minimum_pa": need[split, span], "compared_with": len(peers),
                "league_woba": league[split, span],
                **{k: {"value": r[k], "percentile": percentile(r[k], [p[k] for p in peers]) if enough else None}
                   for k in ("woba", "xwoba", "ops")}})
    trends = {}
    all_years, all_counts = {}, {}
    for s in seasons:
        for b, t in balls[s].items():
            add_counts(all_years, b, t)
        for b, t in counts[s].items():
            add_counts(all_counts, b, t)
    discipline = lambda r, source: {**count_rates(source[r["batter_id"]]), "k_pct": r["k_pct"], "bb_pct": r["bb_pct"]}
    for split in ("all", "vs_rhp", "vs_lhp"):
        trends[split] = []
        for span in (years + [None] if len(years) > 1 else years):
            r = his.get((split, span))
            if not r:
                continue
            enough = r["pa"] >= to_rank[split, span]
            peers = [p for p in rows if p["split"] == split and p["season"] == span
                     and p["batter_id"] != pid and p["pa"] >= need[split, span]]
            ranked = lambda k, v, others: {"value": v, "percentile": percentile(v, others, k in LOW_IS_GOOD) if enough else None}
            entry = {"span": str(span) if span else f"{seasons[0]}-{season % 100:02d}", "pa": r["pa"], "hr": r["hr"],
                     "enough_pa": enough, "minimum_pa": need[split, span], "compared_with": len(peers),
                     "stats": {k: ranked(k, r[k], [p[k] for p in peers]) for k in PRODUCTION}}
            if split == "all":
                source = balls[span] if span else all_years
                theirs = [ball_rates(source[p["batter_id"]]) for p in peers if p["batter_id"] in source]
                if pid in source:
                    mine = ball_rates(source[pid])
                    entry.update(batted_balls=source[pid]["bbe"], hr_pulled_air=source[pid]["hr_pulled_air"])
                    entry["stats"].update({k: ranked(k, mine[k], [t[k] for t in theirs]) for k in BATTED})
                pitch_counts = counts[span] if span else all_counts
                others = [discipline(p, pitch_counts) for p in peers if p["batter_id"] in pitch_counts]
                if pid in pitch_counts:
                    mine = discipline(r, pitch_counts)
                    entry["stats"].update({k: ranked(k, mine[k], [t[k] for t in others]) for k in DISCIPLINE})
                if span == season:
                    league_discipline = [{k: None if t[k] is None else round(t[k], 4) for k in DISCIPLINE} for t in others]
                    shapes = {k: shape([t[k] for t in theirs if t[k] is not None]) for k in BATTED}
            trends[split].append(entry)
    regulars = {r["season"]: r["share"] for r in conn.execute("""
        SELECT a.season, sum(l.pa)::float / sum(a.pa) AS share FROM batter_season a
        LEFT JOIN batter_season l ON l.batter_id=a.batter_id AND l.season=a.season AND l.split='vs_lhp'
        WHERE a.split='all' AND a.bats=%s AND a.season = ANY(%s) AND a.pa >= %s * (CASE a.season
            WHEN %s THEN %s WHEN %s THEN %s ELSE %s END)::float GROUP BY 1""",
        (bats, seasons, REGULAR_PA, seasons[0], shares[seasons[0]], seasons[1], shares[seasons[1]],
         shares[season]))}
    days = {r["season"]: r for r in (service or {"seasons": []})["seasons"]}
    count = lambda split, s: his[(split, s)]["pa"] if (split, s) in his else 0
    return {"production_by_hand": production, "trends": trends,
            "league_shapes": {"minimum_pa": need["all", season], "stats": shapes},
            "league_discipline": league_discipline, "playing_time": [
        {"season": s, "pa": count("all", s), "vs_rhp": count("vs_rhp", s), "vs_lhp": count("vs_lhp", s),
         "regulars_share_vs_lhp": regulars.get(s),
         "il_days": days[s]["days_injured"] if s in days else None,
         "service_days": days[s]["service_days"] if s in days else None} for s in years]}


def shape(values):
    """A smoothed outline of how hitters are spread out on one stat, for the chart."""
    mean, sd = statistics.mean(values), statistics.stdev(values)
    at = [mean + sd * (i / 10 - 3) for i in range(61)]
    heights = [sum(math.exp(-.5 * ((a - v) / (.35 * sd)) ** 2) for v in values) for a in at]
    return {"low": at[0], "high": at[-1], "median": statistics.median(values),
            "heights": [round(h / max(heights), 3) for h in heights]}


def service_time(conn, pid, season):
    """Days active, days injured and estimated service time, from the nightly build's
    table. None until that table exists."""
    if not conn.execute("SELECT to_regclass('main.service_time_season') AS t").fetchone()["t"]:
        return None
    rows = conn.execute("""SELECT season, days_active, days_injured, days_optioned, service_days, service_time, cautions
                           FROM service_time_season WHERE player_id=%s AND season<=%s ORDER BY season""",
                        (pid, season)).fetchall()
    if not rows:
        return None
    return {"display": rows[-1]["service_time"], "cautions": (rows[-1]["cautions"] or "").split("; "),
            "seasons": [{k: r[k] for k in ("season", "days_active", "days_injured", "days_optioned", "service_days")}
                        for r in rows]}


ROOKIE_AB, ROOKIE_DAYS = 130, 45  # MLB: a rookie hasn't passed either in earlier seasons


def rookie_status(conn, pid, season, service):
    """His MLB debut, and whether he was a rookie this season. Days active include
    September, which MLB doesn't count, so a borderline case can read as no rookie."""
    row = conn.execute("SELECT mlb_debut_date d FROM players WHERE player_id=%s", (pid,)).fetchone()
    debut = row and row["d"]
    if not debut:
        return None
    first = int(str(debut)[:4])
    if first == season:
        return {"debut": str(debut), "rookie": True, "prior_ab": 0, "prior_days_active": 0}
    if first < 2015:  # earlier seasons aren't in the season tables
        return {"debut": str(debut), "rookie": False}
    ab = conn.execute("SELECT coalesce(sum(ab), 0)::int n FROM batter_season WHERE batter_id=%s AND split='all' "
                      "AND season < %s", (pid, season)).fetchone()["n"]
    days = sum(r["days_active"] or 0 for r in (service or {}).get("seasons", []) if r["season"] < season)
    return {"debut": str(debut), "rookie": ab <= ROOKIE_AB and days <= ROOKIE_DAYS,
            "prior_ab": ab, "prior_days_active": days}


def finer(rows):
    """Small cuts of one season: show a rate only when its own sample is big enough."""
    r = pitch_rates(rows)
    n = r["n"]
    out = {"swings": n["swings"], "pitches_outside": n["outside"], "batted_balls": n["bbe"], "stats": {}}
    for key, count, floor in (("whiff_pct", n["swings"], MIN_SWINGS),
                              ("chase_pct", n["outside"], MIN_OUTSIDE), ("ev90", n["bbe"], MIN_BBE)):
        if count >= floor:
            out["stats"][key] = stat(key, r[key], n=count)
    return out


def self_check(me, this_year, ptable, pid, season, batted):
    """Recompute season numbers from raw pitches; they should match the season table."""
    raw = pitch_rates(this_year)
    tolerance = {"whiff_pct": .002, "chase_pct": .002, "iz_swing_pct": .002,
                 "ev90": .15, "median_la": .3, "sd_la": .3}
    checks = [{"what": LABELS[k], "table": show(k, me[k]), "from_pitches": show(k, raw[k]),
               "ok": raw[k] is not None and me[k] is not None and abs(raw[k] - me[k]) <= t}
              for k, t in tolerance.items()]
    checks += [{"what": LABELS[k], "table": show(k, me[k]), "from_pitches": show(k, batted[k]),
                "ok": batted[k] is not None and me[k] is not None and abs(batted[k] - me[k]) <= .002}
               for k in ("pull_pct", "oppo_pct", "air_pct", "pulled_air_pct")]
    for g in PITCH_GROUPS:
        row = next((r for r in ptable if r["batter_id"] == pid and r["season"] == season
                    and r["pitch_group"] == g), None)
        n = sum(r["group"] == g for r in this_year)
        checks.append({"what": f"{g} pitches", "table": row["pitches"] if row else 0,
                       "from_pitches": n, "ok": n == (row["pitches"] if row else 0)})
    return checks


# ---------- the readable version ----------

def ordinal(n):
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def cell(s):
    if not s:
        return "n/a"
    p = s.get("percentile")
    return s["display"] + (f" ({ordinal(p)})" if p else "")


def biggest_gaps(where):
    """The location map in words: spots at least two points from hitters who bat from his side."""
    if not where:
        return "too few pitches"
    across = ("off the plate inside", "inner third", "middle", "outer third", "off the plate away")
    up = ("below the zone", "low", "middle height", "high", "above the zone")
    big = sorted(((v, i) for i, v in enumerate(where) if abs(round(v)) >= 2), key=lambda t: -abs(t[0]))
    return "; ".join(f"{up[i % 5]}, {across[i // 5]} {v:+.0f}" for v, i in big[:4]) or "none of 2+ points"


def extra_tables(d):
    """Markdown for extras(): wRC+, home/road and velocity, and each pitch group."""
    line = lambda name, cells: "| " + name + " | " + " | ".join(cells) + " |"
    show_pct = lambda k, s: show(k, s["value"]) + (f" ({ordinal(s['percentile'])})" if s["percentile"] else "")
    grid = lambda cols: [line("", [c["span"] for c in cols]), "|---|" + "---|" * len(cols)]
    v = d["value"]
    out = ["", "## wRC+ (FanGraphs)", ""]
    if "rank" in v:
        out += [f"**{v['wrc_plus']}** in {d['season']}, {ordinal(v['rank'])} of {v['ranked_hitters']} hitters with "
                f"{v['minimum_pa']}+ PA.", ""]
    out += ["| Season | Team | PA | wRC+ |", "|---|---|---|---|"]
    out += [f"| {r['season']} | {r['team']} | {r['pa']} | {'n/a' if r['wrc_plus'] is None else format(r['wrc_plus'], '.0f')} |"
            for r in v["career"]]
    out += ["", "## Home, road and velocity", ""]
    if d["contexts"] is None:
        out.append("Not available: no `batter_context_season` table, which the nightly data build creates.")
    else:
        out.append("Whiff% counts every swing in the row; the rest count PA that ended there. BABIP and wOBA aren't "
                   f"adjusted for the ballpark. Percentiles need {CONTEXT_PA}+ PA in the row.")
        for c, cols in d["contexts"].items():
            out += ["", f"### {CONTEXTS[c]}", "", *grid(cols), line("PA", [str(x["pa"]) for x in cols]),
                    line("HR", [str(x["hr"]) for x in cols])]
            out += [line(LABELS[k] + (" *" if k in STYLE else ""), [show_pct(k, x["stats"][k]) for x in cols]) for k in CONTEXT_STATS]
    out += ["", "## Pitch types and how he's pitched", "",
            "Low and away is past the outside edge, in the bottom third of the zone or lower. The average beside it is for "
            "hitters who bat from his side, facing the same mix of right- and left-handed pitchers. Its percentile ranks "
            "his distance from that average against every hitter's. Map gaps are percentage points more or fewer of his "
            "pitches in that spot than those hitters see."]
    names = {"all": "All pitches", "fastball": "Fastballs", "breaking": "Breaking balls", "offspeed": "Offspeed"}
    for g, cols in d["pitch_groups"].items():
        out += ["", f"### {names[g]}", "", *grid(cols), line("Pitches", [str(x["pitches"]) for x in cols])]
        if g != "all":
            out.append(line("PA", [str(x["pa"]) for x in cols]))
        out.append(line("Pitches with two strikes", [str(x["two_strike_pitches"]) for x in cols]))
        for k in cols[0]["stats"]:
            avg = lambda x: (f", avg {show(k, x['stats'][k]['matched_average'])}" if "matched_average" in x["stats"][k] else "")
            out.append(line(LABELS[k] + (" *" if k in STYLE else ""), [show_pct(k, x["stats"][k]) + avg(x) for x in cols]))
        if g != "all":
            out.append(line("Biggest gaps on the location map", [biggest_gaps(x["more_than_others"]) for x in cols]))
    return out


def career_line(d):
    c, season = d.get("career"), d["season"]
    if not c:
        return []
    if not c["rookie"]:
        return [f"MLB debut: {c['debut']}.", ""]
    if not c["prior_ab"] and not c["prior_days_active"]:
        return [f"MLB debut: {c['debut']}. **Rookie in {season}**: his first season in the majors.", ""]
    return [f"MLB debut: {c['debut']}. **Rookie in {season}**: {c['prior_ab']} AB and {c['prior_days_active']} days "
            f"active before it, under MLB's {ROOKIE_AB} AB and {ROOKIE_DAYS} days.", ""]


def readable(d):
    p = d["player"]
    out = [f"# {p['name']}, {d['season']}", "",
           f"{p['team']} · {p['position']} · age {p['age']} · bats {p['bats']}, throws {p['throws']}", "",
           "Position by source: " + ", ".join(f"{k} {v or 'n/a'}" for k, v in p["position_sources"].items())
           + ". None of them says how often he played it.", "",
           *career_line(d),
           f"**{d['pa']} PA** ({d['sample']}) · {d['batted_balls']} batted balls · regular season "
           f"through {d['regular_season_through']}", "",
           f"Percentiles are in parentheses, against {d['compared_with']}. A star marks style stats, "
           "where high or low isn't good or bad.", "",
           f"He gets a percentile with {SHOW_PA['all']}+ PA overall or {SHOW_PA['vs_rhp']}+ against one side, "
           f"double that for three seasons, and {PITCH_PA}+ PA for results on a pitch type (full-season minimums). "
           f"Under {EARLY_PA} PA, a number is an early read, even if it is ranked.", ""]
    titles = {"role": "Role and performance", "batted_ball": "Batted ball",
              "production": "Expected production", "discipline": "Plate discipline"}
    for key, title in titles.items():
        out += [f"## {title}", "", "| Stat | Value | Percentile |", "|---|---|---|"]
        for k, s in d["sections"][key].items():
            pct = ordinal(s["percentile"]) if s.get("percentile") else ""
            out.append(f"| {s['label']}{' *' if k in STYLE else ''} | {s['display']} | {pct} |")
        out.append("")
    names = {"all": "Overall", "vs_rhp": "vs. RHP", "vs_lhp": "vs. LHP"}
    out += ["## Production by pitcher hand", "", "These are in the chart. No percentile means too few PA to rank.", "",
            "| | PA | wOBA | xwOBA | OPS |", "|---|---|---|---|---|"]
    for split, rows in d["production_by_hand"].items():
        out += [f"| {names[split]}, {r['span']} | {r['pa']} | " + " | ".join(
            show("woba", r[k]["value"]) + (f" ({ordinal(r[k]['percentile'])})" if r[k]["percentile"] else "")
            for k in ("woba", "xwoba", "ops")) + " |" for r in rows]
    out += ["", "## Playing time", "", "| Season | PA | vs. RHP | vs. LHP | Same-side regulars vs. LHP |", "|---|---|---|---|---|"]
    out += [f"| {r['season']} | {r['pa']} | {100 * r['vs_rhp'] / r['pa']:.1f}% | {100 * r['vs_lhp'] / r['pa']:.1f}% | "
            + (f"{100 * r['regulars_share_vs_lhp']:.1f}%" if r["regulars_share_vs_lhp"] else "n/a") + " |"
            for r in d["playing_time"]]
    out.append("")
    hands = d["by_hand"]
    if hands:
        names = {"vs_lhp": "vs. LHP", "vs_rhp": "vs. RHP"}
        out += ["## By pitcher hand", "",
                "| Stat | " + " | ".join(f"{names[h]}, {d['season']} | {names[h]}, 3 seasons" for h in hands) + " |",
                "|---|" + "---|---|" * len(hands),
                "| PA | " + " | ".join(f"{v['pa']} ({v['sample']}) | {v['three_seasons']['pa']}" for v in hands.values()) + " |",
                "| Share of PA | " + " | ".join(f"{v['share_of_pa']['display']} |" for v in hands.values()) + " |"]
        for k in next(iter(hands.values()))["three_seasons"]["stats"]:
            out.append(f"| {LABELS[k]}{' *' if k in STYLE else ''} | " + " | ".join(
                f"{cell(v['this_season'].get(k))} | {v['three_seasons']['stats'][k]['display']}"
                for v in hands.values()) + " |")
        out += ["", f"Regulars who bat {p['bats']} take {d['regulars_share_vs_lhp']['display']} of their PA against "
                f"lefties. League xwOBA for that batting side in {d['season']}: " + ", ".join(
                    f"{v['league_xwoba_same_batting_side']} {names[h]}" for h, v in hands.items()) + ".", ""]
    out += [f"## Velocity and pitch type by hand, {d['season']} only", "",
            "Shown only with enough sample; n/a means too small.", "",
            "| | Swings | Whiff% | Chase% | EV90 |", "|---|---|---|---|---|"]
    cuts = [("Four-seamers and sinkers, 95+ mph", d["fastball_velocity"]["95_plus"]),
            ("Four-seamers and sinkers, under 95", d["fastball_velocity"]["under_95"])]
    for g, e in d["by_pitch"].items():
        cuts += [(f"{g.capitalize()} vs. {h[3:].upper()}", c) for h, c in e["by_hand"].items()]
    for name, c in cuts:
        out.append(f"| {name} | {c['swings']} | " + " | ".join(
            cell(c["stats"].get(k)) for k in ("whiff_pct", "chase_pct", "ev90")) + " |")
    out += ["", "## Season by season", "", "No percentile means too few PA to rank.", ""]
    for split, title in (("all", None), ("vs_rhp", "vs. RHP"), ("vs_lhp", "vs. LHP")):
        cols = d["trends"][split]
        if not cols:
            continue
        if title:
            out += ["", f"### {title}", ""]
        line = lambda name, cells: "| " + name + " | " + " | ".join(cells) + " |"
        pct = lambda s: f" ({ordinal(s['percentile'])})" if s["percentile"] else ""
        out += [line("", [c["span"] for c in cols]), "|---|" + "---|" * len(cols),
                line("PA", [str(c["pa"]) for c in cols]), line("HR", [str(c["hr"]) for c in cols])]
        if not title:
            out += [line("HR pulled in the air", [str(c.get("hr_pulled_air", "n/a")) for c in cols]),
                    line("Batted balls", [str(c.get("batted_balls", "n/a")) for c in cols])]
        for k in PRODUCTION + ([] if title else BATTED + DISCIPLINE):
            out.append(line(LABELS[k] + (" *" if k in STYLE else ""), [
                show(k, c["stats"][k]["value"]) + pct(c["stats"][k]) if k in c["stats"] else "n/a" for c in cols]))
    out += extra_tables(d)
    s = d["service_time"]
    out += ["", "## Service time and availability", ""]
    if not s:
        out.append("Not available: no rows in `service_time_season`, which the nightly data build creates.")
    else:
        out += [f"Estimated service time through {d['season']}: **{s['display'] or 'no career total'}** (years.days). "
                "Counted from daily rosters, so it's an estimate, not the official figure.", "",
                "| Season | Days active | Days on injured list | Days in minors on option | Service days |",
                "|---|---|---|---|---|"]
        out += [f"| {r['season']} | {r['days_active']} | {r['days_injured']} | {r['days_optioned']} | "
                f"{r['service_days']} |" for r in s["seasons"]]
        out += [""] + [f"- {c}" for c in s["cautions"] if c]
    bad = [c for c in d["checks"] if not c["ok"]]
    out += ["", "## Self-check", "", f"{len(d['checks']) - len(bad)} of {len(d['checks'])} numbers recomputed from raw "
            "pitches match the season tables."]
    out += [f"- MISMATCH {c['what']}: table {c['table']}, from pitches {c['from_pitches']}" for c in bad]
    return "\n".join(out) + "\n"


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("name", nargs="?", default="")
    ap.add_argument("--season", type=int)
    ap.add_argument("--id", type=int, help="MLB player ID, for hitters who share a name")
    a = ap.parse_args()
    if not a.name and not a.id:
        ap.error("give a hitter's name or --id")
    with psycopg.connect("host=localhost port=5432 dbname=mlb user=mlb_analyst", row_factory=dict_row,
                         options="-c search_path=main -c statement_timeout=15000 "
                                 "-c default_transaction_read_only=on") as conn:
        season = a.season or conn.execute("SELECT max(season) s FROM batter_season").fetchone()["s"]
        who = find_hitter(conn, a.name, season, a.id)
        sheet = build(conn, who, season)
    slug = re.sub(r"[^a-z0-9]+", "-", plain(who["name"])).strip("-")
    if a.id:
        slug += f"-{a.id}"
    folder = ROOT / "reports" / f"{slug}-{season}"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "stat-sheet.json").write_text(json.dumps(sheet, indent=1, ensure_ascii=False))
    (folder / "stat-sheet.md").write_text(readable(sheet))
    print(folder / "stat-sheet.md")
    if not all(c["ok"] for c in sheet["checks"]):
        print("WARNING: some numbers don't match when recomputed; see Self-check.", file=sys.stderr)


if __name__ == "__main__":
    main()
