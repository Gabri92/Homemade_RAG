"""Cost and abuse limits of the shared demo (ADR 0013).

Every question is paid by the author, so before answering one the chat asks `UsageLedger`
whether it may, and afterwards tells it what the answer cost. The ledger keeps:
- the global spend per UTC day and in total, in a JSON file, so a restart does not reset the
  total budget (the demo's lifetime spend);
- per visitor, only the times of today's questions, in memory. A visitor is a hash of the IP
  with a salt that changes every day and is never written anywhere: no IP is stored. Behind
  a proxy the IP comes from its X-Forwarded-For header (`visitor_address`).

The usage metrics (roadmap Phase 4a, step 5) extend the same file and the same visitor key.
Messages to visitors never quote a limit or an amount.
"""

import hashlib
import json
import secrets
import threading
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path
from typing import Literal

from homerag.config import LimitsConfig

# Bump on every change to the ledger file's format: an old file must be moved away, not read.
LEDGER_SCHEMA_VERSION = 1

Limit = Literal["ended", "daily_budget", "too_long", "visitor_day", "visitor_minute"]

MINUTE = timedelta(minutes=1)


@dataclass(frozen=True, slots=True)
class Refusal:
    """Why a question was not answered: which limit, and the message the visitor reads."""

    limit: Limit
    message: str


@dataclass(slots=True)
class Spend:
    """The global spend a limit is checked against."""

    total_usd: float = 0.0
    days: dict[str, dict[str, float]] = field(default_factory=dict)

    def spent_today(self, now: datetime) -> float:
        """What today's answers cost so far."""
        return self.days.get(now.date().isoformat(), {}).get("cost_usd", 0.0)

    def today(self, now: datetime) -> dict[str, float]:
        """Today's entry (`cost_usd`, `questions`), created on first use."""
        return self.days.setdefault(now.date().isoformat(), {"cost_usd": 0.0, "questions": 0})


def check(
    question: str,
    spend: Spend,
    asked: list[datetime],
    now: datetime,
    cfg: LimitsConfig,
) -> Refusal | None:
    """The first limit this question breaks, or None. `asked` = the visitor's questions today.

    Global limits come first: when the demo is closed, nobody is told it is their fault."""
    if (cfg.ends_on and now.date() > cfg.ends_on) or spend.total_usd >= cfg.total_budget_usd:
        return Refusal("ended", "This demo has ended. Thank you for trying it!")
    if spend.spent_today(now) >= cfg.daily_budget_usd:
        return Refusal(
            "daily_budget",
            f"Today's budget for this demo is used up. Questions open again {reopens(now)}.",
        )
    if len(question) > cfg.max_question_chars:
        return Refusal("too_long", "This question is too long for the demo: please shorten it.")
    if len(asked) >= cfg.visitor_questions_per_day:
        return Refusal(
            "visitor_day",
            f"You have reached today's question limit for this demo. It resets {reopens(now)}.",
        )
    if sum(t > now - MINUTE for t in asked) >= cfg.visitor_questions_per_minute:
        return Refusal(
            "visitor_minute", "Too many questions in a short time: wait a minute and ask again."
        )
    return None


def reopens(now: datetime) -> str:
    """When daily limits reset, in words: at 00:00 UTC, and how long from now."""
    midnight = datetime.combine(now.date() + timedelta(days=1), time(), tzinfo=UTC)
    minutes = int((midnight - now).total_seconds() // 60)
    hours, rest = divmod(max(minutes, 1), 60)
    wait = " ".join([f"{hours} h"] * bool(hours) + [f"{rest} min"] * bool(rest))
    return f"at 00:00 UTC (in {wait})"


def visitor_key(ip: str, salt: str) -> str:
    """A visitor's identity for one day: the IP hashed with that day's salt."""
    return hashlib.sha256(f"{salt}:{ip}".encode()).hexdigest()[:16]


def visitor_address(peer: str | None, forwarded_for: str | None, trusted_proxies: int) -> str:
    """The visitor's address: the connection's, or, behind `trusted_proxies` proxies, the one
    the farthest of them received the request from.

    Each proxy appends to X-Forwarded-For the address it received the request from, so only
    the last `trusted_proxies` entries were written by them: whatever stands to their left was
    sent by the visitor and may be made up. Fewer entries than proxies means the request did
    not come through them all, so the connection's address is used."""
    entries = [e.strip() for e in (forwarded_for or "").split(",") if e.strip()]
    if trusted_proxies == 0 or len(entries) < trusted_proxies:
        return peer or "unknown"
    return entries[-trusted_proxies]


class UsageLedger:
    """The demo's spend and today's visitors: asked before each question, told after it.

    A class because it holds state shared by Gradio's worker threads, behind a lock."""

    def __init__(self, path: Path, cfg: LimitsConfig) -> None:
        self.path, self.cfg = path, cfg
        self.spend = read_spend(path)
        self._lock = threading.Lock()
        self._day: date | None = None
        self._salt = ""
        self._asked: dict[str, list[datetime]] = {}

    def admit(self, ip: str, question: str, now: datetime) -> Refusal | None:
        """None if the question may be answered (it then counts for the visitor), else why not."""
        with self._lock:
            asked = self._visitor_questions(ip, now)
            refusal = check(question, self.spend, asked, now, self.cfg)
            if refusal is None:
                asked.append(now)
            return refusal

    def record(self, cost_usd: float, now: datetime) -> None:
        """Add one answered question and what it cost (0 when it came from the cache)."""
        with self._lock:
            today = self.spend.today(now)
            today["cost_usd"] += cost_usd
            today["questions"] += 1
            self.spend.total_usd += cost_usd
            write_spend(self.spend, self.path)

    def _visitor_questions(self, ip: str, now: datetime) -> list[datetime]:
        # A new day forgets every visitor and draws a new salt: yesterday's keys cannot be
        # linked to today's.
        if self._day != now.date():
            self._day, self._salt, self._asked = now.date(), secrets.token_hex(16), {}
        return self._asked.setdefault(visitor_key(ip, self._salt), [])


def read_spend(path: Path) -> Spend:
    """The spend saved so far, or none for a new demo."""
    if not path.exists():
        return Spend()
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("schema_version") != LEDGER_SCHEMA_VERSION:
        raise ValueError(
            f"{path}: ledger schema {data.get('schema_version')}, expected "
            f"{LEDGER_SCHEMA_VERSION}: move the file away to start a new ledger"
        )
    return Spend(float(data["total_usd"]), data["days"])


def write_spend(spend: Spend, path: Path) -> None:
    """Save the spend; written to a temporary file first, so a crash never leaves half a file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    data = {"schema_version": LEDGER_SCHEMA_VERSION, "total_usd": spend.total_usd}
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps({**data, "days": spend.days}, indent=2), encoding="utf-8")
    temporary.replace(path)
