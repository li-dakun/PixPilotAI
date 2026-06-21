"""评分纯函数：等级分档阈值与单调性。"""

from __future__ import annotations

from pixpilot_engine.domain.scoring import grade_of


def test_grade_of_thresholds():
    assert grade_of(99) == "SSS+"
    assert grade_of(95) == "SSS"
    assert grade_of(90) == "SS"
    assert grade_of(85) == "S"
    assert grade_of(75) == "A"
    assert grade_of(60) == "B"
    assert grade_of(59) == "C"


def test_grade_of_monotonic():
    rank = {g: i for i, g in enumerate(["C", "B", "A", "S", "SS", "SSS", "SSS+"])}
    prev = -1
    for total in range(0, 101, 5):
        cur = rank[grade_of(total)]
        assert cur >= prev
        prev = cur
