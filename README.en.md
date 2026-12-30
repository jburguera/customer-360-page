# customer-360-page

> **Notice:** every piece of data in this project is synthetic, produced by the repository itself. There is no data about real people or real companies. *Versión en español: [README.md](README.md).*

**What it does:** every night it builds a page with the record of each customer of a made-up company, Ciclos Ejemplo (contact details, accounts in each system and purchases), and **publishes it only if the data passes eight checks**.

**Built with:** Python, DuckDB, SQL, Jinja2, plain HTML and JavaScript, pytest and GitHub Actions.

**What it shows:** quality checks that block a bad release, sales reconciled to the cent, personal data protection, and publishing with no half-written pages.

![The published page, with one person's record open](docs/screenshot.png)

## The problem

The team wants to see everything about a customer in one place. But the data arrives every night from several systems, and some nights it arrives broken: repeated rows, missing sales or an old extract. Publishing without looking would leave the team working with wrong figures without knowing it.

The rule here: **yesterday's correct data beats today's wrong data.** If anything fails, yesterday's page stays live and the failure is written down.

## What happens each night

```
  the night's extract
  (persons, accounts, sales, control totals)
            │
            ▼
  1. LOAD        the CSV files, read as text, into a local database
            │
            ▼
  2. CHECK       G1–G6 on the data
            │
            ▼
  3. BUILD       the candidate page, with email, phone and tax id masked
            │
            ▼
  4. CHECK       G7–G8 on the page (privacy and size)
            │
     ┌──────┴──────┐
  all 8 pass?      │
     yes           no
     │             │
     ▼             ▼
  PUBLISH        BLOCK
  site/index.html  site/ is not touched
  (atomic swap)    failure logged in build/blocked.jsonl
  logged in        and exit code 1
  site/PUBLISHED.jsonl
```

| Code | Checks |
|---|---|
| G1 | Every file and column is there |
| G2 | No person is repeated |
| G3 | Accounts and sales point to existing persons, and every person has an account |
| G4 | Sales count and amount match, to the cent, what each source system reports |
| G5 | The extract is less than 26 hours old |
| G6 | Persons do not drop more than 5 % against the last publication |
| G7 | The page carries no full email, tax id or phone number |
| G8 | The page weighs less than 5 MB |

## How to run it

You need Python 3.11 or later and `make`. Everything runs locally with no network; the page opens with a double click.

```
make setup      # virtual environment and pinned dependencies
make all        # data, tests, the three nights and docs/results.md
# then open site/index.html with a double click
```

Other targets: `make demo` (just the three nights), `make test`, `make screenshot` (the picture above; needs a Chromium-based browser already installed) and `make clean`. One night on its own:

```
.venv/bin/python -m customer360 nightly --snapshot 2026-06-01 --now 2026-06-01T04:00:00Z
```

## Results

`make demo` runs three nights in a row over an empty `site/` folder:

| Night | What it simulates | Outcome |
|---|---|---|
| 2026-06-01 | Normal night: 300 persons, 2,400 sales | All 8 pass. **Published** |
| 2026-06-02 | Broken night: one repeated person, 12 missing sales, a 3-day-old extract | G2, G4 and G5 fail. **Blocked**: night 1's page stays live |
| 2026-06-03 | Normal night with new customers: 320 persons, 2,560 sales | All 8 pass. **Published** |

On night 2, G4 finds exactly the 12 missing sales and their amount, €10,520.17. Every figure, checked against what is expected, is in [docs/results.md](docs/results.md) (in Spanish), written by a script after each demo.

## The three projects

They form a series about the same made-up company, Ciclos Ejemplo. Each one brings its own synthetic data and runs on its own, without the others.

| | Project | What it does |
|---|---|---|
| 1 | [customer-identity-resolution](https://github.com/jburguera/customer-identity-resolution) | Joins duplicate accounts and builds one record per person |
| 2 | [warehouse-writeback](https://github.com/jburguera/warehouse-writeback) | Sends the corrected data back to the source systems |
| 3 | **customer-360-page** (this project) | Shows each customer's record, if the night's data can be trusted |

## Limits

- Made-up data and only three nights. Not tried at real volumes: with many thousands of persons the page would pass 5 MB and G8 would block it.
- G6 only looks at persons going down; it does not catch other odd volume changes.
- Search by email works through a short fingerprint of the email, not the email itself; someone who knows an email could test whether it is there. Real data would need another approach.
- The postal code is shown in full: masking covers email, phone and tax id only.
- The page has no access control: whoever has the file sees all of it.

More detail in [docs/decisions.md](docs/decisions.md) and a plain explanation in [docs/como_funciona.md](docs/como_funciona.md) (both in Spanish).
