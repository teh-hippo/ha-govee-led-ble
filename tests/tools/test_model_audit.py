"""The audit tool lists every operation of every lamp."""

import pytest

from custom_components.ha_govee_led_ble.models.registry import MODELS
from scripts import model_audit


@pytest.mark.parametrize("arguments", [["--summary"], []], ids=["summary", "full"])
def test_every_lamp_can_be_listed(monkeypatch, capsys, arguments) -> None:
    monkeypatch.setattr("sys.argv", ["model_audit", *arguments])
    model_audit.main()
    column = 0 if arguments else 1
    listed = {line.split("\t")[column] for line in capsys.readouterr().out.splitlines()[1:]}
    assert listed == set(MODELS)
