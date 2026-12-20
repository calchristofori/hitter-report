---
name: log-my-edits
description: Log the changes Cal made to a hitter report so later reports learn from them. Use when Cal says "log my edits" or has edited a report, such as /log-my-edits Kyle Isbel.
---

# Log my edits

Cal's own edits are the best guide to what a report should say. This compares Cal's version
with the one saved after the final read.

1. In the hitter's folder under `reports/`, run `diff reviewed.md report.md`. If there is no
   `reviewed.md`, say the edits can't be found and stop. If nothing differs, say so and stop.
2. Add a row to the Fixes table in `fix-log.md` for each change that says something about how
   to write, with "Cal" under By. Skip typos. Give the reason only if it's clear from the
   change. If it isn't, ask Cal rather than guess.
3. If a changed number doesn't match `stat-sheet.md`, tell Cal. Don't change it back.
4. Save the new version with `cp report.md reviewed.md`. Then do steps 5 and 6 of the
   `hitter-report` skill: check the numbers and rebuild the page. Don't change Cal's
   wording to get a number through. Ask.
5. Tell Cal what was logged. If a kind of fix now shows up for two or more hitters and has no
   rule, suggest a one-line rule and where it goes: Cal's note for voice and baseball,
   `writing-rules.md` for format and facts. Add it only when Cal says yes, then test it by
   having a fresh writer redo a past hitter.
