import pytest

from modules.routing.names import latin_name, road_label, top_roads


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("I 80", "I 80"),
        ("Bundelkhand Expressway बुंदेलखंड एक्सप्रेसवे", "Bundelkhand Expressway"),
        ("बुंदेलखंड एक्सप्रेसवे Bundelkhand Expressway", "Bundelkhand Expressway"),
        ("جاده هرات-قندهار", ""),
        ("Avenida São João", "Avenida São João"),  # accented Latin stays
        ("Straße des 17. Juni", "Straße des 17. Juni"),
        ("\u06f7 جاده", ""),  # a Persian digit 7: not readable either
        ("", ""),
        (None, ""),
    ],
)
def test_latin_name(name: str | None, expected: str) -> None:
    assert latin_name(name) == expected


def test_road_label_falls_back_to_the_first_number() -> None:
    assert road_label("جاده هرات-قندهار", "NH0102;AH1") == "NH0102"
    assert road_label("Grand Trunk Road", "NH19") == "Grand Trunk Road"
    assert road_label("جاده", "44") == "Road 44"
    assert road_label("جاده", None) == ""


def test_top_roads_sum_by_label_and_skip_blanks() -> None:
    assert top_roads([("NH0102", 443), ("", 900), ("A", 100), ("NH0102", 106)]) == "NH0102 / A"
    assert top_roads([]) == ""
