import json
from collections import Counter
from pathlib import Path

CATALOG = Path(__file__).resolve().parents[2] / "apps" / "demo-booking" / "lib" / "defects.json"


def test_catalog_has_fifteen_defects_in_required_categories():
    defects = json.loads(CATALOG.read_text())
    assert len(defects) == 15
    assert Counter(d["category"] for d in defects) == {
        "functional": 6,
        "console_network": 4,
        "validation_ux": 5,
    }


def test_catalog_ids_are_unique():
    defects = json.loads(CATALOG.read_text())
    assert len({d["id"] for d in defects}) == len(defects)
