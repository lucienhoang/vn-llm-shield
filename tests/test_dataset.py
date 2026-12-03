import pytest

from experiments.validate_holdout import TEST, check_holdout
from experiments.validate_prompts import validate


def test_prompts_eval_is_valid():
    errors, rows = validate()
    assert errors == []
    assert len(rows) > 0


@pytest.mark.skipif(not TEST.exists(), reason="holdout file not added yet")
def test_holdout_is_valid_and_disjoint_from_training():
    assert check_holdout() == []
