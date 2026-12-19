from backend.graph.numbers import unsupported_numbers, written_numbers

EVIDENCE = {"rows": [{"load_factor": 0.8712, "enplanements": 21_400_123, "score": 76.04}],
            "note": "Long-haul = over 3,000 miles"}


def test_rounding_and_rescaling_are_allowed():
    text = "<b>BOS scores {1:76}</b>: load factor 87%, 21.4M boardings, over 3,000 miles."
    assert unsupported_numbers([text], EVIDENCE) == []


def test_invented_number_is_caught():
    assert unsupported_numbers(["Load factor is 91%."], EVIDENCE) == ["91%"]


def test_computed_difference_is_caught():
    # 87% - 80% = 7 points would be the model doing arithmetic; 7 is a small count and
    # ignored, but a computed 9.3 is not.
    assert unsupported_numbers(["about 9.3 points higher"], EVIDENCE) == ["9.3"]


def test_years_and_small_counts_ignored():
    assert written_numbers("3 airports from 2019 to 2025") == []


def test_a_decline_written_without_its_sign_is_supported():
    assert unsupported_numbers(["boardings are down 19.6% since 2019"], {"pax_growth": -0.1956}) == []


def test_dataset_names_are_not_numbers():
    assert written_numbers("from BTS T-100 data") == []
