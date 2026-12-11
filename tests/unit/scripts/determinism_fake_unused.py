"""A fake covered module that no workload calls: the mutation check must refuse to count it."""

SCALE = 3.5


def never_called(x: float) -> float:
    return x * SCALE
