from __future__ import annotations


def compute_effect_score(*, auto_score: int | None, user_score: int | None) -> float:
    """Merge passive auto score and active user score.

    Formula:
    - both present: 0.4 * auto + 0.6 * user
    - only user: user
    - only auto: auto
    - none: 0.0
    """

    auto = float(auto_score) if auto_score is not None else None
    user = float(user_score) if user_score is not None else None

    if auto is None and user is None:
        return 0.0
    if auto is None:
        return round(user or 0.0, 4)
    if user is None:
        return round(auto, 4)
    return round(0.4 * auto + 0.6 * user, 4)
