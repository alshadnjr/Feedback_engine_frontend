"""Regression tests for low-memory Emerging Issues candidate loading and caching."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import patch

import pandas as pd

from feedback_engine.r5.product.ui import pages_ops


def _sample_candidates_df(week: str = "2026-09-21") -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "as_of_week_start": week,
                "store": "ST-001",
                "store_name": "Store One",
                "type": "IT18",
                "n": 7,
                "n_conf": 5,
                "expected": 1.25,
                "surprise": 4.1,
                "ramp": 1.8,
                "chain_ratio": 1.05,
                "downweight": 1.0,
                "score": 5.4,
            }
        ]
    )


def test_load_precomputed_candidates_returns_matching_week(tmp_path):
    csv_path = tmp_path / "R5_emerging_candidates.csv"
    df = pd.concat([_sample_candidates_df("2026-09-14"), _sample_candidates_df("2026-09-21")], ignore_index=True)
    df.to_csv(csv_path, index=False)

    loaded = pages_ops.load_precomputed_candidates("2026-09-21", path=csv_path)
    assert loaded is not None
    assert list(loaded.columns) == pages_ops.CANDIDATE_COLS
    assert len(loaded) == 1
    assert loaded.iloc[0]["store"] == "ST-001"

    assert pages_ops.load_precomputed_candidates("2026-01-01", path=csv_path) is None
    assert pages_ops.load_precomputed_candidates("2026-09-21", path=tmp_path / "missing.csv") is None


def test_detect_candidates_uses_precomputed_without_running_detector(tmp_path, monkeypatch):
    csv_path = tmp_path / "R5_emerging_candidates.csv"
    _sample_candidates_df("2026-09-21").to_csv(csv_path, index=False)
    monkeypatch.setenv("R5_EMERGING_CANDIDATES", str(csv_path))
    monkeypatch.delenv("R5_DISABLE_LIVE_DETECT", raising=False)
    monkeypatch.delenv("DEMO_READONLY", raising=False)

    ctx = SimpleNamespace(bundle=None)
    with patch.object(pages_ops, "run_week", side_effect=AssertionError("run_week must not be called")):
        out = pages_ops._detect_candidates(ctx, "2026-09-21")

    assert out is not None
    assert list(out.columns) == pages_ops.CANDIDATE_COLS
    assert out.iloc[0]["score"] == 5.4


def test_detect_candidates_skips_live_run_on_readonly_or_disabled_host(monkeypatch):
    monkeypatch.setenv("R5_EMERGING_CANDIDATES", "/tmp/does_not_exist_r5_candidates.csv")
    ctx = SimpleNamespace(bundle=None)

    for env_var in ("DEMO_READONLY", "R5_DISABLE_LIVE_DETECT"):
        monkeypatch.delenv("DEMO_READONLY", raising=False)
        monkeypatch.delenv("R5_DISABLE_LIVE_DETECT", raising=False)
        monkeypatch.setenv(env_var, "1")
        with patch.object(pages_ops, "run_week", side_effect=AssertionError("run_week must not be called")):
            assert pages_ops._detect_candidates(ctx, "2026-09-21") is None


def test_detect_candidates_live_fallback_preserves_exact_detector_columns(monkeypatch):
    monkeypatch.setenv("R5_EMERGING_CANDIDATES", "/tmp/does_not_exist_r5_candidates.csv")
    monkeypatch.delenv("R5_DISABLE_LIVE_DETECT", raising=False)
    monkeypatch.delenv("DEMO_READONLY", raising=False)

    expected = _sample_candidates_df("2026-09-21")
    fake_result = SimpleNamespace(candidates=expected)
    ctx = SimpleNamespace(bundle=object())

    with patch.object(pages_ops, "run_week", return_value=fake_result) as mock_run:
        out = pages_ops._detect_candidates(ctx, "2026-09-21")

    mock_run.assert_called_once()
    assert out is not None
    assert list(out.columns) == pages_ops.CANDIDATE_COLS
    pd.testing.assert_frame_equal(out, expected[pages_ops.CANDIDATE_COLS].reset_index(drop=True))
