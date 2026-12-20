"""Presentation order only. Hardware band IDs remain unchanged."""
from firmware_core import BANDS

DISPLAY_BAND_IDS = (0, 1, 10, 2, 3, 4, 5, 6, 7, 8, 9)
RANK = {band: rank for rank, band in enumerate(DISPLAY_BAND_IDS)}


def segment_key(row):
    return (RANK.get(row.band, len(BANDS)), row.low, row.high, row.slot)
