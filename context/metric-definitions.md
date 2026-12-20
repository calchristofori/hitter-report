# Metric definitions and percentile rules

Claude's working draft (2026-12-18), on how each stat is calculated.

## Where each metric comes from
- **Ready in the database** (season; also vs LHP / vs RHP): PA, wOBA (house
  weights), xwOBA, xBA, xSLG (house model), EV90, median LA, SD of LA,
  Pull%, Oppo%, Pulled Air%, IZ-Swing%, Chase%, Whiff%
- **From every batted ball in the league** (`cache/`, read once per season): all
  batted-ball stats for one season and three combined. EV90, median LA and SD of LA
  can't be averaged across seasons
- **Simple arithmetic:** xISO = xSLG − xBA; swing decisions = IZ-Swing% −
  Chase%; Contact% = 100% − Whiff% (both per swing, so they say the same thing)
- **Calculated from pitch-by-pitch:** Swing%, first-pitch swing%, % of PA
  reaching two strikes, % of PA reaching 2-0, 3-0 or 3-1
- **By pitch group** (fastball, breaking, offspeed), ready in the database:
  share seen, wOBA, xwOBA, IZ-Swing%, Chase%, Whiff%, EV90. Percentiles rank within
  the group, among hitters with 300+ PA that season
- **Calculated from pitch-by-pitch:** four-seamers and sinkers at 95+ mph;
  pitch group by pitcher hand (Whiff%, Chase%, EV90; no xwOBA)
- **Home/road and fastball velocity:** `batter_context_season`, from the nightly build
  (added 2026-12-19). Home means his team bats second. Velocity uses four-seamers and
  sinkers, not cutters. wOBA, xwOBA, BABIP, HR, K% and BB% count PA that ended there;
  Whiff% counts every swing. Ranked among hitters with 300+ PA overall and 30+ PA in that row
- **How he's pitched** (`cache/`, every pitch in the league, read once per season): in-zone
  share; in-zone share with two strikes; low and away, meaning past the outside edge and in
  the bottom third of the zone or lower. The average shown is for
  hitters who bat from his side, weighted to his mix of right- and left-handed pitchers. The
  percentile ranks his distance from that average against every hitter's
- **wRC+:** FanGraphs, adjusted for ballpark. The rank includes the hitter
- **Minimums:** 200 pitches in a group, else three seasons combined; 50 swings
  for velocity and by-hand Whiff%, 50 pitches off the plate for Chase%, 30
  batted balls for EV90, else left out (starting points)

Traps: the pitch-by-pitch count columns hold the count AFTER the pitch. The
strike zone was redefined in 2026, so compare zone rates with the league's
change, not raw across 2025 and 2026. Pull% runs about 4 points above Savant.
xBA, xSLG, xISO and xwOBA use exit velocity and launch angle, not direction.
In the zone means any part of the ball touches it, as on Savant. MLB's own zone
number is stricter and runs Chase% high.

## Platoon role (2026, measured)
Share of PA against LHP: league 30.0%. All LHH 24.9%, all RHH 34.2%,
switch-hitters 31.0%. Qualified (502+ PA) LHH 30.0%, RHH 28.4%.
- Compare a hitter with regulars who bat from the same side. The playing time chart marks it

## Percentiles (Cal's standard, adopted 2026-12-19)
The same rule is in `~/mlb-desk/context/data_guide.md`. Change both together.
- **Compare with** hitters in the same season and split who had **300+ PA
  overall, 200+ vs RHP or 100+ vs LHP** (267, 279 and 248 in 2026). The groups
  are about the same size, so a percentile means the same thing in each
- **Percentile** = share of the other hitters he beats, from 1 to 99. Ties don't
  count as beating someone
- **Three seasons combined, for that group:** 900 / 600 / 300
- **To get a percentile himself (lowered 2026-12-20):** 200+ PA overall, 100+ against one side;
  400 / 200 / 200 for three seasons; 50+ PA for results on a pitch type. Below that, give the
  number and his PA. The group he's compared with doesn't change, so nobody else's percentile moves
- **Short or unfinished seasons:** scale the minimums by team games played ÷ 162
  (2020: 111 / 74 / 37)
- Leaderboards still use qualified hitters (502+ PA)
- **Good/bad metrics** (xwOBA, xBA, xSLG, xISO, EV90, IZ-Swing% − Chase%,
  Whiff%, Chase%, K%, BB%, SD of LA): 99 is always best, so Whiff%, Chase%, K% and SD of
  LA are flipped
- **Style metrics** (median LA, Pull%, Center%, Oppo%, Air%, Pulled Air%, Swing%,
  IZ-Swing%, first-pitch swing%): say high or low, never good or bad
