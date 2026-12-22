# Owner Earnings Screener

Screens the S&P 500 the way a long-term owner might: cash an owner could take out, quality of the business, then price. Up to 20 years of history per company, taken from SEC filings.

## Put it online

1. Push this folder to the `main` branch of a GitHub repository. GitHub Pages on a free plan needs the repository to be public.
2. In **Settings > Pages**, set **Source** to **GitHub Actions**.
3. In **Settings > Secrets and variables > Actions**, add a repository secret named `SEC_CONTACT` holding your email address. The SEC refuses automated tools that don't give a contact, and a GitHub no-reply address is not accepted. A secret stays out of the repository and its logs.
4. In **Actions**, open **Build and publish** and choose **Run workflow**. It then runs every weekday evening.

GitHub pauses scheduled workflows in public repositories after 60 days without a commit. It emails you first, and one click in the Actions tab turns the schedule back on.

## Run it locally

```sh
pip install -r requirements.txt
SEC_CONTACT=you@example.com python -m pipeline.build --only MA,KO,AAPL
python -m http.server -d site
```

Drop `--only` for the full list. Tests: `python -m unittest discover -s tests -t .` and `node --test tests/metrics.test.mjs`.

## Where things are

| File | What it does |
|---|---|
| `pipeline/normalize.py` | Turns raw SEC facts into annual rows: tag fallbacks, restatements, stock splits, fiscal year changes |
| `pipeline/build.py` | Company list, downloads, prices, and which companies count as financial |
| `site/metrics.js` | Every formula: owner earnings, ratios, quality tests, valuation |
| `site/app.js`, `chart.js`, `guide.js` | Pages, charts, explanations |

To change a quality cut-off, edit `tests()` in `site/metrics.js`. To change default assumptions, edit `DEFAULTS` in the same file.

## Sources and limits

- Fundamentals: SEC EDGAR company facts, annual reports only, from about 2009.
- Prices: Yahoo Finance through the unofficial `yfinance` package, for personal use. It can break without notice. If too much data is missing, the build stops and the last good site stays up.
- Company list: [datasets/s-and-p-500-companies](https://github.com/datasets/s-and-p-500-companies). Today's members only, so past results carry survivorship bias.
- The latest filing wins when a year was restated.

Research tool, not investment advice.
