"""Pure-Python parts of the rules (no database needed)."""

from datetime import datetime, timedelta

from rules.base import Detection, RuleSettings, dense_windows
from rules.priority import assign_priorities
from rules.r3_transfer_chain import _is_sub_chain

T0 = datetime(2026, 11, 1, 8, 0)


def events(*spec):
    return [{"who": who, "ts": T0 + timedelta(hours=h)} for who, h in spec]


def windows(evts, hours=24, minimum=3):
    return dense_windows(evts, lambda e: e["ts"], lambda e: e["who"], timedelta(hours=hours), minimum)


def test_three_distinct_actors_in_window_form_one_cluster():
    assert len(windows(events(("A", 0), ("B", 2), ("C", 5)))) == 1


def test_actors_too_far_apart_do_not_qualify():
    assert windows(events(("A", 0), ("B", 20), ("C", 30))) == []


def test_same_actor_repeated_is_counted_once():
    assert windows(events(("A", 0), ("A", 1), ("B", 2))) == []


def test_overlapping_windows_are_merged_into_one_episode():
    clusters = windows(events(("A", 0), ("B", 1), ("C", 2), ("D", 20), ("E", 30)))
    assert len(clusters) == 1 and {e["who"] for e in clusters[0]} == {"A", "B", "C", "D"}  # E is more than 24 h after B, C and D


def test_sub_chain_detection():
    assert _is_sub_chain(["t2", "t3", "t4"], ["t1", "t2", "t3", "t4"])
    assert not _is_sub_chain(["t1", "t3", "t4"], ["t1", "t2", "t3", "t4"])
    assert not _is_sub_chain(["t1", "t2"], ["t1", "t2"])


def detection(rule, size, accounts=(), devices=()):
    return Detection(rule, f"{rule}:{size}", "desc.", size, list(accounts), list(devices))


def test_priorities_follow_the_documented_table():
    d = assign_priorities([
        detection("R1", 3, ["A1"]), detection("R1", 4, ["A2"]),
        detection("R2", 3, ["A3"]), detection("R2", 5, ["A4"]),
        detection("R3", 3, ["A5"]), detection("R3", 4, ["A6"]),
    ], RuleSettings())
    assert [x.priority for x in d] == ["low", "medium", "low", "medium", "medium", "high"]


def test_entity_hit_by_several_rules_is_high_priority():
    r1 = detection("R1", 3, ["M1", "M2", "M3"], ["DEV1"])
    r3 = detection("R3", 3, ["S", "M1", "M2", "M3"])
    other = detection("R2", 3, ["X", "Y", "Z"])
    assign_priorities([r1, r3, other])
    assert r1.priority == "high" and r3.priority == "high" and other.priority == "low"
    assert r1.details["also_detected_by"] == ["R3"]


def test_thresholds_from_env():
    import pytest

    assert RuleSettings.from_env({}) == RuleSettings()
    s = RuleSettings.from_env({"R1_MIN_ACCOUNTS": "4", "R2_WINDOW_HOURS": " 48 ", "R3_MIN_TRANSFERS": ""})
    assert (s.r1_min_accounts, s.r2_window_hours, s.r3_min_transfers) == (4, 48, 3)
    with pytest.raises(ValueError, match="R1_MIN_ACCOUNTS must be a whole number"):
        RuleSettings.from_env({"R1_MIN_ACCOUNTS": "three"})
    with pytest.raises(ValueError, match="R2_MIN_SENDERS must be at least 2"):
        RuleSettings.from_env({"R2_MIN_SENDERS": "1"})
    with pytest.raises(ValueError, match="R3_MAX_TRANSFERS"):
        RuleSettings.from_env({"R3_MIN_TRANSFERS": "5", "R3_MAX_TRANSFERS": "4"})
