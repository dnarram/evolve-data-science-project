import random
from collections import Counter

import pandas as pd
import pytest

from siteforge.datasets.province import Placed
from siteforge.entity_resolution import cluster as cl
from siteforge.entity_resolution import cluster_v3 as c3
from siteforge.entity_resolution.campus_v3 import CampusRule, NameRow


def _row(province: str | None) -> NameRow:
    return NameRow(Placed(province, "postal_code" if province else "unknown"))


def _records(
    keys: list[str],
    provinces: list[dict[str, int]] | None = None,
    shared: list[str] | None = None,
    occurrences: list[int] | None = None,
) -> pd.DataFrame:
    provinces = provinces or [{} for _ in keys]
    return pd.DataFrame(
        {
            "key": keys,
            "name_normalized": [key.split(" [")[0] for key in keys],
            "occurrences": occurrences or [1] * len(keys),
            "cities": [()] * len(keys),
            "province_rows": [tuple(sorted(p.items())) for p in provinces],
            "provinces": [frozenset(k for k, n in p.items() if n >= 2) for p in provinces],
            "shared": shared or [""] * len(keys),
        }
    )


def _scored(*pairs: tuple[int, int, float]) -> pd.DataFrame:
    return pd.DataFrame(pairs, columns=["left_index", "right_index", "score"])


def _partition(component: list[int]) -> set[frozenset[int]]:
    groups: dict[int, set[int]] = {}
    for position, label in enumerate(component):
        groups.setdefault(label, set()).add(position)
    return {frozenset(group) for group in groups.values()}


@pytest.mark.parametrize("seed", range(6))
def test_with_no_unit_and_no_veto_it_is_version_2s_average_linkage(seed: int) -> None:
    rng = random.Random(seed)
    names = sorted({f"name {rng.randrange(400)}" for _ in range(40)})
    pairs = {
        (i, j): round(rng.random(), 3)
        for i in range(len(names))
        for j in range(i + 1, len(names))
        if rng.random() < 0.3
    }
    scored = _scored(*((i, j, score) for (i, j), score in sorted(pairs.items())))
    records = _records(names)
    ours = c3.average_linkage_v3(scored, names, 0.5, c3.places(records))
    theirs = cl._average_linkage(scored, names, 0.5)
    assert _partition(ours) == _partition(theirs)
    assert ours == theirs


def test_units_of_one_name_are_never_merged() -> None:
    keys = ["cun [28]", "cun [31]", "clinica cun"]
    records = _records(keys, [{"28": 3}, {"31": 4}, {}], ["cun", "cun", ""])
    scored = _scored((0, 1, 1.0), (0, 2, 0.9), (1, 2, 0.9))
    component = c3.average_linkage_v3(scored, keys, 0.5, c3.places(records))
    assert component[0] != component[1]
    assert component[2] in (component[0], component[1])


def test_v1_keeps_apart_provinces_that_share_none() -> None:
    keys = ["hospital general a", "hospital general b", "hospital general c"]
    records = _records(keys, [{"03": 3}, {"45": 2}, {"03": 1}])
    scored = _scored((0, 1, 0.9), (0, 2, 0.8))
    apart = c3.average_linkage_v3(scored, keys, 0.5, c3.places(records), c3.V1)
    assert apart[0] != apart[1]
    # A province from a single row does not count: it vetoes nothing.
    assert apart[0] == apart[2]
    together = c3.average_linkage_v3(scored, keys, 0.5, c3.places(records))
    assert together[0] == together[1]


def test_v2_compares_main_provinces_and_a_tie_vetoes_nothing() -> None:
    a, b = c3.Place(rows=Counter({"03": 3, "45": 1})), c3.Place(rows=Counter({"45": 2}))
    tied = c3.Place(rows=Counter({"03": 1, "45": 1}))
    assert c3.kept_apart(a, b, c3.V2)
    assert not c3.kept_apart(tied, b, c3.V2)
    assert not c3.kept_apart(c3.Place(), b, c3.V2)
    assert not c3.kept_apart(a, b, c3.NO_VETO)
    assert c3.main_province({}) is None
    with pytest.raises(ValueError, match="unknown veto"):
        c3.kept_apart(a, b, "v9")


def test_a_veto_refused_once_is_offered_again_after_a_merge() -> None:
    # 0 and 1 are in different provinces; once 1 joins 2, whose province is 0's, the union's
    # provinces meet 0's under V1 and the merge is offered again.
    keys = ["a", "b", "c"]
    records = _records(keys, [{"08": 2}, {"17": 2}, {"08": 2, "17": 2}])
    scored = _scored((0, 1, 0.95), (1, 2, 0.9), (0, 2, 0.9))
    component = c3.average_linkage_v3(scored, keys, 0.5, c3.places(records), c3.V1)
    assert len(set(component)) == 1


