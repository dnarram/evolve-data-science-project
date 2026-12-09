"""Hand-built API study records for tests."""

from typing import Any


def study(
    nct: str,
    *,
    study_type: str = "INTERVENTIONAL",
    enrollment_type: str | None = "ACTUAL",
    start: str | None = "2015-03-01",
    completion: str | None = "2018-06-30",
    meshes: tuple[str, ...] = (),
    ancestors: tuple[str, ...] = ("Neoplasms",),
    countries: tuple[str, ...] = ("Spain",),
) -> dict[str, Any]:
    status: dict[str, Any] = {"overallStatus": "COMPLETED"}
    if start is not None:
        status["startDateStruct"] = {"date": start}
    if completion is not None:
        status["primaryCompletionDateStruct"] = {"date": completion}
    design: dict[str, Any] = {"studyType": study_type, "phases": ["PHASE2"]}
    if enrollment_type is not None:
        design["enrollmentInfo"] = {"count": 40, "type": enrollment_type}
    return {
        "protocolSection": {
            "identificationModule": {"nctId": nct, "briefTitle": f"Trial {nct}"},
            "statusModule": status,
            "designModule": design,
            "contactsLocationsModule": {
                "locations": [
                    {"facility": f"Site {i}", "city": "City", "country": c}
                    for i, c in enumerate(countries)
                ]
            },
        },
        "derivedSection": {
            "conditionBrowseModule": {
                "meshes": [{"id": "D0", "term": t} for t in meshes],
                "ancestors": [{"id": "D1", "term": t} for t in ancestors],
            }
        },
    }
