import random

import pytest

from veilo.engine import VeiloEngine


@pytest.fixture(scope="session")
def engine() -> VeiloEngine:
    return VeiloEngine()


@pytest.fixture
def rng() -> random.Random:
    return random.Random(2026)
