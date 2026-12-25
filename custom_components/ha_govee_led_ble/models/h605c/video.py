"""White balance as the H605C steps through it."""

from ..vocab import WhiteBalanceGains

WHITE_BALANCE_GAINS = tuple(
    WhiteBalanceGains(red, blue)
    for red, blue in (
        (5, 21),
        (5, 18),
        (6, 18),
        (6, 15),
        (7, 13),
        (7, 10),
        (8, 8),
        (9, 5),
        (10, 8),
        (10, 6),
        (11, 6),
        (12, 7),
        (12, 6),
        (13, 5),
        (13, 3),
        (14, 5),
        (14, 3),
        (15, 4),
        (15, 3),
        (16, 5),
        (16, 4),
        (16, 3),
        (18, 6),
        (18, 4),
        (21, 5),
    )
)
