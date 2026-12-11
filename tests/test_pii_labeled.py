from experiments.validate_pii_labeled import validate


def test_pii_labeled_follows_contract():
    errors, _, stats = validate()
    assert errors == []
    assert stats["rows"] > 0
