"""Shared fixtures. Everything here runs offline with no credentials and no boto3."""

from __future__ import annotations

import shutil
from datetime import date
from pathlib import Path

import pytest

from app.analysis import AnalysisContext
from app.extraction import LexiconExtractor, run_extraction
from app.loaders.sources import LoadedSources, load_sources
from app.orchestrator import RunOptions, run
from app.policy import DEFAULT_AS_OF
from app.report.markdown import render_markdown

DATA_DIR = Path(__file__).resolve().parents[1] / "data"


@pytest.fixture(scope="session")
def data_dir() -> Path:
    return DATA_DIR


@pytest.fixture(scope="session")
def sources() -> LoadedSources:
    return load_sources(DATA_DIR)


@pytest.fixture(scope="session")
def context(sources: LoadedSources) -> AnalysisContext:
    bundle = run_extraction(sources, LexiconExtractor())
    assert sources.launch is not None
    return AnalysisContext(
        as_of=date.fromisoformat(DEFAULT_AS_OF),
        launch=sources.launch,
        sources=sources,
        themes=bundle.by_source,
    )


@pytest.fixture(scope="session")
def report():
    return run(RunOptions(data_dir=DATA_DIR))


@pytest.fixture(scope="session")
def markdown(report) -> str:
    return render_markdown(report)


@pytest.fixture
def data_copy(tmp_path: Path) -> Path:
    """A writable copy of ``data/``, so failure tests never mutate the real inputs."""
    destination = tmp_path / "data"
    shutil.copytree(DATA_DIR, destination)
    return destination
