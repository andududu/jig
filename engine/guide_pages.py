"""Run python -m engine.guide_pages after editing a guide. Only the writer needs markdown-it-py."""
from hashlib import sha256
from html import escape
from pathlib import Path
import re

HERE = Path(__file__).parent
WEB = HERE / "web"
GUIDES = {
    "OWN-BRAIN.md": "own-brain.html",
    "OWN-ROBOT.md": "own-robot.html",
    "OWN-JOB.md": "own-job.html",
    "OWN-SIMULATOR.md": "own-simulator.html",
    "EXPORT.md": "export-guide.html",
}


def source_note(source):
    # Check for stale pages even in the small environment without the Markdown writer.
    return f"<!-- From {source.name} ({sha256(source.read_bytes()).hexdigest()}). Run python -m engine.guide_pages. -->"


def reference(match):
    # The server only serves web/. Show repository paths instead of dead links to source files.
    target, label = match.groups()
    file = target.split("#")[0]
    if file in GUIDES:
        return f'<a href="{GUIDES[file]}">{label}</a>'
    if not (HERE / file).is_file():
        raise ValueError(f"Missing guide reference: {file}")
    path = f"<code>engine/{file}</code>"
    return path if label in (file, Path(file).name, "engine/" + file) else f"{label} ({path})"


def page(source):
    from markdown_it import MarkdownIt

    text = source.read_text()
    title = escape(text.splitlines()[0].removeprefix("# "))
    body = MarkdownIt("commonmark", {"html": False}).enable("table").render(text)
    body = re.sub(r'<a href="([^"]+)">([^<]+)</a>', reference, body)
    return f"""<!doctype html>
{source_note(source)}
<html lang="en">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title} · Jig</title>
<meta name="color-scheme" content="light dark">
<script>try {{ const l = localStorage.getItem("jig-look"); if (l) document.documentElement.dataset.look = l; }} catch {{}}</script>
<link rel="icon" href="logo/favicon.svg" type="image/svg+xml">
<link rel="apple-touch-icon" href="logo/apple-touch-icon.png">
<link rel="stylesheet" href="style.css">
<link rel="stylesheet" href="guide.css">
<header><a class="home" href="./" aria-label="Jig"><svg class="mark" aria-hidden="true"><use href="logo/word.svg#word"/></svg></a><nav><a href="./#/new">New job</a><a href="add-your-own.html">Add your own</a></nav></header>
<main>
{body}</main>
</html>
"""


if __name__ == "__main__":
    for source, output in GUIDES.items():
        (WEB / output).write_text(page(HERE / source))