def test_the_strict_pass_joins_one_province_with_enough_links() -> None:
    keys = [f"vall {i}" for i in range(4)] + [f"hebron {i}" for i in range(4)] + ["other"]
    provinces = [{"08": 2}] * 8 + [{"28": 2}]
    records = _records(keys, provinces)
    component = [0, 0, 0, 0, 4, 4, 4, 4, 8]
    links = [(i, 4 + j, 0.97) for i in range(4) for j in range(4)]
    scored = _scored(*links, (0, 8, 0.99), (1, 8, 0.99))
    start = c3.places(records)
    joined = c3.strict_pass(component, scored, 0.95, 15, start, c3.V1)
    assert joined[0] == joined[4] != joined[8]
    assert c3.strict_pass(component, scored, 0.95, 20, start, c3.V1) == component
    assert c3.strict_pass(component, scored, 0.95, 0, start, c3.V1) == component
    # Two links reach a component of another province: never joined.
    assert c3.strict_pass(component, scored, 0.95, 2, start, c3.V1)[8] == 8


def test_campus_rules_move_names_to_the_site_of_their_province() -> None:
    keys = ["vhio", "vall d hebron", "hospital vall d hebron", "vall d hebron [28]", "otro"]
    texts = [key.split(" [")[0] for key in keys]
    records = _records(keys, [{"08": 2}, {"08": 3}, {"08": 2}, {"28": 2}, {"08": 9}])
    component = [0, 1, 1, 3, 4]
    rule = CampusRule("vhio", "vall d hebron", "08", ("vhio",), province="08")
    targets = c3.campus_targets(
        component, keys, texts, c3.places(records), {"vhio": ("vhio",)}, [rule]
    )
    assert targets == {0: 1}
    # With no site of the province holding the phrase, the moved names form their own site.
    alone = c3.campus_targets(
        [0, 1, 1, 3, 4], keys, texts, c3.places(_records(keys)), {"vhio": ("vhio",)}, [rule]
    )
    assert alone == {0: 5}


def test_site_identifiers_follow_version_2s_rule() -> None:
    labels = [0, 0, 1, 2]
    keys = ["la paz", "hospital la paz", "la paz [28]", "del mar"]
    assert c3.site_identifiers(labels, keys, [5, 9, 1, 2]) == [
        "hospital-la-paz",
        "hospital-la-paz",
        "la-paz-28",
        "del-mar",
    ]
    assert c3.site_identifiers([0, 1], ["a b", "a-b"], [1, 1]) == ["a-b", "a-b-2"]


def test_name_units_split_shared_names_by_province() -> None:
    names = ["CUN Pamplona", "CUN Pamplona", "CUN", "CUN", "CUN", "Hospital X"]
    cities = ["Pamplona", None, "Madrid", "Madrid", "Pamplona", "Toledo"]
    rows = [_row("31"), _row("31"), _row("28"), _row("28"), _row(None), _row("45")]
    units = c3.name_units(names, cities, rows, str.lower, {"cun": frozenset({"28"})})
    records = units.records.set_index("key")
    assert list(records.index) == ["cun [28]", "cun pamplona", "hospital x"]
    assert records.loc["cun [28]", "shared"] == "cun"
    assert records.loc["cun [28]", "occurrences"] == 2
    assert records.loc["cun pamplona", "provinces"] == frozenset({"31"})
    assert records.loc["cun pamplona", "cities"] == ("Pamplona",)
    assert records.loc["hospital x", "provinces"] == frozenset()
    assert units.no_unit == 1
    assert "CUN" not in units.raw_keys and units.raw_keys["Hospital X"] == "hospital x"
    assert len(units.rows["cun [28]"]) == 2


def _resolution(**kwargs: object) -> c3.ResolutionV3:
    keys = ["vhio", "vall d hebron", "hospital vall d hebron", "general"]
    records = _records(keys, [{"08": 2}, {"08": 3}, {"08": 2}, {"28": 4}], occurrences=[1, 3, 2, 4])
    scored = _scored((0, 1, 0.2), (1, 2, 0.9), (2, 3, 0.97), (1, 3, 0.1))
    rule = CampusRule("vhio", "vall d hebron", "08", ("vhio",), province="08")
    return c3.resolve_v3(records, scored, 0.5, 0.95, **kwargs, rules=[rule])  # type: ignore[arg-type]


def test_resolve_v3_moves_a_name_alone_and_reads_the_signals() -> None:
    # V2 keeps "general", of another province, apart from the Vall d'Hebron names.
    resolution = _resolution(moved={"vhio": ("vhio",)}, veto=c3.V2)
    assert resolution.sites[0] == resolution.sites[1] == resolution.sites[2] != resolution.sites[3]
    assert resolution.moved == frozenset({0})
    site = resolution.sites[1]
    # The name moved in adds no strict group; the clustered piece has two, joined at 0.9.
    assert resolution.strict_groups[site] == 2
    assert resolution.main_province[site] == "08"
    links = resolution.site_links
    assert list(links.columns) == list(c3.LINK_COLUMNS_V3)
    assert links["n_links"].tolist() == [1] and not links["same_province"].iloc[0]


def test_resolve_v3_refuses_what_adr_021_does_not_define() -> None:
    with pytest.raises(ValueError, match="one campus dictionary"):
        _resolution(moved={"vhio": ("vhio",)}, aliases={"vhio": "hebron"})
    with pytest.raises(ValueError, match="needs a veto"):
        _resolution(links=20)
    with pytest.raises(ValueError, match="k must be"):
        _resolution(veto=c3.V1, links=5)


def test_version_2s_file_moves_whole_clusters() -> None:
    resolution = _resolution(aliases={"vhio": "hebron"})
    assert len({resolution.sites[i] for i in range(3)}) == 1
    assert resolution.moved == frozenset()
