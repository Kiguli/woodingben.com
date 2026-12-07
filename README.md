# woodingben.com

The public source of [woodingben.com](https://woodingben.com) — the academic
website of Ben Wooding, Postdoctoral Scholar at the Institute for Software
Integrated Systems, Vanderbilt University.

Static site, no build step: everything served lives in `public/`.
GitHub Pages deploys that directory on every push to `main`.

The publication list on the homepage refreshes itself weekly from Google
Scholar via `.github/workflows/scholar-update.yml`. It lists exactly the papers
on the Scholar profile, in Scholar's by-year order; `data/publications.json`
(the CV) only relabels Scholar rows that are preprints as "Under submission".
Preprints Scholar has not indexed appear on `/publications/` under
"Preprints (under review)", not on the homepage. After editing
`data/publications.json` or `data/scholar.json`, run
`python scripts/scholar_scrape.py --from-json` to re-render the homepage list.
