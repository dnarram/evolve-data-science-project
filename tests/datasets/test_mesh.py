"""The MeSH reference table, on invented MeSH files and records."""

import gzip
from pathlib import Path

import pytest

from siteforge.datasets import mesh

DESCRIPTORS = """<?xml version="1.0"?>
<DescriptorRecordSet>
 <DescriptorRecord><DescriptorUI>D1</DescriptorUI><DescriptorName><String>Neoplasms</String></DescriptorName>
  <TreeNumberList><TreeNumber>C04</TreeNumber></TreeNumberList></DescriptorRecord>
 <DescriptorRecord><DescriptorUI>D2</DescriptorUI>
  <DescriptorName><String>Myasthenia Gravis</String></DescriptorName>
  <TreeNumberList><TreeNumber>C04.730.856.490</TreeNumber>
   <TreeNumber>C10.668.758.725</TreeNumber></TreeNumberList></DescriptorRecord>
 <DescriptorRecord><DescriptorUI>D3</DescriptorUI><DescriptorName><String>Unused</String></DescriptorName>
  <TreeNumberList><TreeNumber>C99</TreeNumber></TreeNumberList></DescriptorRecord>
</DescriptorRecordSet>
"""
SUPPLEMENTARY = """<?xml version="1.0"?>
<SupplementalRecordSet>
 <SupplementalRecord><SupplementalRecordUI>C1</SupplementalRecordUI>
  <SupplementalRecordName>
   <String>Parkinson Disease 4, Autosomal Dominant Lewy Body</String>
  </SupplementalRecordName>
  <HeadingMappedToList><HeadingMappedTo><DescriptorReferredTo><DescriptorUI>*D9</DescriptorUI>
  </DescriptorReferredTo></HeadingMappedTo></HeadingMappedToList></SupplementalRecord>
</SupplementalRecordSet>
"""


def _record(own: list[tuple[str, str]], ancestors: list[tuple[str, str]]) -> dict[str, object]:
    def entries(pairs: list[tuple[str, str]]) -> list[dict[str, str]]:
        return [{"id": identifier, "term": term} for identifier, term in pairs]

    browse = {"meshes": entries(own), "ancestors": entries(ancestors)}
    return {"derivedSection": {"conditionBrowseModule": browse}}


def _gz(path: Path, text: str) -> Path:
    with gzip.open(path, "wt", encoding="utf-8") as handle:
        handle.write(text)
    return path


def test_the_terms_are_a_records_own_terms_and_their_ancestors() -> None:
    records = [
        _record([("D2", "Myasthenia Gravis")], [("D1", "Neoplasms")]),
        _record([("C1", "Parkinson Disease 4, Autosomal Dominant Lewy Body")], []),
        {"protocolSection": {}},  # a record without the derived section adds nothing
    ]
    assert mesh.extract_terms(records) == {
        "D2": "Myasthenia Gravis",
        "D1": "Neoplasms",
        "C1": "Parkinson Disease 4, Autosomal Dominant Lewy Body",
    }
    with pytest.raises(ValueError, match="called both"):
        mesh.extract_terms([_record([("D1", "Neoplasms")], [("D1", "Neoplasia")])])


def test_the_files_give_names_trees_and_mappings_of_the_wanted_identifiers(tmp_path: Path) -> None:
    descriptors = mesh.read_descriptors(_gz(tmp_path / "desc.gz", DESCRIPTORS), {"D1", "D2"})
    assert descriptors == {
        "D1": ("Neoplasms", ["C04"]),
        "D2": ("Myasthenia Gravis", ["C04.730.856.490", "C10.668.758.725"]),
    }
    plain = tmp_path / "supp.xml"
    plain.write_text(SUPPLEMENTARY, encoding="utf-8")
    assert mesh.read_supplementary(plain, {"C1"}) == {
        "C1": ("Parkinson Disease 4, Autosomal Dominant Lewy Body", ["D9"])  # no asterisk
    }


def test_the_table_has_the_carried_terms_and_the_mappings_with_their_ancestors() -> None:
    terms = {"D2": "Myasthenia Gravis", "C1": "Parkinson Disease 4, Autosomal Dominant Lewy Body"}
    descriptors = {
        "D2": ("Myasthenia Gravis", ["C04.730.856.490", "C10.668.758.725"]),
        "D9": ("Parkinson Disease", ["C10.228.662"]),
        "D10": ("Central Nervous System Diseases", ["C10.228"]),
        "D11": ("Nervous System Diseases", ["C10"]),
    }
    supplementary = {"C1": ("Parkinson Disease 4, Autosomal Dominant Lewy Body", ["D9"])}
    table = mesh.reference_table(terms, descriptors, supplementary)
    assert table[["mesh_id", "kind", "mapped_to", "carried"]].to_dict("records") == [
        {"mesh_id": "C1", "kind": "supplementary", "mapped_to": "D9", "carried": "yes"},
        {"mesh_id": "D10", "kind": "descriptor", "mapped_to": "", "carried": "no"},
        {"mesh_id": "D11", "kind": "descriptor", "mapped_to": "", "carried": "no"},
        {"mesh_id": "D2", "kind": "descriptor", "mapped_to": "", "carried": "yes"},
        {"mesh_id": "D9", "kind": "descriptor", "mapped_to": "", "carried": "no"},
    ]
    assert table.set_index("mesh_id").loc["D2", "tree_numbers"] == "C04.730.856.490;C10.668.758.725"
    with pytest.raises(ValueError, match="not in MeSH 2025"):
        mesh.reference_table({"D7": "Absent"}, descriptors, supplementary)
    with pytest.raises(ValueError, match="does not use MeSH 2025"):
        mesh.reference_table({"D2": "Myasthenia"}, descriptors, supplementary)
    with pytest.raises(ValueError, match="maps to"):
        mesh.reference_table(terms, {"D2": descriptors["D2"]}, supplementary)


def test_the_table_is_written_with_its_acknowledgement_and_read_back(tmp_path: Path) -> None:
    terms = {"D1": "Neoplasms"}
    table = mesh.reference_table(terms, {"D1": ("Neoplasms", ["C04"])}, {})
    path = mesh.write_reference(table, tmp_path / "reference" / "mesh.csv")
    assert path.read_text(encoding="utf-8").startswith("# MeSH 2025, courtesy of the U.S.")
    assert mesh.read_reference(path).equals(table)
    bare = tmp_path / "bare.csv"
    bare.write_text(table.to_csv(index=False), encoding="utf-8")
    with pytest.raises(ValueError, match="acknowledgement"):
        mesh.read_reference(bare)
