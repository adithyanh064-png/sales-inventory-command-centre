"""Tests for synthetic data generator determinism and counts."""

from __future__ import annotations

import hashlib
from pathlib import Path

from scripts.generate_data import generate_dataset


def _hash_dir(directory: Path) -> dict[str, str]:
    hashes: dict[str, str] = {}
    for p in sorted(directory.glob("*.csv")):
        hashes[p.name] = hashlib.sha256(p.read_bytes()).hexdigest()
    return hashes


def test_generate_dataset_is_deterministic(tmp_path: Path) -> None:
    dir_a = tmp_path / "run_a"
    dir_b = tmp_path / "run_b"

    sum_a = generate_dataset(dir_a)
    sum_b = generate_dataset(dir_b)

    assert sum_a == sum_b
    assert sum_a["products"] == 60
    assert sum_a["stores"] == 20
    assert sum_a["valid_sales"] >= 85000
    assert sum_a["targets"] == 48
    assert sum_a["sample_with_errors"] == 20
    assert _hash_dir(dir_a) == _hash_dir(dir_b)
