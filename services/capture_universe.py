"""The capture universe: the names the bar capture asks for and the daily derivation makes canonical.

Todo 650 (option B, lead ruling 2026-11-29): `is_active` stays an instrument lifecycle flag and
never sets capture scope. The forward feed carries every name the stage 2 membership rule must
read after L, so that no month after L can drop or freeze a candidate for lack of capture (the
writer's capture guard, `services.universe_membership_writer.capture_gap_problem`, refuses a month
that misses one):

- 1d: every eligible-type candidate of the closed list (the securities the list at L places,
  typed under `TYPE_RULE_ID`, the writer's own placement query) with a live span today, plus
  every active instrument. A candidate that no longer trades stays in: its empty answer is the
  evidence the guard needs.
- 5m: the members at the latest built month-end and every name ever in the 5m tier, with a live
  span today, plus every active instrument. S1 fits a 5m book on the seen mask (every name from its
  first tier month on), and a tier entrant needs warm 5m history.

Each row is (symbol, ticker). The symbol is the security id the tables key on (a reused ticker is
two securities, `AAAP~230LKZ04`); the ticker is the market identifier its live span carries, the
one a vendor is asked with. An active instrument without a live span asks with its symbol.

The SQL takes no parameters, so any driver runs the same text. Spans stop moving when the Massive plan
lapses (about 2027-01-09), so a name that dies later keeps a live span and is asked with an empty
answer, never dropped.
"""

from __future__ import annotations

from services.universe_membership_writer import PLACED_AT_L_SQL
from src.intelligence.security_type import TYPE_RULE_ID
from src.intelligence.universe_membership import LAST_LIST_DATE, RULE

TIMEFRAMES = ("1d", "5m")

if PLACED_AT_L_SQL.count("$1") != 1:  # the one placement definition, bound to L below
    raise RuntimeError("the writer's placement query no longer takes L as its only parameter")
_PLACED_AT_L = PLACED_AT_L_SQL.replace("$1", f"DATE '{LAST_LIST_DATE.isoformat()}'")
_ELIGIBLE = ", ".join(f"'{kind}'" for kind in sorted(RULE.eligible_types))
_LIVE_SPANS = """
SELECT symbol, ticker FROM ticker_event
 WHERE vendor = 'massive' AND retired_at IS NULL
   AND valid_from <= CURRENT_DATE AND (valid_to IS NULL OR CURRENT_DATE < valid_to)
"""
_ACTIVE = """
SELECT i.symbol, coalesce(live.ticker, i.symbol) AS ticker
  FROM instruments i LEFT JOIN live ON live.symbol = i.symbol
 WHERE i.is_active
"""

CAPTURE_UNIVERSE_SQL: dict[str, str] = {
    "1d": f"""
WITH placed AS ({_PLACED_AT_L}),
live AS ({_LIVE_SPANS})
SELECT live.symbol, live.ticker
  FROM placed
  JOIN security_type st
    ON st.symbol = placed.symbol AND st.rule_id = '{TYPE_RULE_ID}'
   AND st.security_type IN ({_ELIGIBLE})
  JOIN live ON live.symbol = placed.symbol
UNION
{_ACTIVE}
ORDER BY symbol, ticker
""",
    "5m": f"""
WITH live AS ({_LIVE_SPANS}),
named AS (
    SELECT symbol FROM universe_membership
     WHERE as_of = (SELECT max(as_of) FROM universe_membership_build)
    UNION
    SELECT symbol FROM universe_membership WHERE tier_5m
)
SELECT live.symbol, live.ticker FROM named JOIN live ON live.symbol = named.symbol
UNION
{_ACTIVE}
ORDER BY symbol, ticker
""",
}
