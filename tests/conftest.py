"""Shared test fixtures."""

import pytest


@pytest.fixture
def hass_config_dir(hass_tmp_config_dir: str) -> str:
    """Give each test its own config directory, so none is written in tests/."""
    return hass_tmp_config_dir
