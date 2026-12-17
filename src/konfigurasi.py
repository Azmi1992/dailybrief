"""Pembaca konfigurasi YAML (negara, indikator, parameter)."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import pandas as pd
import yaml

AKAR = Path(__file__).resolve().parents[1]
CONFIG = AKAR / "config"
DATA = AKAR / "data"


def _baca(nama: str) -> dict:
    with open(CONFIG / nama, encoding="utf-8") as f:
        return yaml.safe_load(f)


@lru_cache(maxsize=None)
def parameter() -> dict:
    return _baca("parameter.yaml")


@lru_cache(maxsize=None)
def _negara_raw() -> dict:
    return _baca("negara.yaml")


@lru_cache(maxsize=None)
def _indikator_raw() -> dict:
    return _baca("indikator.yaml")


def negara() -> pd.DataFrame:
    df = pd.DataFrame(_negara_raw()["negara"])
    df["kelompok_teks"] = df["kelompok"].apply(lambda k: ", ".join(k))
    return df


def indikator() -> pd.DataFrame:
    df = pd.DataFrame(_indikator_raw()["indikator"])
    if "kelompok_breadth" not in df:
        df["kelompok_breadth"] = None
    return df


def pasar() -> dict:
    return _indikator_raw()["pasar"]
