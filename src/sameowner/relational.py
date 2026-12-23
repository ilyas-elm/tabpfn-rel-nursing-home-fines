"""TabPFN-Rel on the linked tables, whole or with one table removed, with or without each home's latest values.

`predict_earlier` scores an earlier date: the package's inner split freezes the database on that day, so nothing
published later, and no test label, can reach the model. `predict_final` follows the package's final fit instead: learn
from every date before the scored one, with the database frozen on the scored day.
"""

from __future__ import annotations

import hashlib
import os
import time
from collections.abc import Callable
from pathlib import Path

import pandas as pd
import yaml

from . import flat

MODEL = "tabpfn-rel-client-2026-12-01"
# Tables cut in each variant. "history" is the package's own table of each home's past answers, which are past fines.
CUTS = {
    "all tables": [],
    "no inspections": ["inspection_problems", "serious_problems"],
    "no own fines": ["fines", "history"],
    "no quarterly ratings": ["home_quarters"],
    "no chains": ["chains", "chain_links", "chain_fines"],
    "no owners": ["owners", "owner_links", "owner_fines"],
    "no other homes": ["chains", "chain_links", "chain_fines", "owners", "owner_links", "owner_fines"],
    "no fines anywhere": ["fines", "history", "owner_fines", "chain_fines"],
}
# Latest values that come from a table and leave with it.
LATEST_FROM = {
    "home_quarters": "latest_rating_",
    "fines": "latest_fine_",
    "inspection_problems": "latest_inspection_",
    "serious_problems": "latest_serious_",
}


def write_task(folder: Path, dates: dict[str, str], task_dir: Path = Path("task")) -> Path:
    task = yaml.safe_load((task_dir / "task.yaml").read_text()) | dates
    folder.mkdir(parents=True, exist_ok=True)
    for name, text in [
        ("database.yaml", (task_dir / "database.yaml").read_text()),
        ("task.yaml", yaml.safe_dump(task, sort_keys=False)),
    ]:
        draft = folder / f"{name}.{os.getpid()}"
        draft.write_text(text)
        draft.replace(folder / name)  # in one step, so that two runs side by side never read half a file
    return folder / "task.yaml"


def data_version(tables: Path) -> str:
    """A fingerprint of the tables' content. Without it the package would reuse stored features after a rebuild."""
    digest = hashlib.blake2s(digest_size=8)
    for path in sorted(tables.glob("[a-z]*.parquet")):
        digest.update(path.name.encode() + path.read_bytes())
    return digest.hexdigest()


def home_ids(context, rows: pd.DataFrame) -> pd.Series:
    """The package renumbers homes; give each row its CMS number back."""
    numbers = context._source._dataset.pkey_maps["homes"]
    return rows.home_id.map(pd.Series(numbers.index, index=numbers.to_numpy())).reset_index(drop=True)


def cut_tables(db, names: list[str]):
    """The database without these tables. The answers were computed before, so they do not change."""
    return type(db)({name: table for name, table in db.table_dict.items() if name not in names})


def make_model(context, con, variant: str, latest: bool, cache: Path, phase: str = "inner"):
    """The hosted recipe, untouched, plus the two things this comparison needs: table cuts and latest values."""
    from relarena_core.cache import resolve_cache_config
    from relarena_core.discovery import discover_models
    from relarena_core.registry import registry

    discover_models(refresh=False)
    cuts = CUTS[variant]
    dropped = tuple(LATEST_FROM[name] for name in cuts if name in LATEST_FROM)

    class Model(registry.get(MODEL)):
        def _dfs(self, task, db, table):
            if "history" in cuts:
                self._history_table = None
            features = super()._dfs(task, db, table)
            if not latest:
                return features
            rows = pd.DataFrame(
                {
                    "home_id": home_ids(context, table.df),
                    "day": table.df[task.time_col].astype(str).str[:10].to_numpy(),
                }
            )
            parts = [flat.latest_values(con, day).assign(day=day) for day in rows.day.unique()]
            extra = rows.merge(
                pd.concat(parts), how="left", on=["home_id", "day"], validate="1:1", indicator=True
            )
            if len(features) != len(extra) or (extra._merge != "both").any():
                raise ValueError("Some homes were not matched to their latest values")
            extra = extra[
                [c for c in extra if c.startswith("latest_") and not (dropped and c.startswith(dropped))]
            ]
            return pd.concat([features, extra.astype("float64").set_axis(features.index)], axis=1)

    config = dict(registry.search_space(MODEL).default_overrides)
    folder = cache / variant.replace(
        " ", "_"
    )  # one feature cache per variant, so that none can read another's
    return Model(
        config,
        cache=resolve_cache_config(folder, on_miss="fill"),
        run_identity=context._identity.for_phase(phase),
    )


