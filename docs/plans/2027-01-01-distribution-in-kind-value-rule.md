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

`T` is the recorded ex session and `T-1` the NYSE session before it. All prices are as traded (Massive day files, no
adjustment), so no later split of either security enters.

    r = (s * P(T) + q * C(T)) / P(T-1) - 1

- `P`: the parent's close. `C(T)`: the distributed security's close on `T`.
- `q`: distributed units per parent share held at `T-1`.
- `s`: parent shares at `T` per share at `T-1`, from a split effective at `T` (1 without one).

The parent's ordinary one-day range is `[-3σ, +3σ]`, with `σ = 1.4826 * median(|R|)` over the parent's as-traded daily
returns `R` of the 63 sessions ending at `T-1`; a recorded split inside the window is divided out. `T` and later sessions
never enter σ. No market adjustment.

The value is recorded when `|r| <= 3σ`. Otherwise the return across `T` is unknown and the event is listed.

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

CTVA, HON and SCCO have ex dates in the sealed span. The check reads a one-day return, so it is not computed for them
until the lead rules that this read is not a look.
