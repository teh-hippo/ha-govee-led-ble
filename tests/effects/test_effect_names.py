"""Saved labels remain selectable when even their shortened identities collide."""

import signal

import pytest

from custom_components.ha_govee_led_ble.effect_names import entries, normalise, resolve
from tests.identified import resolve_for
from tests.lamps import HRGBIC as STRIP

HRGBIC = resolve_for(STRIP)


@pytest.mark.parametrize("with_unrelated_collision", [False, True])
def test_existing_numbered_label_still_selects_its_original_effect(with_unrelated_collision: bool) -> None:
    literal = "Glow [Effect, Saved, aaaaaaaa]"
    saved = [("effects", "Glow", "aaaaaaaa1"), ("effects", "Glow", "bbbbbbbb1"), ("effects", literal, "000000001")]
    if with_unrelated_collision:
        saved.extend([("effects", "Wave", "cccccccc1"), ("effects", "Wave", "cccccccc2")])
    listed = entries(HRGBIC, frozenset(), prefix=False, saved=saved)
    owner = resolve(listed, f"{literal} [2]")
    assert owner is not None and owner.value == "aaaaaaaa1"


@pytest.mark.parametrize("prefix", [False, True])
def test_colliding_saved_identities_have_stable_selectable_labels(prefix: bool) -> None:
    literal = "Glow [Saved, 12345678] [2]" if prefix else "Glow [Effect, Saved, 12345678] [2]"
    saved = [
        ("effects", "Glow", "12345678b"),
        ("effects", "Glow", "12345678a"),
        ("effects", "Glow", "12345678a"),
        ("effects", literal, "literal"),
        ("advanced", "Other", "other"),
    ]

    def timeout(*_args: object) -> None:
        pytest.fail("display label allocation did not terminate")

    previous = signal.signal(signal.SIGALRM, timeout)
    signal.alarm(3)
    try:
        listed = entries(HRGBIC, frozenset(), prefix=prefix, saved=saved)
        assert listed == entries(HRGBIC, frozenset(), prefix=prefix, saved=reversed(saved))
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, previous)
    assert len({normalise(e.display_label) for e in listed}) == len(saved)
    assert all(resolve(listed, e.display_label) == e for e in listed)
    assert next(e.display_label for e in listed if e.value == "literal") == ("Effect: " if prefix else "") + literal
    with pytest.raises(ValueError, match="ambiguous"):
        resolve(listed, "Glow")
