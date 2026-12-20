---
name: hitter-report
description: Write the hitter profile report for one MLB hitter. Use when asked for a hitter report by name, such as /hitter-report Sal Frelick.
---

# Hitter report

Run these steps in order, from the project folder.

## 1. Pull the stats
```bash
.venv/bin/python scripts/stat_sheet.py "<name>"
```
If it lists hitters who share the name or suggests another spelling, ask which
one. If it warns that its self-check failed, stop and say so. Otherwise it prints
the path of the stat sheet, in the hitter's own folder under `reports/`.

## 2. Write the report
Copy in the latest guide and example. Both are edited in Obsidian, so the copies in
`context/` are never edited here:
```bash
cp ~/Documents/"Obsidian Vault/4 - AI Entrepreneurship/MLB HItter Profile/Hitter Profile Context.md" context/profile-context.md && cp ~/Documents/"Obsidian Vault/4 - AI Entrepreneurship/MLB HItter Profile/Hitter Profile Example.md" context/profile-example.md
```
If that fails, stop and say so. Then start the `report-writer` agent with the hitter's folder
and nothing else: no hints about what to say. It has to be a separate agent, because you do
the final read in step 4 and shouldn't be judging your own draft.

## 3. Review the draft
Start the `report-reviewer` agent with the hitter's folder. It has to be a separate agent:
whoever wrote the draft doesn't review it. It fixes `report.md`, saves the version before
(`draft.md`) and after (`reviewed.md`), and adds each fix to `fix-log.md`. Take its
doubts into step 4.

## 4. Final read
Do this one yourself. Read `stat-sheet.md`, the guide (`context/profile-context.md`) and
`writing-rules.md`, then `report.md` from start to finish.
1. **Settle each doubt the reviewer raised.** Look up the stats on both sides. If the sheet
   backs the line, keep it. If the line goes further than the sheet, fix it. Don't change a
   line only because it was raised: some doubts should be left alone.
2. **Look for what the reviewer missed**, and check that its fixes are right.
3. **Change as few words as you can**, and keep the voice. Leave the headings, `[chart]` lines
   and Data & Methods alone.
4. **Leave the big calls for approval.** If a change would alter the read on the hitter, such as
   adding or dropping a strength or weakness, don't make it. Finish the other steps, then ask.
5. Add a row to the Fixes table in `fix-log.md` for each fix, with "Final read" under By.
   Then run `cp report.md reviewed.md` in his folder, even if nothing changed, so manual
   edits can be found later.

## 5. Check the numbers
Code looks up every number in the report. First, list them:
```bash
.venv/bin/python scripts/check_numbers.py reports/<hitter's folder> --list
```
Then start the `number-labeler` agent with the hitter's folder and nothing else. It says what
each number claims to be, without seeing the stat sheet. Don't write or change a label
yourself: you've seen the answers. Then run the check:
```bash
.venv/bin/python scripts/check_numbers.py reports/<hitter's folder>
```
- **WRONG:** compare the sentence with the stat sheet. If the report is wrong, fix the number,
  log it in `fix-log.md` with "Number check" under By, run `cp report.md reviewed.md` in his
  folder, and run the check again. If the right number would change the point of the sentence,
  ask first. If the report is right and the label is wrong, the sentence is probably
  unclear: make it say which stat, season or side it means, and start over from the list.
- **COULDN'T CHECK:** look it up yourself and report it. Reword the sentence if a plainer one
  could be checked. Otherwise leave it, and the draft banner stays on.

Fixing only a number keeps its label. Rewording a paragraph means new labels for it, so run
the list and the labeler again.

## 6. Build the page
```bash
.venv/bin/python scripts/build_page.py reports/<hitter's folder>
```
It puts `report.md`, the charts and the design together as `report.html` in the same
folder. If it stops with an error, fix what it names in `report.md` and run it again.
Give the user the path. The draft banner comes off only when this exact text passed step 5.
If it's on, say why. If `report.md` is edited later, "log my edits"
picks up the changes.

## Final summary
Keep it short:
- The read on him, in two or three sentences
- What changed after the draft: before, after, why, and who (reviewer or final read)
- Which doubts were kept, and why
- The number check: how many matched, anything it caught, and anything it couldn't check
- Any call that needs a decision
- What was missing from the stat sheet
- Any rule the reviewer suggested. Add it only once it's approved
