"""Synthetic fixtures; these helpers never read real account data."""

import pandas as pd

from app_model.records import COLUMNS


def record(**changes):
    row = dict(time="2026-01-01 10:00:00", place="Alpha Bay", mag=2.0,
               mag_type="ml", depth_km=8.0, significance=10, tsunami=0)
    row.update(changes)
    return row


def write_csv(path):
    pd.DataFrame([
        record(),
        record(place="Beta Ridge", mag=4.0, mag_type="mb", time="2026-01-02 10:00:00"),
        record(place="Gamma Bay", mag=6.0, mag_type="mb", time="2026-01-03 10:00:00"),
    ], columns=COLUMNS).to_csv(path, index=False)
