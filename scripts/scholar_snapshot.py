#!/usr/bin/env python3
"""Update data/scholar.json from one Google Scholar page read in a real browser.

Scholar blocks the scraper (scholar_scrape.py) from GitHub's runners on most
runs, but it serves Ben's own Chrome normally. The daily "Scholar citations"
scheduled task therefore loads the profile ONCE in Chrome (through the Claude
in Chrome extension), runs a small script in that page that returns a compact
JSON snapshot, and hands the snapshot to this script. One page load a day
keeps the request rate far below anything Scholar objects to: never reload,
retry, page through, or open per-paper pages.

Usage:
    python3 scripts/scholar_snapshot.py url
        Print the one URL to load (all papers on one page, Scholar's by-year
        order, the same order scholar_scrape.py uses).
    python3 scripts/scholar_snapshot.py js
        Print the JavaScript to run in that page. It embeds the article ids
        already in scholar.json, so only papers new to the site come back with
        their title/authors/venue/year; known papers come back as
        [id, citations, cites], which keeps the snapshot to a few KB.
    python3 scripts/scholar_snapshot.py apply SNAPSHOT.json [--dry-run]
        Compare the snapshot with scholar.json and print what changed (total
        citations, h-index, i10-index, and which papers gained citations).
        Without --dry-run, and only if something changed, rewrite
        data/scholar.json (fetched_at = now) and re-render public/index.html
        via scholar_scrape.py --from-json. Exit status: 0 changed or no
        change, 2 the page was blocked or failed a sanity check (nothing
        written).

Known papers keep the title/authors/venue already in scholar.json; the weekly
scrape refreshes those when it gets through. Setting fetched_at means the
citation-alert emails (apply_citation_alerts.py) restart their count from
this snapshot, so the two paths never double-count.
"""

import json
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCHOLAR = ROOT / "data" / "scholar.json"
SCHOLAR_ID = "YhOmz1kAAAAJ"
PAGE_URL = (f"https://scholar.google.com/citations?user={SCHOLAR_ID}&hl=en"
            "&cstart=0&pagesize=100&sortby=pubdate")
ID_RE = re.compile(r"citation_for_view=[^:&]+:([\w-]+)")
STAT_KEYS = ("citations_all", "citations_recent", "h_index_all",
             "h_index_recent", "i10_index_all", "i10_index_recent")

JS_TEMPLATE = r"""(() => {
  const known = new Set(__KNOWN__);
  const txt = el => el ? el.textContent.split(/\s+/).filter(Boolean).join(' ') : '';  // JS \s also matches non-breaking spaces
  const num = s => parseInt(String(s || '').replace(/\D/g, '') || '0', 10);
  const name = txt(document.querySelector('#gsc_prf_in'));
  const cells = [...document.querySelectorAll('#gsc_rsb_st td.gsc_rsb_std')].map(td => num(td.textContent));
  if (!name || cells.length < 6) return JSON.stringify({blocked: true, url: location.href, title: document.title});
  const rows = [...document.querySelectorAll('tr.gsc_a_tr')].map(tr => {
    const a = tr.querySelector('a.gsc_a_at');
    if (!a) return null;
    const m = (a.getAttribute('href') || '').match(/citation_for_view=[^:&]+:([\w-]+)/);
    const id = m ? m[1] : null;
    const ca = tr.querySelector('td.gsc_a_c a');
    const c = ca ? num(ca.textContent) : 0;
    const k = ca && c > 0 ? ((ca.getAttribute('href') || '').match(/[?&]cites=([\d,]+)/) || [])[1] || null : null;
    const r = [id, c, k];
    if (!known.has(id)) {
      const g = tr.querySelectorAll('td.gsc_a_t div.gs_gray');
      const y = tr.querySelector('td.gsc_a_y span');
      r.push({title: txt(a), authors: txt(g[0]), venue: txt(g[1]).replace(/\s+,/g, ','), year: parseInt(y ? y.textContent : '', 10) || null});
    }
    return r;
  }).filter(Boolean);
  return JSON.stringify({name, stats: cells.slice(0, 6), rows});
})()"""


def article_id(pub):
    m = ID_RE.search(pub.get("citation_link") or "")
    return m.group(1) if m else None


def citation_link(aid):
    return ("https://scholar.google.com/citations?view_op=view_citation"
            f"&hl=en&user={SCHOLAR_ID}&pagesize=100"
            f"&citation_for_view={SCHOLAR_ID}:{aid}")


def cluster_link(cites):
    return (f"https://scholar.google.com/scholar?oi=bibs&hl=en&cites={cites}"
            if cites else None)


def fail(msg):
    print(f"NOT APPLIED: {msg}")
    sys.exit(2)


