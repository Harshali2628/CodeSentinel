import pytest
from uploads.Zombieee import *


def test_empty_zombie_list_zero_bullets():
    assert can_survive([], 0) == "YES"


def test_empty_zombie_list_positive_bullets():
    assert can_survive([], 5) == "YES"


def test_empty_zombie_list_negative_bullets():
    assert can_survive([], -1) == "NO"


def test_single_zombie_exact_bullets():
    # z = 1 -> cost = (1 % 2) + (1 // 2) = 1
    assert can_survive([1], 1) == "YES"


def test_single_zombie_insufficient_bullets():
    # z = 1 -> cost = 1, bullets = 0
    assert can_survive([1], 0) == "NO"


def test_single_zombie_even_value():
    # z = 2 -> cost = (2 % 2) + (2 // 2) = 1
    assert can_survive([2], 1) == "YES"
    assert can_survive([2], 0) == "NO"


def test_single_zombie_zero_value():
    # z = 0 -> cost = (0 % 2) + (0 // 2) = 0
    assert can_survive([0], 0) == "YES"


def test_multiple_zombies_exact_bullets():
    # [1, 2, 3] -> costs: 1 + 1 + 2 = 4
    assert can_survive([1, 2, 3], 4) == "YES"


def test_multiple_zombies_insufficient_by_one_bullet():
    # [1, 2, 3] -> costs: 4, bullets: 3
    assert can_survive([1, 2, 3], 3) == "NO"


def test_multiple_zombies_more_than_enough_bullets():
    # [2, 4, 6] -> costs: 1 + 2 + 3 = 6, bullets: 10
    assert can_survive([2, 4, 6], 10) == "YES"


def test_all_zero_zombies():
    assert can_survive([0, 0, 0, 0], 0) == "YES"


def test_large_zombie_health():
    # z = 100 -> cost: 0 + 50 = 50
    # z = 101 -> cost: 1 + 50 = 51
    # total cost = 101
    assert can_survive([100, 101], 101) == "YES"
    assert can_survive([100, 101], 100) == "NO"


@pytest.mark.parametrize(
    "arr, b, expected",
    [
        ([5], 3, "YES"),       # cost = 1 + 2 = 3
        ([5], 2, "NO"),
        ([4, 5], 5, "YES"),    # costs = 2 + 3 = 5
        ([4, 5], 4, "NO"),
        ([7, 8, 9], 15, "YES"), # costs: 4 + 4 + 5 = 13
        ([7, 8, 9], 12, "NO"),
    ],
)
def test_parametrized_cases(arr, b, expected):
    assert can_survive(arr, b) == expected