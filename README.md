# Hitter report workflow

Type a hitter's name, get a report on his strengths, weaknesses and style.

Status: every step works. A page is marked as a draft unless its exact text has passed
the number check.

## Setup

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
```

Needs a local Postgres `mlb` database with a read-only `mlb_analyst` login.

## The stat sheet

```bash
.venv/bin/python scripts/stat_sheet.py "Trevor Story"
```

Saves every number the report may use to `reports/<name>-<season>/`.

## The number check

```bash
.venv/bin/python scripts/check_numbers.py reports/trevor-story-2026 --list
.venv/bin/python scripts/check_numbers.py reports/trevor-story-2026
```

The first line lists every number in the report for the `number-labeler` agent, which says
what each one claims to be without seeing the stat sheet. The second looks each one up.

## Service time

The stat sheet ends with days active, days on the injured list and estimated service
time by season, read from the `service_time_season` table that the nightly data build
(`~/mlb_data_scripts`) creates. It's an estimate: reliable for hitters who were never optioned, and
usually within 3 days, sometimes more than 10 off, for those who were. Check
Baseball-Reference before publishing it.

## The page

```bash
.venv/bin/python scripts/build_page.py reports/trevor-story-2026
```

Turns that folder's `report.md` and stat sheet into `report.html`, one file that
opens in any browser. The design is in `template/report.html`.

## Publishing

```bash
.venv/bin/python scripts/publish.py reports/trevor-story-2026
```

Rebuilds the page and copies it to `docs/`, then updates `docs/index.html`. It refuses a
report whose text hasn't passed the number check. Commit and push `docs/` to put it online
at https://calchristofori.github.io/hitter-report/. Stat sheets and drafts stay in
`reports/`, which isn't in this repo.

## A sample

`examples/roman-anthony-2026/` has the two main files for one hitter:
- `stat-sheet.md`: what the writer starts from
- `report.md`: the finished text, after review and the number check

The [finished page](https://calchristofori.github.io/hitter-report/roman-anthony-2026.html) is built from them.
