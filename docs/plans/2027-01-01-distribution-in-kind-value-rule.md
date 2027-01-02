# Distribution in kind: the value check, fixed before any value is computed

Todo 516, lead ruling 2027-01-01 on `logs/lead/516-list-0101/list.csv`. Written before any parent return around a listed
event was read for this purpose. Changing it after values are seen needs a new dated rule and a recount.

## What a distribution in kind is

A holder of the parent receives a security other than cash or more of the same share: a spin-off (the main case),
warrants, or another company's shares. A payment in more of the same share is a stock dividend and is recorded as a
split.

## Which events get a value

Only the proven spin-offs with a recorded ratio, and FLNA's warrant distribution, which is valued from the warrant's
first close. Every other group is unknown or not loaded, as the ruling says.

## The check

`T` is the recorded ex session, the first on which the parent trades without the distribution, and `T-1` the NYSE
session before it. `C(T)` is the distributed security's regular-way close on `T`. A when-issued line before the ex date
is not used, and a security that first trades after `T` (or only when-issued on `T`) has no `C(T)`: the value is
unknown, and a later day's close never stands in for it. All prices are as traded (Massive day files, no
adjustment), so no later split of either security enters.

    r = (s * P(T) + q * C(T)) / P(T-1) - 1

- `P`: the parent's close. `C(T)`: the distributed security's close on `T`.
- `q`: distributed units per parent share held at `T-1`.
- `s`: parent shares at `T` per share at `T-1`, from a split effective at `T` (1 without one).

The parent's ordinary one-day range is `[-3σ, +3σ]`, with `σ = 1.4826 * median(|R|)` over the parent's as-traded daily
returns `R` of the 63 sessions ending at `T-1`; a recorded split inside the window is divided out. `T` and later sessions
never enter σ. No market adjustment.

The value is recorded when `|r| <= 3σ`. Otherwise the return across `T` is unknown and the event is listed.

## What is recorded, and what research reads

The value recorded is the yield `y = q * C(T) / P(T-1)`, added to that session's total-return factor and exempt from
the suspect-yield split. An unknown value breaks the parent's series at `T`, as a suspect event does.

## The same event recorded as a dividend

Fixed on 2027-01-01, before any case was read. On `T`, a dividend source's event of yield `d` is the distribution, and
is dropped, when `|d - y| <= 0.2 * y` or when `d` exceeds the spec's `suspect_yield`. Any other event on `T` is cash and
is kept. Every `T` that has a source event is listed with both yields and the decision, and the lead reads the list
before the load.

The check also rejects an event when `T` itself was violent, so unknown values lean toward wild days. That is accepted:
the series breaks and no return is invented. The counts report known and unknown by year.

## Unknown

Also unknown, never zero, and listed with the reason:

- `P(T-1)`, `P(T)` or `C(T)` absent from the day files;
- fewer than 40 returns in the window;
- two distributions of one parent at `T` where any lacks a ratio or a close (with all present, their values add).

## What it can and cannot see

It rejects a ratio or a day that is wrong by more than about three daily standard deviations, and it will also reject
some right values on violent days, which only makes them unknown. A distribution smaller than the range passes whether
or not its ratio is right; the error that can hide there is at most the range.

## Events at or after `alpha.validation.oos_start`

CTVA, HON and SCCO have ex dates in the sealed span (from 2025-12-24). Their prices are not read: each is recorded
with no value, reason `sealed span`, which breaks its series. They are valued when that span is opened (lead ruling
2027-01-01).

On past dates the check is a data repair on events named in advance, tied to no feature, and is not a look. The ledger
records the number of events read when the load lands.
