"""Numerical checks use artificial values; never open empirical test outcomes."""
import math

import numpy as np
import pytest

from spy_volatility.workflows.reserved_test import metrics, window_values


def test_error_units_and_bias_are_not_percentage_accuracy():
    scores = metrics([.014, .008], [.01, .01])
    assert scores["n"] == 2
    assert scores["mae_pp"] == pytest.approx(.3)
    assert scores["rmse_pp"] == pytest.approx(math.sqrt(.1))
    assert scores["bias_pp"] == pytest.approx(.1)


@pytest.mark.parametrize("prediction, target", [([], []), ([.01], [.01, .02]),
                                                ([float("nan")], [.01]), ([.01], [float("inf")])])
def test_invalid_metric_samples_are_rejected(prediction, target):
    with pytest.raises(ValueError):
        metrics(prediction, target)


def test_next_five_returns_change_only_the_target():
    returns = np.array([.001, -.002, .003, -.004, .005] * 5)
    prices = (100 * np.exp(np.r_[0, np.cumsum(returns)])).tolist()
    original = window_values(prices, 20)
    assert original[-1] == pytest.approx(np.std(returns[20:25], ddof=1))
    assert original[1] == pytest.approx(np.std(returns[15:20], ddof=1))
    assert original[4] == pytest.approx(sum(returns[15:20]))
    prices[-1] *= 1.1
    changed = window_values(prices, 20)
    assert changed[:5] == original[:5]
    assert changed[-1] != original[-1]
    with pytest.raises(ValueError, match="Incomplete"):
        window_values(prices, 21)
