"""Completed sampling intervals. Coverage describes time scanned, never certainty."""

import math


def merge_ranges(ranges, duration):
    normalized = []
    for pair in ranges:
        if not isinstance(pair, (list, tuple)) or len(pair) != 2:
            raise ValueError("Intervalle d’analyse invalide.")
        a, b = map(float, pair)
        if not (math.isfinite(a) and math.isfinite(b) and 0 <= a < b <= duration):
            raise ValueError("Intervalle d’analyse hors de la vidéo.")
        normalized.append((a, b))
    result = []
    for a, b in sorted(normalized):
        if result and a <= result[-1][1]:
            result[-1][1] = max(result[-1][1], b)
        else:
            result.append([a, b])
    return result


def summary(ranges, duration):
    cursor = 0
    gaps = []
    for a, b in merge_ranges(ranges, duration):
        if cursor < a:
            gaps.append([cursor, a])
        cursor = b
    if cursor < duration:
        gaps.append([cursor, duration])
    return {"gaps": gaps, "seconds": duration - sum(b - a for a, b in gaps)}
