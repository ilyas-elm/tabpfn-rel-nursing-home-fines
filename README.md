# Same Owner, Different Name

![The demo: a nursing home with a quiet record, its owner's other homes, how it was ranked on 5 June 2026, and what happened six months later. One ranking was right, one was wrong, then the overall result.](docs/demo.gif)

The animation is a recording of the [demo page](docs/index.html), one file that opens in any browser: pick a home with a
quiet record, see its owner's other homes, then what happened. Its 12 examples were drawn at random, and the ranking is
wrong in six of them. No home and no owner is named.

When a US nursing home is fined, the public list shows it months after the inspection. This project reads the linked
public records of about 15,000 homes and asks which ones will show a new fine in the next 180 days.

**The original question was the owner link:** does knowing the owner's other homes warn us about a home whose own record
looks clean? On earlier dates the answer was: barely. So the main comparison became a wider one: among homes with a quiet
record, do the linked records point to future fines better than the official stars?

**The answer, on a date scored once:**

- Yes. Among nursing homes with a quiet record, linked public records find more future fines than the official stars, even
  inside each state: 81 of 382, against 51 for the stars. LightGBM on a careful hand-made table finds 76, about as good.
- The owner link improves the ranking a little, but does not find more homes.
- The home's own inspections and ratings do nearly all the work.

## The final test

5 June 2026, scored once, under the rules in the next section. 7,501 homes with a quiet record; 382 of them had a new fine
made public in the following 180 days.

| Ranking | Caught inside each state | Caught, whole country | Score |
|---|---|---|---|
| Official stars | 51 | 51 | 0.574 |
| LightGBM, hand-made table with the other homes and the same latest values | 76 | 89 | 0.668 |
| **TabPFN-Rel, linked tables + latest values** | **81** | **86** | **0.668** |
| TabPFN-Rel, the same without the owner tables | 83 | 87 | 0.660 |

"Caught" counts the homes later fined among the 10% ranked riskiest. The score is the chance that a home later fined is
ranked above one that is not; 0.5 is a coin flip.

- **Main comparison:** 30 more homes caught than with the stars, 95% interval +18 to +46. A success by the rule below.
- **Against LightGBM:** 5 more homes, −9 to +19; score −0.0005, −0.0150 to +0.0123. About as good.
- **The owner link:** the score gains 0.0072, +0.0033 to +0.0111, so by the rule below it counts. It is small: the number
  of homes caught does not move (2 fewer, −8 to +8), LightGBM gains nothing from the owner's homes, and running the same
  model again shifts the score by up to 0.008.

**Where it did not help.** Among all 14,739 homes, including those with a recent fine, LightGBM ranks better than
TabPFN-Rel: 0.812 against 0.802, a gap of 0.0099 (0.0049 to 0.0150). Among quiet homes, every ranking here
misses at least three in four of the homes later fined.

## Fixed before the final test

Written down before the test date was scored; the history of this file shows when. Kept as it was.

- **Test date:** 5 June 2026, scored once. New fines are those first public in the following 180 days.
- **Main group:** homes with no fine or payment denial for an inspection of the past three years, and no serious problem
  (severity G or worse) found in the past year. It does not matter whether the owner has other homes.
- **Main comparison:** TabPFN-Rel on all the linked tables, plus each home's latest public values, against the official
  stars (fewest inspection stars first, ties split by overall stars).
- **Measure:** how many homes later fined are among the 10% ranked riskiest **inside each state**. States fine at very
  different rates, and CMS grades the inspection stars on a curve within each state. Comparing across states would
  reward a model for knowing the state and punish the stars for a job they were not made for.
- **Success:** TabPFN-Rel catches more of them than the stars, and the whole 95% interval of the difference is above zero.
  The interval resamples whole owners.
- **Headline if it succeeds:** "Among nursing homes with a quiet record, linked public records find more future fines
  than the official stars, even inside each state." The number caught by each goes next to it, and so does LightGBM's.
- **Headline if it does not:** "On the final date, linked public records did not clearly beat the official stars inside
  each state."

Two more answers are given whatever they say, by the same rule: a difference counts only if its whole 95% interval is on
one side of zero.

- **Against LightGBM**, the strong rival, on a hand-made table with the same latest values and the other homes of the
  owner and chain (score, main group). If zero is inside the interval, we say "about as good", never "better".
- **The owner link**, our original question: TabPFN-Rel with and without the owner tables (score, main group). If zero is
  inside the interval, we say "the owner link adds nothing we can measure".

## On five earlier dates

From December 2023 to November 2025, each scored by learning only from the dates before it. The main group has 34,370
rows (a home can appear on several dates) and 1,927 new fines.

| Ranking | Caught inside each state | Caught, whole country | Score |
|---|---|---|---|
| Official stars | 346 | 324 | 0.606 |
| LightGBM, hand-made table with the other homes and the same latest values | 428 | 497 | 0.697 |
| TabPFN-Rel, linked tables | 371 | 459 | 0.691 |
| **TabPFN-Rel, linked tables + latest values** | **425** | **502** | **0.703** |

- **Against the stars, inside each state:** 79 more homes caught, 95% interval +42 to +108. By date: +3, +20, +26, +31, +1.
  Across the whole country it is 178 more (+133 to +225): more than half of that came from knowing which states fine more.
- **Against LightGBM, inside each state:** 3 fewer, −32 to +26. The score is ahead by 0.006, +0.0004 to +0.0118. About
  as good.
- **Latest values:** TabPFN-Rel summarises each home's whole history (count, average, highest, lowest) and cannot see the
  latest value. Adding the last public row of each of the home's own tables brings 54 more homes inside each state,
  +17 to +70.

What each linked table brings, by removing one at a time, with its latest values:

| Removed | Score lost | 95% interval | Fewer caught inside each state | 95% interval |
|---|---|---|---|---|
| Inspections | 0.0219 | 0.0155 to 0.0279 | 47 | 16 to 77 |
| Ratings and staffing | 0.0163 | 0.0113 to 0.0216 | 34 | −1 to 56 |
| Own fines | 0.0031 | 0.0010 to 0.0053 | 14 | −6 to 33 |
| Owners and their fines | 0.0020 | 0.0006 to 0.0033 | 1 | −13 to 20 |
| Chains and their fines | 0.0000 | −0.0012 to 0.0011 | −5 | −15 to 13 |

The home's own records do nearly all the work. The owner link moves the score a little, too little to change who gets
flagged. By definition nobody in this group has a recent fine, so the small loss for "own fines" says nothing about
homes that were fined lately.

`make results` recomputes all of this, with more groups, from the saved predictions.
## Rebuild the data

Python 3.11 or 3.12.

```bash
pip install -e ".[dev]"
make data    # official CMS archives -> data/tables
make check   # rebuild without the later files and compare
make test
make results # recompute the results from the saved predictions, no account needed
make demo    # rebuild the demo page and its animation: pip install -e ".[demo]", and Google Chrome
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
