from silsila.simulate import compare, neighbourhood, play


def test_the_same_seed_gives_the_same_result():
    people = neighbourhood(4, 50)
    assert play(people, 0.2, 1, 6, True) == play(people, 0.2, 1, 6, True)


def test_results_say_they_are_simulated():
    assert compare(size=20, neighbourhoods=2, dropouts=(0.1,))["simulated"] is True


def test_nobody_is_helped_when_everyone_drops_out():
    assert play(neighbourhood(1, 40), 1.0, 1, 6, True) == {"warmer": 0, "outside": 0}
