from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from murmur.api import create_app
from murmur.clock import FrozenClock
from murmur.config import Settings
from murmur.rate_limit import RateLimiter
from tests.helpers import make_settings


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return make_settings(tmp_path)


@pytest.fixture
def clock() -> FrozenClock:
    return FrozenClock(datetime(2026, 6, 1, 12, 0, tzinfo=UTC))


@pytest.fixture
def client(settings: Settings, clock: FrozenClock) -> TestClient:
    application = create_app(settings, clock=clock, limiter=RateLimiter(1000))
    return TestClient(application)
