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
            "owner_group": rng.integers(0, 800, 4000).astype(str),
            "a": rng.normal(size=4000),
        }
    )
    df["b"], df["same"] = df.a + y, df.a
    level, gain = score.compare(df, ["a", "b", "same"], [("a", "b"), ("a", "same")], draws=100)
    assert level.score[0] == pytest.approx(score.auroc(y, df.a.to_numpy()))
    assert level.caught[1] == y[np.argsort(-df.b.to_numpy())[:400]].sum()
    assert gain.score_low[0] > 0.1 and gain.caught_low[0] > 0
    assert (gain.iloc[1, 2:] == 0).all()


def test_homes_tied_at_the_cut_count_for_their_average():
    y, same = np.array([1.0, 0, 0, 0, 1, 0, 0, 0, 0, 0]), np.zeros(10)
    assert score.weighted_caught(y, *score.presort(same), np.ones(10)) == pytest.approx(0.2)
