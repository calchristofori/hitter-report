# Hitter report workflow

Turns one hitter's name into a shareable HTML report on his strengths,
weaknesses and style right now. Readers are Substack subscribers who know
baseball.

## The workflow
Fixed steps, always in this order:
1. **Pull the stats** (code)
2. **Write the sections** (a writer agent, from the stats and `context/`)
3. **Review the draft** (a reviewer agent, which logs each fix and lists its doubts)
4. **Final read** (the Claude running the workflow, which settles the doubts)
5. **Check the numbers** (code, after a labeler agent says what each number claims to be)
6. **Build the page** (code), with a draft banner unless this exact text passed step 5

Code handles facts. Claude handles judgment. It runs in Claude Code, with
no API key.

## Where things go
- `.claude/skills/hitter-report/`: the workflow's steps and writing rules
- `.claude/agents/`: the writer, the reviewer and the number labeler
- `.claude/skills/log-my-edits/`: logs manual changes to a report
- `context/`: how to evaluate hitters
- `scripts/`: code for steps 1, 5 and 6, and `publish.py`
- `template/`: the HTML page
- `reports/`: finished reports, kept local
- `examples/`: one hitter's stat sheet and report, public as a sample
- `docs/`: the public site (GitHub Pages): only pages that passed the number check
- `fix-log.md`: every fix made to a draft, and why. For the reviewer and final read, not the writer

## Learning from fixes
1. Log each fix to a draft in `fix-log.md`, with its kind
2. When the same kind shows up in two reports, draft a one-line rule and ask for approval
3. Voice and baseball rules go in the context note; fact and format rules in `writing-rules.md`
4. Test a new rule by rerunning a past hitter with a fresh writer, then log the result

## Rules
- Every number comes from the database, never from memory.
- The database is read-only: use the `mlb_analyst` login and never write.
- No secrets or data in git, with two exceptions: finished pages in `docs/`, which go there
  only through `scripts/publish.py`, and only when the user asks to publish; and the one sample
  in `examples/`. Don't add another hitter to it unless the user asks.
- Build one milestone at a time. The plan and build log are in
  `~/mlb-brain` (`docs/hitter-report-brief.md`, `BUILD_LOG.md`).
