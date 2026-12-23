# Writing rules

Readers are informed: they know the stats and the league. `profile-context.md` says how to
judge a hitter and what each section is for. `profile-example.md` is the finished product:
a hand-written report on Willson Contreras. This file covers only the format and the facts.

## Match the example
- Match its voice, how much it says, and how it moves from a point to the numbers behind it.
- Don't reuse its sentences or its findings. This hitter's story is his own, and a section
  can be shorter when there is less to say.
- Every fact in it is about Contreras. None of them goes in another hitter's report.
- No fluff: no punchlines, slogans or drama, and no sentence that only sets up the next one.

## Interpret, don't list
The charts under each section already show the numbers. The words say what they mean.
1. **Find the points first.** Before writing, list 5-7 findings about him: what's true, why it
   matters to his production, and what it connects to. Keep the list in your notes, not in the report.
2. **Give each paragraph one point,** with 2-3 numbers behind it. Work the numbers and what they
   lead to into the same sentences. Don't walk down the stat sheet, and leave out a stat that
   supports no point.
3. **Give the value or the percentile, not both,** unless the reader needs the raw number. The
   percentile is usually the one that says something.
4. **Ask of each paragraph: what does this say that the chart doesn't?** If nothing, rewrite it.
   Reviewers ask this too, and raise it as a doubt.
5. **Don't comment on your own points.** Once the finding and its evidence are down, move on.

Listing: "The chasing comes with a 31.8% whiff rate (12th). He reached an advantage count in 8.3% of
PA (1st) and two strikes in 55.6% (69th)."
Interpreting, from the example: "Despite Contreras' tendency to expand the zone, he is able to drive
some on-base production by generating walks (11.0%, 76th percentile)."

The voice is in the guide, under Voice. Before finishing, read each section next to the same section
of the example. Rewrite any paragraph that opens with a stat instead of a conclusion, or that sounds
flatter or more casual than the example. If deleting a sentence loses no information, delete it.

Then check the length, and revise until it passes. If it's short, a finding is missing. If it's
long, something is said twice:
```bash
.venv/bin/python scripts/check_style.py reports/<hitter's folder>
```

## Format
The page won't build without these headings, in this order:

| Heading | Note |
|---|---|
| `# <Name>: <season> Hitter Profile` | Exactly this form |
| The example's opening line in italics | With his last name in place of Contreras |
| `## Overview` | Write it last |
| `## Performance` | Holds the next three, each on its own line |
| `**Bulk/Role:**` | |
| `**Offensive Quality:**` | |
| `**Contact & Power:**` | |
| `## Batted Ball Profile` | |
| `## Plate Discipline` | |
| `## Production by Pitch Type` | Results first, then how he's pitched |
| `## Strengths, Weaknesses, Style` | **Strengths**, **Weaknesses** and **Style**, each with bullets |
| `## What to Watch in <next season>` | |
| `## Data & Methods` | Copy the example's bullets word for word |

Put `[chart]` on a line of its own where the example has an image: at the end of each of
the three Performance parts, at the end of Batted Ball Profile and of Plate Discipline, after
the results in Production by Pitch Type, and at the end of that section. That makes seven. Don't add tables.

Use `- ` for bullets, one line each. Aim for 900-1,200 words and 70-100 numbers, not counting headings or Data & Methods.

## Facts
- Every number comes from his `stat-sheet.md`, or from subtracting two numbers on it.
- If the sheet says something is "Not available", leave it out of the report, and tell the
  user what was missing.
- Say which season or span a number belongs to when it isn't this season's. When a number changes,
  name the season it started from: "from 9.4% in 2025 to 12.7%", not "from 9.4% to 12.7%".
- In a sentence about the 3-year look, name the season for any number that is from this season only.
- If he has no percentile, give the number and his PA (or swings, if that's what the sheet
  has), and don't rank him.
- HR and other totals depend on playing time. When they change between seasons, check PA
  before explaining why.
- Before writing "every", "all", "only" or "never", check each stat it covers. Before saying
  something changed or held steady, check all three seasons.
- 99 is best, except for stats with a star: call those high or low, never good or bad.
- MLB's strike zone was redefined in 2026. Judge a change from 2025 in chase rate, in-zone
  swing rate or pitches in the zone by the percentile, not the raw rate.
- Before using a strong word like "rarely" or "depends on", look up the stat that would prove
  it wrong.
- Use "contact" only for how often he hits the ball. For xBA, say "batting average"; for exit
  velocity, say "impact".
- Before finishing, check that no strength, weakness, or style point contradicts another, or
  anything in the sections above.
- Word a reason as a reading of the numbers ("suggests"), not a fact. Don't bring in
  injuries, swing changes, ballparks or anything else the sheet doesn't show.
