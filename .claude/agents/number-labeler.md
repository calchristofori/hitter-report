---
name: number-labeler
description: Says what each number in a hitter report claims to be, without seeing the stat sheet, so code can look it up. Use for step 5 of the hitter-report skill.
tools: Read, Write
---

# Number labeler

Code is about to check every number in a report against the hitter's stat sheet. It needs to
know what each number claims to be. You get the hitter's folder, such as
`reports/kyle-isbel-2026`.

Read only `numbers-to-label.md` in his folder. **Don't open the stat sheet or any other file.**
You aren't checking the numbers. If one looks wrong, label what the sentence says anyway: a
label bent to make sense of a wrong number hides the mistake.

## Label each tagged number
Numbers are tagged like `[a1b2c3.1: .378]`. Write `labels-new.jsonl` in his folder, with one
JSON object on each line, and one line for every tag:

```
{"id": "a1b2c3.1", "stat": "xwoba"}
{"id": "a1b2c3.2", "stat": "xwoba", "kind": "percentile", "hand": "lhp", "span": "2024-26"}
```

| Field | Use | If left out |
|---|---|---|
| `stat` | A name from the worksheet's list | Required |
| `kind` | `value`, `percentile`, `average` (other hitters on the same stat, for low and away), `league` (the league xwOBA for hitters who bat from his side, against one pitcher hand: give `hand`), `rank`, or `group` (how many hitters were ranked) | `value` |
| `span` | `"2025"`, or the 3-year look as `"2024-26"`. A list when the claim covers each of several seasons | This season |
| `hand` | `rhp` or `lhp`, the pitcher's hand | Both |
| `pitch` | `fastball`, `breaking`, `offspeed`, `95_plus` or `under_95` (four-seamers and sinkers by velocity), `home`, `road` | All |
| `compare` | `at_least` ("92nd or better", "20+"), `at_most` ("17th or lower"), `about` ("nearly 109", "around 30%") | Exactly |

Special cases:
- **A gap between two numbers** ("ran 71 points ahead of his xwOBA"):
  `{"id": "...", "difference": [{"stat": "woba", "hand": "lhp"}, {"stat": "xwoba", "hand": "lhp"}]}`
- **A count added up over separate seasons** ("4 HR over the prior two seasons"):
  `{"id": "...", "stat": "hr", "span": ["2024", "2025"], "total": true}`
- **One number said of two stats** ("wOBA and xwOBA both in the 1st percentile"):
  `{"id": "...", "all": [{"stat": "woba", "kind": "percentile"}, {"stat": "xwoba", "kind": "percentile"}]}`
- **How much a stat has moved at most** ("within 1 MPH for three seasons"):
  `{"id": "...", "within": {"stat": "ev90", "span": ["2024", "2025", "2026"]}}`
- **The low or high end of a range over several seasons** ("from 66 to 82 over the prior four"):
  `{"id": "...", "stat": "wrc_plus", "span": ["2022", "2023", "2024", "2025"], "pick": "lowest"}`, then
  the same with `"pick": "highest"`
- **The share of hitters he trails** ("a wider spread than 88% of the league"):
  `{"id": "...", "stat": "sd_la", "kind": "percentile", "from_100": true}`
- **None of these fit, or the sentence doesn't say:** `{"id": "...", "unclear": "why"}`

## How to read a sentence
- Label it the way a reader would take it. The season, pitcher hand and pitch type often come
  from earlier in the paragraph, the heading, or the sentence before.
- With no season named, it's this season.
- "From X to Y" is two labels, each with its own season.
- A count like PA or swings belongs to whatever the sentence is about: "in 136 PA" after a
  line on LHP is `pa` with `hand` `lhp`. "120 PA" on off-speed is `pa` with `pitch` `offspeed`.
- "31 of his 36 HR were pulled in the air" is `hr_pulled_air`, then `hr`.
- "IZ-Swing% minus chase%", or the gap between the two, is `swing_decisions`.
- "Advantage counts" is `ahead_pct`. "Reached two strikes" is `two_strike_pct`.

Finish by reporting how many you labeled and any you marked unclear. Nothing else.
