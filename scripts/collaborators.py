#!/usr/bin/env python3
"""Recount /collaborators/ from the publication list and re-render the page.

The page shows how many papers Ben shares with each co-author. The counts
come from data/publications.json, the same data as /publications/, under the
rule the page states: competition reports and poster abstracts (the
"tool-abstracts-competition" section) and work "in preparation" are not
counted. Everything hand-kept (who is featured, headings, affiliations,
links, tie order) lives in data/collaborators.json.

Usage:
    python3 scripts/collaborators.py           re-render if anything changed
    python3 scripts/collaborators.py --check   exit 1 if the page is stale,
                                               writing nothing

Only the block between the COLLABORATORS:START/END markers in
public/collaborators/index.html is rewritten, atomically, and only when it
changes. Standard library only, so it runs in CI without installing
anything. The "Update collaborators page" workflow runs it on every push to
main that touches the publication list, and commits the result.

Layout:
  - Featured cards (data/collaborators.json "featured"), in that order.
  - "Co-authors (2+ papers)": everyone else with 2 or more counted papers,
    most papers first; ties keep the order of "people", then surname.
  - "Other co-authors": everyone with exactly 1 counted paper, plus the
    "also_named" list, sorted by surname.
A photo is shown when public/collaborators/photos/<name-slug>.jpg exists;
otherwise an initials tile. Someone who reaches 2 papers without an entry
in "people" gets a card without a link, and the script says so.
"""

import html
import json
import os
import re
import sys
import unicodedata
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PUBS = ROOT / "data" / "publications.json"
META = ROOT / "data" / "collaborators.json"
PAGE = ROOT / "public" / "collaborators" / "index.html"
PHOTOS = ROOT / "public" / "collaborators" / "photos"
SELF = "Ben Wooding"
UNCOUNTED_SECTIONS = {"tool-abstracts-competition"}
START = "<!-- COLLABORATORS:START -->"
END = "<!-- COLLABORATORS:END -->"


# Letters NFKD does not split into a base letter plus an accent.
TRANSLIT = str.maketrans({"ø": "o", "Ø": "O", "ł": "l", "Ł": "L", "ß": "ss",
                          "æ": "ae", "Æ": "AE", "œ": "oe", "Œ": "OE",
                          "đ": "d", "Đ": "D", "þ": "th", "Þ": "Th"})


def norm(name):
    """One spelling per person: NFC form, single spaces, no edge spaces."""
    return " ".join(unicodedata.normalize("NFC", name).split())


def counted(entry):
    # Same test as scholar_scrape.py uses for the homepage and /publications/.
    return "in preparation" not in (entry.get("venue") or "").lower()


def count_papers(pubs):
    counts = Counter()
    for section in pubs["sections"]:
        if section["id"] in UNCOUNTED_SECTIONS:
            continue
        for entry in section["entries"]:
            if counted(entry):
                for name in {norm(a) for a in entry["authors"]} - {SELF}:
                    counts[name] += 1
    return counts


def slug(name):
    plain = unicodedata.normalize("NFKD", name.translate(TRANSLIT))
    plain = plain.encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", plain.lower()).strip("-")


def sort_key(name, sort_names):
    surname = sort_names.get(name) or name.split()[-1]
    return (slug(surname), slug(name))


def e(text):
    return html.escape(text, quote=True)


def photo(name):
    if (PHOTOS / f"{slug(name)}.jpg").exists():
        return (f'<div class="collab-photo"><img src="/collaborators/photos/'
                f'{slug(name)}.jpg" alt="{e(name)}" loading="lazy" '
                f'width="200" height="200"></div>')
    parts = name.split()
    initials = (parts[0][0] + (parts[-1][0] if len(parts) > 1 else "")).upper()
    return (f'<div class="collab-photo"><span class="collab-initials" '
            f'aria-hidden="true">{e(initials)}</span></div>')


def name_html(name, url):
    if url:
        return (f'<p class="collab-name"><a href="{e(url)}" rel="noopener">'
                f'{e(name)}</a></p>')
    return f'<p class="collab-name">{e(name)}</p>'


def papers(n):
    return f'{n} paper{"" if n == 1 else "s"}'


