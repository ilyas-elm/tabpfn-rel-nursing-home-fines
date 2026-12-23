from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from sameowner import final, flat, relational, score


def test_no_training_label_reaches_the_scored_day():
    for day, train_days in final.SCHEDULE.items():
        last_label = pd.Timestamp(train_days[-1]) + pd.Timedelta(days=flat.WINDOW_DAYS)
        assert last_label <= pd.Timestamp(day)
        assert set(pd.to_datetime(train_days).to_series().diff().dt.days.dropna()) == {
            float(flat.WINDOW_DAYS)
        }


def test_a_scored_date_cannot_be_scored_again(tmp_path):
    done = tmp_path / "test_predictions.csv.gz"
    done.touch()
    with pytest.raises(SystemExit):
        final.run(flat.TEST, tmp_path, done)


def test_exploration_cannot_open_the_test_date(tmp_path):
    with pytest.raises(PermissionError):
        relational.earlier(flat.TEST, tmp_path)


def test_gain_interval_sees_a_real_gain_and_no_gain():
    rng = np.random.default_rng(0)
    y = rng.integers(0, 2, 4000)
    df = pd.DataFrame(
        {
            "date": "d",
            "new_fine": y,
            "state": rng.choice(["TX", "NY"], 4000),
            "owner_group": rng.integers(0, 800, 4000).astype(str),
            "a": rng.normal(size=4000),
        }
    )
    df["b"], df["same"] = df.a + y, df.a
    level, gain = score.compare(df, ["a", "b", "same"], [("a", "b"), ("a", "same")], draws=100)
    assert level.score[0] == pytest.approx(score.auroc(y, df.a.to_numpy()))
    assert level.overall[1] == y[np.argsort(-df.b.to_numpy())[:400]].sum()
    assert gain.score_low[0] > 0.1 and gain.overall_low[0] > 0 and gain.in_state_low[0] > 0
    assert (gain.iloc[1, 2:] == 0).all()


def test_homes_tied_at_the_cut_count_for_their_average():
    y, same = np.array([1.0, 0, 0, 0, 1, 0, 0, 0, 0, 0]), np.zeros(10)
    ranks = score.rank_within(same, np.zeros(10, dtype=int))
    assert score.weighted_caught(y, *ranks, np.ones(10)) == pytest.approx(0.2)


def test_the_riskiest_tenth_is_taken_inside_each_state():
    # Twenty homes in each of two states. All the high predictions are in the second one, all the fines in the first.
    state = np.repeat([0, 1], 20)
    p = np.concatenate([np.linspace(0, 0.4, 20), np.linspace(0.6, 1, 20)])
    y = np.zeros(40)
    y[[18, 19, 5]] = 1
    everywhere = score.rank_within(p, np.zeros(40, dtype=int))
    assert score.weighted_caught(y, *everywhere, np.ones(40)) == 0
    assert score.weighted_caught(y, *score.rank_within(p, state), np.ones(40)) == pytest.approx(2)


def test_a_dropped_connection_is_retried_and_finished_runs_are_kept(tmp_path):
    calls = []

    def run():
        calls.append(1)
        if len(calls) == 1:
            raise ConnectionError
        return pd.Series([0.1, 0.9])

    path = tmp_path / "runs" / "a_0.parquet"
    first = relational.stored_run(path, run, (ConnectionError,), wait=0)
    again = relational.stored_run(path, run, (ConnectionError,), wait=0)
    assert len(calls) == 2 and first.equals(again)
    with pytest.raises(ConnectionError):
        relational.stored_run(
            tmp_path / "b.parquet",
            lambda: (_ for _ in ()).throw(ConnectionError()),
            (ConnectionError,),
            tries=2,
            wait=0,
        )
    assert not (tmp_path / "b.parquet").exists()