def build(snapshot, data):
    """Return (new_data, report_lines, changed) without writing anything."""
    if snapshot.get("blocked"):
        fail(f"Scholar did not serve the profile (page title "
             f"{snapshot.get('title')!r}); likely a CAPTCHA or sign-in page. "
             "Do not retry today.")
    if "wooding" not in (snapshot.get("name") or "").lower():
        fail(f"profile name sanity check failed: {snapshot.get('name')!r}")
    stats_list = snapshot.get("stats") or []
    rows = snapshot.get("rows") or []
    if len(stats_list) != 6 or not rows:
        fail("snapshot has no stats or no papers")
    if len(rows) >= 100:
        fail("100+ papers: the profile no longer fits on one page; "
             "extend this script before applying")

    old_pubs = data["publications"]
    by_id = {article_id(p): p for p in old_pubs}
    new_pubs, report, seen = [], [], set()
    for row in rows:
        aid, cites_n, cites_k = row[0], int(row[1]), row[2]
        if not aid or aid in seen:
            continue
        seen.add(aid)
        if aid in by_id:
            pub = dict(by_id[aid])
            old_n = pub["citations"]
            pub["citations"] = cites_n
            pub["cluster_link"] = cluster_link(cites_k)
            if cites_n != old_n:
                report.append(f"  {cites_n - old_n:+d}  {pub['title']} "
                              f"({old_n} -> {cites_n})")
        else:
            if len(row) < 4 or not row[3].get("title"):
                fail(f"new paper {aid} came back without its details")
            d = row[3]
            pub = {
                "title": d["title"],
                "authors": d.get("authors", ""),
                "venue": d.get("venue", ""),
                "year": d.get("year"),
                "citations": cites_n,
                "citation_link": citation_link(aid),
                "cluster_link": cluster_link(cites_k),
            }
            report.append(f"  NEW  {pub['title']} ({pub['year']}), "
                          f"{cites_n} citations")
        new_pubs.append(pub)
    gone = [pub for aid, pub in by_id.items() if aid not in seen]
    if len(gone) > 2:
        fail(f"{len(gone)} known papers missing from the page; the page "
             "layout has probably changed, so the snapshot is not trusted")
    for pub in gone:
        report.append(f"  GONE {pub['title']} (no longer on the profile)")

    # Same order as scholar_scrape.py: Scholar's by-year order, newest first.
    new_pubs.sort(key=lambda p: -(p["year"] or 0))

    stats = dict(zip(STAT_KEYS, (int(v) for v in stats_list)))
    old = data.get("stats", {})
    changed = bool(report) or stats != old or \
        [p.get("cluster_link") for p in new_pubs] != \
        [p.get("cluster_link") for p in old_pubs]
    head = (f"Citations {old.get('citations_all')} -> {stats['citations_all']}"
            f" ({stats['citations_all'] - (old.get('citations_all') or 0):+d});"
            f" h-index {old.get('h_index_all')} -> {stats['h_index_all']};"
            f" i10-index {old.get('i10_index_all')} -> {stats['i10_index_all']}")
    report.insert(0, head if changed else
                  f"No change: Citations {stats['citations_all']}, h-index "
                  f"{stats['h_index_all']}, i10-index {stats['i10_index_all']}")

    new_data = dict(data)
    new_data["profile_name"] = snapshot["name"]
    new_data["stats"] = stats
    new_data["publication_count"] = len(new_pubs)
    new_data["publications"] = new_pubs
    new_data["fetched_at"] = datetime.now(timezone.utc).strftime(
        "%Y-%m-%dT%H:%M:%SZ")
    return new_data, report, changed


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if args == ["url"]:
        print(PAGE_URL)
        return
    data = json.loads(SCHOLAR.read_text(encoding="utf-8"))
    if args == ["js"]:
        known = sorted(filter(None, (article_id(p) for p in data["publications"])))
        print(JS_TEMPLATE.replace("__KNOWN__", json.dumps(known)))
        return
    if len(args) != 2 or args[0] != "apply":
        sys.exit(__doc__)
    snapshot = json.loads(Path(args[1]).read_text(encoding="utf-8"))
    if isinstance(snapshot, str):  # the page script returns a JSON string
        snapshot = json.loads(snapshot)
    new_data, report, changed = build(snapshot, data)
    print("\n".join(report))
    if not changed or "--dry-run" in sys.argv:
        return
    tmp = SCHOLAR.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(new_data, indent=2, ensure_ascii=False) + "\n",
                   encoding="utf-8")
    tmp.replace(SCHOLAR)
    subprocess.run([sys.executable, str(ROOT / "scripts" / "scholar_scrape.py"),
                    "--from-json"], check=True)
    print(f"wrote {SCHOLAR.relative_to(ROOT)} and re-rendered public/index.html")


if __name__ == "__main__":
    main()
