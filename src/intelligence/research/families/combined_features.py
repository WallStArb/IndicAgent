"""The combined-feature family module (todo 442, plan 2 T5; Group A: `battery_code_key` hashes
it as the family entry, so `features.py` stays untouched).

Its members are the certified route, the centred rank on a stored 1d feature column; `centred`
is `features.centred` itself, so the runner's identity check on the member signal holds. The
battery behind it is the combined-feature battery, and its power plant is T11's member plant
(`synthetic_members`): a latent AR(1) signal read through every member, the effect the oracle
combined forecast's rank IC at horizon 5.
"""

from __future__ import annotations

from src.intelligence.research import null_battery_combined_features as nb
from src.intelligence.research import synthetic_members
from src.intelligence.research.families import features

centred = features.centred
NULL_BATTERY = "src.intelligence.research.null_battery_combined_features"


def validate_plant(power, bars_per_session: int) -> None:
    """Static checks before the ledger: the plant is daily (members and target per session), and
    the summed signal share is set. The share is a registration value the PowerSpec does not
    carry yet (T18 freezes it), so a spec without it is refused here, before the ledger opens a
    run, rather than charged and then refused in `make_plant` or planted on a guessed share."""
    if bars_per_session != 1:
        raise ValueError(
            f"the member plant is daily: bars_per_session {bars_per_session}, expected 1"
        )
    if getattr(power, "signal_share", None) is None:
        raise ValueError("the member plant needs power.signal_share (T18 registers it)")


def make_plant(power, residuals, bars_per_session: int) -> synthetic_members.MemberPlant:
    """The member plant on the active member set: each member at its tau class (the prereg
    TAU_MAP from its member memory, T2), loadings drawn once from `power.seed`, at the summed
    signal share `validate_plant` requires."""
    validate_plant(power, bars_per_session)
    ms = nb.active_member_set()
    memory = dict(ms.memory_sessions)
    taus = [nb.member_tau(memory[c]) for c in ms.columns]
    return synthetic_members.MemberPlant.draw(taus, float(power.signal_share), int(power.seed))
