"""Limits with a fixed clock and made-up values: no server, no API call."""

import json
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest

from homerag.config import LimitsConfig
from homerag.limits import (
    Spend,
    UsageLedger,
    check,
    read_spend,
    reopens,
    visitor_address,
    visitor_key,
)

CFG = LimitsConfig(
    _env_file=None,
    daily_budget_usd=1.0,
    total_budget_usd=3.0,
    visitor_questions_per_day=3,
    visitor_questions_per_minute=2,
    max_question_chars=50,
)
NOW = datetime(2026, 12, 1, 21, 30, tzinfo=UTC)
IP = "203.0.113.7"


def ledger(tmp_path: Path, cfg: LimitsConfig = CFG) -> UsageLedger:
    return UsageLedger(tmp_path / "usage" / "ledger.json", cfg)


def test_a_question_within_every_limit_is_admitted() -> None:
    assert check("How long is base?", Spend(), [], NOW, CFG) is None


@pytest.mark.parametrize(
    ("spend", "asked", "question", "limit"),
    [
        (Spend(total_usd=3.0), [], "q", "ended"),
        (Spend(1.0, {"2026-12-01": {"cost_usd": 1.0, "questions": 50}}), [], "q", "daily_budget"),
        (Spend(), [], "x" * 51, "too_long"),
        (Spend(), [NOW - timedelta(hours=h) for h in (1, 2, 3)], "q", "visitor_day"),
        (Spend(), [NOW - timedelta(seconds=s) for s in (5, 30)], "q", "visitor_minute"),
    ],
)
def test_each_limit_refuses_with_its_own_reason(
    spend: Spend, asked: list[datetime], question: str, limit: str
) -> None:
    refusal = check(question, spend, asked, NOW, CFG)

    assert refusal is not None
    assert refusal.limit == limit


def test_the_demo_ends_after_its_last_day() -> None:
    cfg = CFG.model_copy(update={"ends_on": date(2026, 11, 30)})

    refusal = check("q", Spend(), [], NOW, cfg)

    assert refusal is not None
    assert refusal.limit == "ended"


def test_messages_never_quote_a_limit_or_an_amount() -> None:
    now = datetime(2026, 12, 1, 22, 0, tzinfo=UTC)  # "in 2 h 0 min": no digit of a limit
    spent = Spend(1.0, {"2026-12-01": {"cost_usd": 1.0, "questions": 3}})
    asked = [now - timedelta(seconds=1)] * 3

    for refusal in (check("q", spent, [], now, CFG), check("q", Spend(), asked, now, CFG)):
        assert refusal is not None
        assert "$" not in refusal.message
        assert "3" not in refusal.message


@pytest.mark.parametrize(
    ("hour", "minute", "wait"),
    [(21, 30, "2 h 30 min"), (22, 0, "2 h"), (23, 15, "45 min"), (23, 59, "1 min")],
)
def test_daily_limits_reopen_at_utc_midnight(hour: int, minute: int, wait: str) -> None:
    now = datetime(2026, 12, 1, hour, minute, tzinfo=UTC)

    assert reopens(now) == f"at 00:00 UTC (in {wait})"


def test_the_daily_budget_resets_the_next_day_and_the_total_never(tmp_path: Path) -> None:
    usage = ledger(tmp_path)
    usage.record(1.0, NOW)
    tomorrow = NOW + timedelta(hours=3)

    assert usage.admit(IP, "q", NOW) is not None  # today's budget is used up
    assert usage.admit(IP, "q", tomorrow) is None
    usage.record(2.0, tomorrow)
    refusal = usage.admit(IP, "q", tomorrow + timedelta(days=1))
    assert refusal is not None
    assert refusal.limit == "ended"


def test_a_visitor_is_limited_and_another_is_not(tmp_path: Path) -> None:
    usage = ledger(tmp_path)

    assert usage.admit(IP, "q", NOW) is None
    assert usage.admit(IP, "q", NOW) is None
    refusal = usage.admit(IP, "q", NOW)
    assert refusal is not None
    assert refusal.limit == "visitor_minute"
    assert usage.admit("198.51.100.1", "q", NOW) is None


def test_a_refused_question_does_not_count_for_the_visitor(tmp_path: Path) -> None:
    usage = ledger(tmp_path)

    assert usage.admit(IP, "x" * 51, NOW) is not None
    assert usage.admit(IP, "q", NOW) is None
    assert usage.admit(IP, "q", NOW) is None


def test_visitors_are_forgotten_the_next_day(tmp_path: Path) -> None:
    usage = ledger(tmp_path)
    for minutes in (0, 2, 4):
        usage.admit(IP, "q", NOW + timedelta(minutes=minutes))

    assert usage.admit(IP, "q", NOW + timedelta(minutes=6)) is not None
    assert usage.admit(IP, "q", NOW + timedelta(hours=3)) is None


def test_the_visitor_key_changes_with_the_salt_and_hides_the_ip() -> None:
    key = visitor_key(IP, "salt-a")

    assert key == visitor_key(IP, "salt-a") != visitor_key(IP, "salt-b")
    assert IP not in key


def test_the_spend_survives_a_restart_and_holds_no_ip(tmp_path: Path) -> None:
    usage = ledger(tmp_path)
    usage.admit(IP, "q", NOW)
    usage.record(0.25, NOW)
    usage.record(0.0, NOW)  # an answer from the cache costs nothing

    again = ledger(tmp_path)

    assert again.spend.total_usd == 0.25
    assert again.spend.days == {"2026-12-01": {"cost_usd": 0.25, "questions": 2}}
    assert IP not in usage.path.read_text(encoding="utf-8")


def test_a_ledger_with_another_schema_is_not_read(tmp_path: Path) -> None:
    path = tmp_path / "ledger.json"
    path.write_text(json.dumps({"schema_version": 0, "total_usd": 0, "days": {}}))

    with pytest.raises(ValueError, match="schema 0"):
        read_spend(path)


@pytest.mark.parametrize(
    ("forwarded_for", "trusted_proxies", "expected"),
    [
        ("198.51.100.4", 0, IP),  # no proxy trusted: the header is ignored
        (None, 1, IP),  # no header: the connection did not come through the proxy
        ("198.51.100.4", 1, "198.51.100.4"),
        ("10.0.0.9, 198.51.100.4", 1, "198.51.100.4"),  # a made-up entry on the left
        (" 198.51.100.4 , 10.1.1.1 ", 2, "198.51.100.4"),  # two proxies
        ("198.51.100.4", 2, IP),  # fewer entries than proxies
    ],
)
def test_the_visitor_address_trusts_only_the_proxies_entries(
    forwarded_for: str | None, trusted_proxies: int, expected: str
) -> None:
    assert visitor_address(IP, forwarded_for, trusted_proxies) == expected


def test_a_request_with_no_address_is_one_unknown_visitor() -> None:
    assert visitor_address(None, None, 0) == "unknown"
