# Stats the report uses

The stats for each section. `scripts/stat_sheet.py` pulls all of them for every hitter.
Calculations and percentile rules are in `metric-definitions.md`.

Unless noted, show the **most recent season and the last three combined**.

| Section | Stats | By pitcher hand? | Chart |
|---|---|---|---|
| **Bulk/Role** | PA by season, share vs. each hand, days on the injured list, service days | Yes | Playing time |
| **Offensive Quality** | wOBA, xwOBA, OPS | Yes | Paired dots |
| **Contact & Power** | AVG and xBA, SLG and xSLG, ISO and xISO, HR by season | In the text, not the chart | Percentile bars |
| **Batted Ball** | EV90, median launch angle, launch angle SD, Pull%, Center%, Oppo%, Air%, HR pulled in the air | No | His dots on the league's spread |
| **Plate discipline** | Swing%, first-pitch swing%, IZ-Swing%, Chase%, IZ-Swing% − Chase%, Whiff%, PA to two strikes, PA to 2-0/3-0/3-1, K%, BB% | No | Four league scatters |
| **Overview** | Age, position, team, wRC+ with its rank, wRC+ by season (FanGraphs) | No | None |
| **Home and road** | wOBA, xwOBA, BABIP, HR | No | None yet |
| **Fastball velocity** | Four-seamers and sinkers under 95 and at 95+ mph: wOBA, xwOBA, HR, Whiff% | No | None yet |
| **Pitch types** | Fastball, breaking, offspeed: share seen, wOBA, xwOBA, EV90, Whiff%, Chase% | No | Gold grid |
| **How he's pitched** | In-zone share overall, by pitch group and with two strikes; low and away off the plate vs. hitters on his side facing the same mix of pitcher hands | No | Location map |

## Reading them
- **Each earlier season** is in the stat sheet's "Season by season" table. A three-year
  number can hide a change: Contreras pulled 39%, 39%, then 52%, which averages to a
  typical 44%
- **Air%** is line drives, fly balls and popups
- **Launch angle SD:** lower is tighter and better, so a high percentile means a tight spread
- **Launch angle, spray and Air%** are style: high or low, never good or bad
- **Plate discipline** reads in order: how often he swings, what he swings at, whether he
  makes contact, the counts he gets to, how it ends. Combine them rather than listing them
- **Whiff%, not Contact%.** They're the same fact reversed
- **Many two-strike counts** can mean swinging and missing or taking strikes. Check Whiff%
  and IZ-Swing% before saying which
- **First-pitch swing% and IZ-Swing% − Chase%** aren't on the scatters, so they go in the text
- **Home/road gaps:** read xwOBA before wOBA. If the wOBA gap is much bigger, results are
  running ahead of the contact. Neither is adjusted for the ballpark
- **Velocity and home/road samples are small,** about 100 to 300 PA. Give the PA
- **In-zone share, low and away** are style: high or low, never good or bad
- **Expected stats ignore direction.** Pulling the ball in the air can help a hitter beat
  them, but that's a reading, not a proven cause
