"""TabPFN-Rel on the linked tables, with or without the links between homes.

Everything here scores an earlier date: the package's inner split freezes the database on that day, so
nothing published later, and no test label, can reach the model.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import yaml

from .flat import TEST, VALIDATION

MODEL = "tabpfn-rel-client-2026-12-01"
WITHOUT = {
    "with owners": [],
    "owners without fines": ["owner_fines"],
    "without owners": ["owners", "owner_links", "owner_fines"],
}


def write_variant(variant: str, day: str, task_dir: Path, work: Path) -> Path:
    """Copy the task files, leaving out the tables this variant must not see, to score the given day."""
    if day >= TEST:
        raise PermissionError(f"{day} is the final test date; it is scored once, by the final run")
    database = yaml.safe_load((task_dir / "database.yaml").read_text())
    for name in WITHOUT[variant]:
        del database[name]
    task = yaml.safe_load((task_dir / "task.yaml").read_text()) | {"val_timestamp": day}
    folder = work / day / variant.replace(" ", "_")
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "database.yaml").write_text(yaml.safe_dump(database, sort_keys=False))
    (folder / "task.yaml").write_text(yaml.safe_dump(task, sort_keys=False))
    return folder / "task.yaml"


def validation_split(variant: str, tables: Path, day: str = VALIDATION, task_dir: Path = Path("task"), work: Path = Path("data/rel")):
    from tabpfn_rel import PredictiveContext

    context = PredictiveContext.from_yaml(write_variant(variant, day, task_dir, work), data_dir=tables)
    return context, context._source.inner_split()


def home_ids(context, labels: pd.DataFrame) -> pd.Series:
    """The package renumbers homes; give each row its CMS number back."""
    numbers = context._source._dataset.pkey_maps["homes"]
    return labels.home_id.map(pd.Series(numbers.index, index=numbers.to_numpy())).reset_index(drop=True)


def make_model(context, cache: Path, **overrides):
    from relarena_core.cache import resolve_cache_config
    from relarena_core.discovery import discover_models
    from relarena_core.registry import registry

    discover_models(refresh=False)
    config = dict(registry.search_space(MODEL).default_overrides) | overrides
    return registry.get(MODEL)(config, cache=resolve_cache_config(cache, on_miss="fill"),
                               run_identity=context._identity.for_phase("inner"))


def validation_features(variant: str, tables: Path, day: str = VALIDATION, cache: Path = Path("data/rel/cache")) -> dict[str, pd.DataFrame]:
    """The flat frames TabPFN-Rel builds from the links. Runs on this machine, needs no token."""
    from tabpfn_rel.features import FeaturePipeline

    context, split = validation_split(variant, tables, day)
    model = make_model(context, cache)
    model._depth, model._history_table = int(model.config["max_depth"]), split.train_table
    pipeline = FeaturePipeline(model.config)
    train = pipeline.fit_transform(model._dfs(context.task, split.db_state, split.train_table), context.task, split.train_table, split.db_state)
    val = pipeline.transform(model._dfs(context.task, split.db_state, split.eval_table), context.task, split.eval_table, split.db_state)
    labels = {}
    for name, table in [("train_labels", split.train_table), ("val_labels", split.eval_target)]:
        labels[name] = table.df.reset_index(drop=True).assign(home_id=home_ids(context, table.df))
    return {"train": train, "val": val, **labels}


def validation_predictions(variant: str, tables: Path, day: str = VALIDATION, seed: int = 0,
                           cache: Path = Path("data/rel/cache"), **overrides) -> pd.DataFrame:
    """Fit on the dates before `day` and predict `day` through the hosted API. Uses tokens."""
    context, split = validation_split(variant, tables, day)
    model = make_model(context, cache, **overrides)
    model.fit(context.task, split.db_state, split.train_table, None, seed=seed)
    prediction = model.predict(context.task, split.db_state, split.eval_table)
    return pd.DataFrame({"home_id": home_ids(context, split.eval_table.df), "prediction": prediction})
