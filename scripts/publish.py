"""Put finished reports on the public site (GitHub Pages, served from docs/).

    .venv/bin/python scripts/publish.py reports/trevor-story-2026 [more folders]
    .venv/bin/python scripts/publish.py            # only rebuild the index

Only a report whose exact text passed the number check is published. Its page is
rebuilt first, so the copy in docs/ matches report.md. Stat sheets, drafts and labels
never leave reports/. Commit and push docs/ to put the changes online.
"""
import json
import re
import shutil
import subprocess
import sys
from html import escape
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from check_numbers import passed_check  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"


def publish(folder):
    folder = folder.resolve()
    if not passed_check(folder):
        sys.exit(f"{folder.name}: this text hasn't passed the number check, so it stays private.")
    subprocess.run([sys.executable, str(ROOT / "scripts" / "build_page.py"), str(folder)], check=True,
                   stdout=subprocess.DEVNULL)
    page = folder / "report.html"
    if 'class="draft"' in page.read_text():
        sys.exit(f"{folder.name}: the page still has the draft banner.")
    shutil.copyfile(page, DOCS / f"{folder.name}.html")
    print(f"Published {folder.name}")


def entry(page):
    title = re.search(r"<title>(.*?)</title>", page.read_text(), re.S)[1]
    name, _, rest = title.partition(":")
    sheet = ROOT / "reports" / page.stem / "stat-sheet.json"
    who = json.loads(sheet.read_text())["player"] if sheet.exists() else {}
    about = " · ".join(str(who[k]) for k in ("team", "position") if who.get(k))
    return name.strip().split()[-1], name.strip(), rest.strip(), about, page.name


def index():
    rows = sorted(entry(p) for p in DOCS.glob("*.html") if p.name != "index.html")
    items = "\n".join(
        f'<li><a href="{escape(href)}">{escape(name)}</a><span>{escape(kind)}'
        f'{" · " + escape(about) if about else ""}</span></li>' for _, name, kind, about, href in rows)
    (DOCS / "index.html").write_text(f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Hitter Profiles</title>
<style>
:root {{ --navy:#0E1A2B; --cream:#F3EEE3; --sub:#565E6B; --line:#D8D1C1; }}
body {{ margin:0; background:var(--cream); color:var(--navy); font:400 17px/1.6 Inter,system-ui,sans-serif; }}
header {{ background:var(--navy); color:var(--cream); padding:32px 0; }}
.wrap {{ max-width:760px; margin:0 auto; padding:0 20px; }}
h1 {{ margin:0; font-size:32px; }}
ul {{ list-style:none; padding:0; margin:24px 0 48px; }}
li {{ border-bottom:1px solid var(--line); padding:14px 0; }}
a {{ color:var(--navy); font-weight:600; font-size:19px; text-decoration:none; }}
a:hover {{ text-decoration:underline; }}
li span {{ display:block; color:var(--sub); font-size:14px; }}
</style>
</head>
<body>
<header><div class="wrap"><h1>Hitter Profiles</h1></div></header>
<main class="wrap"><ul>
{items}
</ul></main>
</body>
</html>
""")
    (DOCS / ".nojekyll").touch()
    print(f"Index: {len(rows)} reports in {DOCS / 'index.html'}")


def main():
    DOCS.mkdir(exist_ok=True)
    for arg in sys.argv[1:]:
        publish(Path(arg))
    index()


if __name__ == "__main__":
    main()
