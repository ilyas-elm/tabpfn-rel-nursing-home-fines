from __future__ import annotations

import numpy as np
import pandas as pd

from sameowner import owner_clue


def test_a_clue_already_in_the_own_record_disappears_and_a_new_one_stays():
    rng = np.random.default_rng(0)
    risk = rng.choice([0.05, 0.10, 0.20], 60_000)
    many = rng.random(60_000) < risk * 4  # owners with many fines hold the homes already at risk
    for extra, expected in [(1.0, 1.0), (1.5, 1.5)]:
        homes = pd.DataFrame({"new_fine": rng.random(60_000) < risk * np.where(many, extra, 1.0)})
        fined, one = homes.new_fine.to_numpy(float), np.ones(60_000)
        assert owner_clue.gap(fined, one, many, ~many, one) > expected * 1.2
        alike = owner_clue.gap(fined, owner_clue.usual_rate(homes, [pd.Series(risk)]), many, ~many, one)
        assert abs(alike - expected) < 0.12
