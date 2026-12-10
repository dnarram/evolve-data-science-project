import re
from pathlib import Path

from siteforge.datasets.contracts import CONTRACTS

DICTIONARY = Path(__file__).resolve().parents[2] / "docs" / "data" / "data_dictionary.md"


def _documented() -> dict[str, list[str]]:
    tables: dict[str, list[str]] = {}
    for section in re.split(r"^### ", DICTIONARY.read_text(encoding="utf-8"), flags=re.M)[1:]:
        title, _, body = section.partition("\n")
        tables[title.strip()] = re.findall(r"^\| `(\w+)` \|", body, flags=re.M)
    return tables


def test_every_contract_is_documented_once_with_its_columns() -> None:
    documented = _documented()
    assert sorted(documented) == sorted(CONTRACTS)
    for table, schema in CONTRACTS.items():
        assert documented[table] == list(schema.columns), table
