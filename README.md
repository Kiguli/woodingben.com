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

The paper counts on `/collaborators/` come from `data/publications.json`
(competition reports, poster abstracts and work in preparation not counted).
`.github/workflows/collaborators.yml` re-renders the page with
`scripts/collaborators.py` and commits the result whenever that file,
`data/collaborators.json` or a collaborator photo changes on `main`.
Featured people, links and tie order are kept by hand in
`data/collaborators.json`; a photo named after the person
(`public/collaborators/photos/<name-slug>.jpg`) is picked up automatically.
To see the result before pushing, run `python3 scripts/collaborators.py`.

Scholar blocks GitHub's runners on most runs, so a daily scheduled Claude task
also checks the profile from Ben's own Chrome (one page load a day, via the
Claude in Chrome extension) and applies it with `scripts/scholar_snapshot.py`,
which reports which papers gained citations. When Chrome is not reachable the
task falls back to the Scholar citation-alert emails
(`scripts/apply_citation_alerts.py`).
