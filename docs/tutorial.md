# Tutorial: use the project yourself

Four levels, from one minute to a full afternoon. Stop wherever you like: each level works without the next one.

| Level | What you do | What you need |
|---|---|---|
| [1. Look](#1-look) | Explore 12 real examples | A browser |
| [2. Check](#2-check-our-results) | Recompute our results | Python, a few minutes |
| [3. Rebuild](#3-rebuild-the-data) | Rebuild the data from the official files | About 1 GB of downloads |
| [4. Predict](#4-run-the-models) | Run the models again | A free afternoon and, for TabPFN-Rel, a Prior Labs account |

## 1. Look

The demo is a single file, [index.html](index.html). GitHub shows its code instead of the page, so download the file (the
download button is at the top right of the code) and double-click it. It works offline.

1. **Pick a home.** Twelve are offered, each with a quiet record on 5 June 2026.
2. **Press the blue button** to move through the four steps: its own record, its owner's other homes, how it was ranked,
   and what happened six months later.
3. **Read the street.** The ground line is the owner, and every building on it is one of the owner's homes. Red means fined
   in the past year. A flag on the roof means our ranking picked that home.
4. **Scroll down** for the result on all 7,501 homes.

The examples were drawn at random, three for each outcome, so the ranking is wrong in six of the twelve. To check a home
against the official files, open the table under the street: it gives the CMS number of every home shown.

## 2. Check our results

You need [Python](https://www.python.org/downloads/) 3.11 or 3.12 and [Git](https://git-scm.com/downloads). No account, no
data to download: our predictions are saved in the project.

**Get the project.** On its GitHub page, press the green **Code** button and copy the address. Then, in a terminal, with that
address in place of `ADDRESS`:

```bash
git clone ADDRESS same-owner-different-name
cd same-owner-different-name
```

**Install it** in its own space, so that nothing else on your computer changes:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

On Windows, the second line is `.venv\Scripts\activate`, and `python3` is `python`.

**Recompute the final test:**

```bash
python -m sameowner.report results/test_predictions.csv.gz --group MAIN
```

You should see this near the top:

```text
MAIN GROUP: no fine in 3 years, no serious problem in 1 year: 7,501 rows, 382 new fines

Main comparison, TabPFN-Rel minus the official stars, inside each state: +30 (+18 to +46). SUCCESS
```

How to read the tables that follow:

- **score**: take one home later fined and one that was not. How often is the first ranked above the second? 0.5 is a coin
  flip, 1 is perfect.
- **in state**: homes later fined among the 10% ranked riskiest inside each state. This is our main measure.
- **overall**: the same, for the whole country at once.
- **(+18 to +46)**: the range that remains once luck is taken into account. If it includes zero, there is no clear winner.

For every group of homes and all the earlier dates, run `make results`. It takes longer.

## 3. Rebuild the data

This starts from the official CMS files and needs nothing from us. On our laptop, the two commands took about five minutes.

```bash
make data
make check
```

- `make data` downloads the 57 editions and builds the linked tables in `data/tables`. If the connection drops, run it again:
  it continues where it stopped.
- `make check` looks for leaks. For several dates, it hides every later file, rebuilds the tables, and requires each earlier
  row to be identical.

No `make`, on Windows for example? The [Makefile](../Makefile) lists the commands behind each name, such as
`python -m sameowner.fetch` then `python -m sameowner.build`.

**Explore the tables.** They are ordinary Parquet files, and each row carries the date it became public:

```python
import duckdb

print(duckdb.sql("""
    SELECT state, count(*) AS fines, round(avg(amount)) AS average_amount
    FROM 'data/tables/fines.parquet' JOIN 'data/tables/homes.parquet' USING (home_id)
    WHERE is_fine = 1 GROUP BY state ORDER BY fines DESC LIMIT 5"""))
```

## 4. Run the models

Rebuild the data first (level 3), then install the models. On a Mac, LightGBM also needs `brew install libomp`.

```bash
pip install -e ".[model]"
```

**The official stars and LightGBM** run on your computer, for five earlier dates:

```bash
python -m sameowner.backtest rivals
```

**TabPFN-Rel** runs on the servers of [Prior Labs](https://platform.priorlabs.ai), so the public tables are sent there. You need
an account and its token, saved in `TABPFN_TOKEN`:

```bash
export TABPFN_TOKEN="your token"
export OMP_NUM_THREADS=1
python -m sameowner.backtest tabpfn "all tables" --latest --days 2025-11-28
```

One run used about 50,000 tokens for us, and this command makes two.

**Test an idea of your own.** Take a table away and see what the ranking loses. This is how we found out that the owner matters
so little:

```bash
python -m sameowner.backtest tabpfn "no owners" --latest --days 2025-11-28
```

Replace `"no owners"` with `"no inspections"`, `"no own fines"`, `"no quarterly ratings"`, `"no chains"`, `"no other homes"` or
`"no fines anywhere"`. The predictions are saved in `data/pred`. To compare them, run a variant on all five dates (leave out
`--days`), then:

```bash
python -m sameowner.backtest save
python -m sameowner.report results/backtest_predictions.csv.gz --group MAIN
```

`save` replaces our saved predictions with yours. `git restore results` brings ours back.

**The final test** refuses to run here, because its date has already been scored. That is deliberate: a final test that can be
repeated is not final.

## Rebuild the demo and the pictures

After level 3, with Google Chrome installed:

```bash
pip install -e ".[demo]"
make demo
```

## Go further

The [technical appendix](appendix.md) covers the method, the rules fixed in advance and every number.
