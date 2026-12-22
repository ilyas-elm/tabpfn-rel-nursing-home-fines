# Same Owner, Different Name

When a US nursing home is fined, the public list shows it months after the inspection. The home may share an owner
with other homes that were already fined, under different names.

**The question:** does knowing the owner's other homes warn us about a home whose own record looks clean?

Work in progress: the data, its checks and the results on earlier dates are here. The final test has not been run.

## Rebuild the data

Python 3.11 or 3.12.

```bash
pip install -e ".[dev]"
make data    # official CMS archives -> data/tables
make check   # rebuild without the later files and compare
make test
make results # recompute the results from the saved predictions, no account needed
```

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