def earlier(day: str, tables: Path, work: Path = Path("data/rel")):
    if day >= flat.TEST:
        raise PermissionError(f"{day} is the final test date; it is scored once, by the final run")
    from tabpfn_rel import PredictiveContext

    context = PredictiveContext.from_yaml(
        write_task(work / day, {"val_timestamp": day}), data_dir=tables, data_version=data_version(tables)
    )
    return context, context._source.inner_split()


def features_earlier(
    day: str, variant: str, latest: bool, tables: Path, cache: Path = Path("data/rel/cache")
) -> dict[str, pd.DataFrame]:
    """The columns the model would receive. Runs on this machine and needs no token."""
    from tabpfn_rel.features import FeaturePipeline

    context, split = earlier(day, tables)
    model, db = (
        make_model(context, flat.connect(tables), variant, latest, cache),
        cut_tables(split.db_state, CUTS[variant]),
    )
    model._depth, model._history_table = int(model.config["max_depth"]), split.train_table
    pipeline = FeaturePipeline(model.config)
    train = pipeline.fit_transform(
        model._dfs(context.task, db, split.train_table), context.task, split.train_table, db
    )
    return {
        "train": train,
        "test": pipeline.transform(
            model._dfs(context.task, db, split.eval_table), context.task, split.eval_table, db
        ),
    }


def predict_earlier(
    day: str, variant: str, latest: bool, seed: int, tables: Path, cache: Path = Path("data/rel/cache")
) -> pd.DataFrame:
    """Learn from the dates before `day` and predict `day` through the hosted model. Uses tokens."""
    context, split = earlier(day, tables)
    model, db = (
        make_model(context, flat.connect(tables), variant, latest, cache),
        cut_tables(split.db_state, CUTS[variant]),
    )
    model.fit(context.task, db, split.train_table, None, seed=seed)
    return pd.DataFrame(
        {
            "home_id": home_ids(context, split.eval_table.df),
            "prediction": model.predict(context.task, db, split.eval_table),
        }
    )


def stored_run(
    path: Path,
    run: Callable[[], pd.Series],
    transient: tuple[type[Exception], ...],
    tries: int = 4,
    wait: float = 20,
) -> pd.Series:
    """Run once and keep the result, trying again if the connection drops. A restart reads finished runs back."""
    if path.exists():
        return pd.read_parquet(path)["prediction"]
    for attempt in range(1, tries + 1):
        try:
            result = run()
            break
        except transient as error:
            if attempt == tries:
                raise
            print(f"{path.stem}: {type(error).__name__}, trying again", flush=True)
            time.sleep(wait * attempt)
    path.parent.mkdir(parents=True, exist_ok=True)
    result.rename("prediction").to_frame().to_parquet(path.with_suffix(".part"), index=False)
    path.with_suffix(".part").replace(path)
    return result.rename("prediction")


def predict_final(
    day: str,
    train_days: list[str],
    variants: list[tuple[str, bool]],
    seeds: int,
    tables: Path,
    work: Path = Path("data/rel"),
) -> pd.DataFrame:
    """One averaged prediction per (variant, latest) pair, in columns numbered as given. Uses tokens."""
    import httpx
    from relarena_core.dataset import concat_tables
    from tabpfn_rel import PredictiveContext

    dates = {"val_timestamp": train_days[-1], "test_timestamp": day}
    context = PredictiveContext.from_yaml(
        write_task(work / f"final_{day}", dates), data_dir=tables, data_version=data_version(tables)
    )
    split = context._source.outer_split()
    train = concat_tables(split.train_table, split.val_table)
    used = sorted({str(t)[:10] for t in train.df[context.task.time_col].unique()})
    if used != sorted(train_days):
        raise ValueError(f"TabPFN-Rel would learn from {used}, not from {train_days}")
    out = pd.DataFrame({"home_id": home_ids(context, split.eval_table.df)})
    con = flat.connect(tables)
    folder = work / f"final_{day}" / data_version(tables)
    for i, (variant, latest) in enumerate(variants):
        db = cut_tables(split.db_state, CUTS[variant])

        def run(seed: int, variant=variant, latest=latest, db=db) -> pd.Series:
            model = make_model(context, con, variant, latest, work / "cache", phase="outer")
            model.fit(context.task, db, train, None, seed=seed)
            return pd.Series(model.predict(context.task, db, split.eval_table))

        name = f"{variant.replace(' ', '_')}{'_latest' if latest else ''}"
        runs = [
            stored_run(
                folder / f"{name}_{seed}.parquet", lambda seed=seed: run(seed), (httpx.TransportError,)
            )
            for seed in range(seeds)
        ]
        out[i] = pd.concat(runs, axis=1).mean(axis=1)
    return out
