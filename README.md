# WinePT

Daily wine price scraping and publishing pipeline for Portugal-focused retailers.

## What this repository publishes

- Daily HTML5 report in European Portuguese
- Daily HTML5 report in British English
- Daily machine-readable JSON dataset (same source data)
- Responsive static website (GitHub Pages-ready) with:
  - automatic language detection (`pt-PT` / `en-GB`)
  - legal-age gate before any data is shown
  - latest snapshot by default
  - date selector for previous days
  - category-level statistics
  - type-to-search product lookup (name/brand/region/retailer)
  - sortable columns (including price high↔low)
  - region / terroir (`regiao`) column inferred from product metadata

Attribution appears in the reports and the website footer: **João Fonseca**.

## Local generation command

```bash
cd /home/hermes/winept
python3 scripts/generate_reports.py --repo-root /home/hermes/winept --attribution "João Fonseca"
```

Output is written to:

- `docs/data/daily/YYYY-MM-DD.json`
- `docs/data/reports/wines_YYYY-MM-DD_pt-PT.html`
- `docs/data/reports/wines_YYYY-MM-DD_en-GB.html`
- `docs/data/index.json`
- `docs/index.html`
- `docs/assets/*`

## Automated daily publishing (n8n at 09:00)

Use the provided n8n workflow export (see `/home/hermes/n8n_workflows/winept_daily_publish_09h.json`):

- Trigger: daily at **09:00**
- Command: run generator with `--commit`
- Result: updates docs data + reports, commits, and pushes to `main`

## Tests (red/green TDD)

Python tests:

```bash
python3 -m pytest tests/test_generator.py -q
```

Node tests:

```bash
node --test tests/site-utils.test.mjs
```
