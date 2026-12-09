"""Road names for a route's "via" label, readable wherever the trip goes (design doc §10.2).

OpenStreetMap names a road in the local script: "جاده هرات-قندهار" in Afghanistan, often both
scripts in India ("Bundelkhand Expressway बुंदेलखंड एक्सप्रेसवे"). The label keeps the
Latin-script part of a name and, when there is none, uses the road's number ("NH0102",
"Road 44"), which is the same in every language. A road with neither is left out.
"""

from __future__ import annotations

import unicodedata
from collections import defaultdict
from collections.abc import Iterable


def _is_latin_letter(char: str) -> bool:
    return unicodedata.name(char, "").startswith("LATIN")


def _readable_word(word: str) -> bool:
    """Latin letters and ASCII digits only, and at least one of either."""
    has_text = False
    for char in word:
        if char.isalpha():
            if not _is_latin_letter(char):
                return False
            has_text = True
        elif char.isdigit():
            if not char.isascii():
                return False
            has_text = True
    return has_text


def latin_name(name: str | None) -> str:
    """The Latin-script words of a road name, or "" when it has none."""
    return " ".join(w for w in (name or "").split() if _readable_word(w))


def road_label(name: str | None, ref: str | None = None) -> str:
    """A road's readable name, else its number: the first, when it has several ("NH30;AH1"),
    and as "Road 44" when it is only digits, as in Iran, so the label still reads as a road."""
    number = latin_name((ref or "").split(";")[0])
    if number.isdigit():
        number = f"Road {number}"
    return latin_name(name) or number


def top_roads(lengths: Iterable[tuple[str, float]], top: int = 2) -> str:
    """The `top` longest roads, "A / B". Equal lengths keep their order along the route."""
    totals: defaultdict[str, float] = defaultdict(float)
    for label, length in lengths:
        if label:
            totals[label] += length
    ranked = sorted(totals.items(), key=lambda item: -item[1])
    return " / ".join(label for label, _ in ranked[:top])
