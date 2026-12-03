from pathlib import Path

import pytest
from pytest import ExitCode

from tests.pytest_lock import acquire_checkout_lock

_CHECKOUT_LOCK_KEY = "govee_checkout_lock"


def pytest_sessionstart(session: pytest.Session) -> None:
    if hasattr(session.config, "workerinput"):
        return
    lock_path = Path(__file__).parents[1] / ".pytest-lock"
    try:
        lock = acquire_checkout_lock(lock_path)
    except RuntimeError as error:
        pytest.exit(str(error), returncode=ExitCode.USAGE_ERROR)
    setattr(session.config, _CHECKOUT_LOCK_KEY, lock)


def pytest_unconfigure(config: pytest.Config) -> None:
    lock = getattr(config, _CHECKOUT_LOCK_KEY, None)
    if lock is not None:
        lock.close()


@pytest.fixture
def hass_config_dir(hass_tmp_config_dir: str) -> str:
    (Path(hass_tmp_config_dir) / ".storage").mkdir()
    return hass_tmp_config_dir


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    yield
