"""Fixtures for Mycobacterium abscessus."""

from pathlib import Path

import pytest


@pytest.fixture()
def mabscessus_ntmprofiler_profile_path(data_path: Path) -> Path:
    """Get path for an NTM-Profiler profile result."""
    return data_path.joinpath("mabscessus", "ntmprofiler.profile.json")


@pytest.fixture()
def mabscessus_ntmprofiler_species_path(data_path: Path) -> Path:
    """Get path for an NTM-Profiler species-only result."""
    return data_path.joinpath("mabscessus", "ntmprofiler.species.json")