def render(counts, meta):
    featured = [dict(f, name=norm(f["name"])) for f in meta.get("featured", [])]
    people = [dict(p, name=norm(p["name"])) for p in meta.get("people", [])]
    sort_names = {norm(k): v for k, v in meta.get("sort_names", {}).items()}
    featured_names = {f["name"] for f in featured}
    rank = {p["name"]: i for i, p in enumerate(people)}
    urls = {p["name"]: p.get("url") for p in people}

    grid = [n for n, c in counts.items() if c >= 2 and n not in featured_names]
    grid.sort(key=lambda n: (-counts[n], rank.get(n, len(rank)),
                             sort_key(n, sort_names)))
    named = {n for n, c in counts.items() if c == 1 and n not in featured_names}
    named |= {norm(n) for n in meta.get("also_named", [])
              if norm(n) not in featured_names and norm(n) not in grid}
    named = sorted(named, key=lambda n: sort_key(n, sort_names))

    out = [START, '      <section class="section">',
           '        <ul class="collab-grid collab-top">']
    for f in featured:
        out += ['      <li class="collab collab-featured">',
                f'        <p class="collab-heading">{e(f["heading"])}</p>',
                f'        {photo(f["name"])}',
                f'        {name_html(f["name"], f.get("url"))}',
                f'        <p class="collab-aff">{f["affiliation_html"]}</p>',
                f'        <p class="collab-count">{papers(counts[f["name"]])}</p>',
                '      </li>']
    out += ['        </ul>', '      </section>']
    if grid:
        out += ['', '      <section class="section">',
                '        <div class="section-heading"><h2>Co-authors (2+ papers)</h2></div>',
                '        <ul class="collab-grid">']
        for n in grid:
            out += ['      <li class="collab">',
                    f'        {photo(n)}',
                    f'        {name_html(n, urls.get(n))}',
                    f'        <p class="collab-count">{papers(counts[n])}</p>',
                    '      </li>']
        out += ['        </ul>', '      </section>']
    if named:
        out += ['', '      <section class="section">',
                '        <div class="section-heading"><h2>Other co-authors</h2></div>',
                '        <div class="prose">',
                f'          <p class="collab-named">{e(", ".join(named))}.</p>',
                '        </div>', '      </section>']
    out.append('      ' + END)

    warnings = [f"{n} now has {papers(counts[n])} but no entry in "
                "data/collaborators.json 'people', so the card has no link"
                for n in grid if not urls.get(n)]
    warnings += [f"featured {f['name']!r} has no counted papers; check the "
                 "name matches data/publications.json"
                 for f in featured if not counts[f["name"]]]
    return "\n".join(out), grid, named, warnings


def shown_counts(block):
    """Name -> count as the page currently shows it (for the change report)."""
    shown = {}
    for li in re.findall(r'<li class="collab[^"]*">(.*?)</li>', block, re.S):
        name = re.search(r'collab-name">(?:<a [^>]*>)?(.*?)(?:</a>)?</p>', li)
        count = re.search(r'collab-count">(\d+) paper', li)
        if name and count:
            shown[html.unescape(name.group(1))] = int(count.group(1))
    m = re.search(r'collab-named">(.*?)\.?</p>', block, re.S)
    if m:
        for name in html.unescape(m.group(1)).split(", "):
            shown.setdefault(name.strip(), 1)
    return shown


def warn(message):
    # On GitHub Actions, raise an annotation so the run page shows it.
    if os.environ.get("GITHUB_ACTIONS") == "true":
        print(f"::warning title=Collaborators page::{message}")
    else:
        print(f"WARNING: {message}")


def main():
    check = "--check" in sys.argv[1:]
    pubs = json.loads(PUBS.read_text(encoding="utf-8"))
    meta = json.loads(META.read_text(encoding="utf-8"))
    text = PAGE.read_text(encoding="utf-8")
    if (text.count(START) != 1 or text.count(END) != 1
            or text.index(START) > text.index(END)):
        print(f"NOT APPLIED: {PAGE.relative_to(ROOT)} needs exactly one "
              f"{START} marker followed by one {END} marker")
        sys.exit(2)
    i = text.index(START)
    j = text.index(END) + len(END)
    old_block = text[i:j]

    counts = count_papers(pubs)
    block, grid, named, warnings = render(counts, meta)
    for w in warnings:
        warn(w)
    if block == old_block:
        print("Collaborators page already up to date.")
        return

    old = shown_counts(old_block)
    new = shown_counts(block)
    for name in sorted(set(old) | set(new)):
        if old.get(name) != new.get(name):
            before = old.get(name, "-")
            after = new.get(name, "-")
            print(f"  {name}: {before} -> {after}")
    if check:
        print("Collaborators page is out of date: run "
              "python3 scripts/collaborators.py")
        sys.exit(1)
    tmp = PAGE.with_suffix(".html.tmp")
    tmp.write_text(text[:i] + block + text[j:], encoding="utf-8")
    tmp.replace(PAGE)
    print(f"wrote {PAGE.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
