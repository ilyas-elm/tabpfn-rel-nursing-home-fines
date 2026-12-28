# Technical appendix

The method and every number behind the [README](../README.md). To run the project yourself, follow the
[tutorial](tutorial.md).

**On this page:** [the question](#the-question) · [the data](#the-data) · [how facts are dated](#how-facts-are-dated) ·
[the models](#the-models) · [fixed before the final test](#fixed-before-the-final-test) ·
[the final test](#the-final-test) · [five earlier dates](#on-five-earlier-dates) ·
[why the owner barely helped](#why-the-owner-barely-helped) · [limits](#limits) ·
[where the README's other figures come from](#where-the-readmes-other-figures-come-from)

## The question

For each home and date: will a new fine first become public in the following 180 days? Everything public on the date may be
used, and nothing later.

The original question was the owner link: does knowing the owner's other homes warn us about a home whose own record looks
clean? On earlier dates the answer was "barely". So before the final test the main comparison became a wider one: among homes
with a quiet record, do the linked records point to future fines better than the official stars?

## The data

57 editions of the CMS nursing home archives, from 27 January 2022 to 2 December 2026, become these linked tables
([task/database.yaml](../task/database.yaml)):

| Table | Rows | Linked to |
|---|---|---|
| Homes | 15,456 | |
| Quarterly ratings and staffing | 298,136 | home |
| Inspection problems | 928,278 | home |
| Serious problems (severity G or worse, also in the table above) | 53,543 | home |
| Fines and payment denials | 44,052 | home |
| Owners | 16,107 | |
| Owner links | 79,772 | home, owner |
| Fines copied to owners | 157,073 | owner |
| Chains | 902 | |
| Chain links | 33,827 | home, chain |
| Fines copied to chains | 14,335 | chain |

**Fines are copied to owners and chains.** TabPFN-Rel follows at most four links. Home, owner, other home, fine is too long a
path, so each fine is copied to the owners and the chain its home had on the day the fine became public.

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

## The models

All of them learn from the same homes, dates and answers. For the final test, that is seven earlier dates, about six months apart.

- **Official stars:** fewest inspection stars first, ties split by overall stars.
- **LightGBM:** one row per home and date, with 108 columns prepared by hand: 44 on the home and its state, 24 on the owner's
  other homes, 21 on the chain's other homes, and the 19 latest public values described below. Average of five runs.
- **TabPFN-Rel** 0.0.7, hosted recipe `client-2026-12-01`, left as it is. It summarises each home's whole history (count,
  average, highest, lowest) and cannot see the latest value. So it also gets the same 19 columns: the last public row of each of
  the home's own tables. Average of three runs in the final test, two on the earlier dates.

Intervals are 95% and resample whole owners, because homes of one owner are not independent.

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

**Where it did not help.** Among all 14,739 homes, including those with a recent fine, LightGBM ranks better than TabPFN-Rel:
0.812 against 0.802, a gap of 0.0099 (0.0049 to 0.0150). Among quiet homes, every ranking here misses at least three in four of
the homes later fined.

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

## Why the owner barely helped

This was done after the final test, to explain its result, on the five earlier dates only. It changes no figure above.

We compare quiet homes whose owner had over 30% of its other homes fined in the past year (6,879 rows, 8.5% with a new fine)
with those whose owner had none (4,355 rows, 5.0%). How many times more often did a new fine follow?

| Comparing | Times more often | 95% interval |
|---|---|---|
| Any quiet homes | 1.71 | 1.44 to 2.03 |
| Homes in the same state, on the same date | 1.40 | 1.18 to 1.66 |
| Homes with the same risk on their own record, by TabPFN-Rel | 1.07 | 0.91 to 1.25 |
| Homes with the same risk on their own record, by LightGBM | 1.09 | 0.93 to 1.27 |

The clue is real, but most of it is already in the home's own record and its state. What remains is too small to tell from zero.
Also, for 32% of quiet homes no other home with the same owner is known.

"The same risk" means the same twentieth of the ranking on that date, by a model that sees no other home. This shows what goes
together, not what causes a fine. After `make data`, `python -m sameowner.owner_clue` recomputes the table.

## Limits

- One final date and one window of 180 days.
- The model learns what becomes a public fine. That depends on inspection and enforcement, which differ by state, and says
  nothing direct about care.
- Ownership is what homes declare to CMS, and it may be incomplete. The last list used is five weeks older than the final date.
- TabPFN-Rel runs on Prior Labs' servers. A new version of the hosted model could give slightly different predictions; the
  ones behind every number here are saved in [results/](../results).

## Where the README's other figures come from

The demo and its 12 examples: [src/sameowner/demo.py](../src/sameowner/demo.py) explains how they were drawn. The pictures:
[src/sameowner/pictures.py](../src/sameowner/pictures.py).

Two figures need the rebuilt tables (`make data`): 203 of the 382 homes had already had the inspection behind a new fine on
5 June 2026, and half of all fines take 150 days or more to become public.

```python
import duckdb

print(duckdb.sql("""
    SELECT count(DISTINCT f.home_id) AS already_inspected
    FROM 'data/tables/fines.parquet' f
    JOIN read_csv('results/test_predictions.csv.gz', types = {'home_id': 'VARCHAR'}) t USING (home_id)
    WHERE t.quiet = 1 AND f.is_fine = 1 AND f.inspected_date <= DATE '2026-06-05'
      AND f.public_date > DATE '2026-06-05' AND f.public_date <= DATE '2026-06-05' + INTERVAL 180 DAY"""))
print(duckdb.sql("SELECT median(days_to_public) AS days FROM 'data/tables/fines.parquet' WHERE is_fine = 1"))
```
