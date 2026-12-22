# Same Owner, Different Name

When a US nursing home is fined, the public list shows it months after the inspection. This project reads the linked
public records of about 15,000 homes and asks which ones will show a new fine in the next 180 days.

**The original question was the owner link:** does knowing the owner's other homes warn us about a home whose own record
looks clean? On earlier dates the answer is: barely. So the main comparison is now a wider one: among homes with a quiet
record, do the linked records point to future fines better than the official stars?

Work in progress: the data, its checks and the results on five earlier dates are here. The final test has not been run.

## Fixed before the final test

Written down before the test date was scored; the history of this file shows when.

- **Test date:** 5 June 2026, scored once. New fines are those first public in the following 180 days.
- **Main group:** homes with no fine or payment denial for an inspection of the past three years, and no serious problem
  (severity G or worse) found in the past year. It does not matter whether the owner has other homes.
- **Main comparison:** TabPFN-Rel on all the linked tables, plus each home's latest public values, against the official
  stars (fewest inspection stars first, ties split by overall stars).
- **Measure:** how many homes later fined are among the 10% ranked riskiest.
- **Success:** TabPFN-Rel catches more of them than the stars, and the whole 95% interval of the difference is above zero.
  The interval resamples whole owners.
- **Headline if it succeeds:** "Among nursing homes with a quiet record, linked public records find more future fines
  than the official stars." The number caught by each goes next to it.
- **Headline if it does not:** "On the final date, linked public records did not clearly beat the official stars."

Two more answers are given whatever they say, by the same rule: a difference counts only if its whole 95% interval is on
one side of zero.

- **Against LightGBM**, the strong rival, on a hand-made table with the same latest values and the other homes of the
  owner and chain (score, main group). If zero is inside the interval, we say "about as good", never "better".
- **The owner link**, our original question: TabPFN-Rel with and without the owner tables (score, main group). If zero is
  inside the interval, we say "the owner link adds nothing we can measure".

The results on the five earlier dates: `make results`.
## Rebuild the data

Python 3.11 or 3.12.

```bash
pip install -e ".[dev]"
make data    # official CMS archives -> data/tables
make check   # rebuild without the later files and compare
make test
make results # recompute the results from the saved predictions, no account needed
```

The predictions on earlier dates come from `python -m sameowner.backtest`. TabPFN-Rel runs on Prior Labs' servers and
needs an account (`pip install -e ".[model]"` and a token in `TABPFN_TOKEN`); the stars and LightGBM do not.

## How facts are dated

Every row carries the date of the first monthly CMS archive that shows it. CMS's own "Penalty Date" is the inspection
date, months before anyone outside could see the fine. `make check` hides all archives after a date, rebuilds every
table, and requires each earlier row to be identical.

What counts as a new fine:

- a changed amount is the same fine;
- a further fine for an inspection already fined in public is not new: in November 2025 CMS split about 700 old fines in two;
- weekly fines for missing Covid reports (June 2020 to early 2024) are kept in a separate table.

Owners are people or companies holding a share of the home. CMS changed its ownership form in the May 2026 edition and
many links disappeared that day, so the last list used is the one of 29 April 2026.

## Sources

- [CMS nursing home archives](https://data.cms.gov/provider-data/archived-data/nursing-homes), public domain.
- [careratings-open-data](https://github.com/watch-digital/careratings-open-data) (MIT) reads the CMS files across their
  renamed columns.
