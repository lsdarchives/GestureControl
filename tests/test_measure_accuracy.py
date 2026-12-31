from collections import Counter

from measure_accuracy import table

from gesture_control.hand_shapes import Sign


def test_the_table_shows_accuracy_and_the_most_common_mistake():
    results = {
        Sign.PALM: Counter({Sign.PALM: 9, None: 1}),
        Sign.ROCK: Counter({Sign.ROCK: 5, Sign.UNKNOWN: 1, Sign.PHONE: 4}),
        Sign.FIST: Counter({Sign.FIST: 10}),
    }

    assert table(results).splitlines()[2:] == [
        "| Palm | 90% | No hand (10%) |",
        "| Rock | 50% | Phone (40%) |",
        "| Fist | 100% | - |",
        "| **All signs** | **80%** | |",
    ]


def test_a_sign_without_readings_is_not_counted_as_wrong():
    assert "| Palm | not measured | - |" in table({Sign.PALM: Counter()})
