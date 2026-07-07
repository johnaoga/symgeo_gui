"""End-to-end API scenario: the GUI's flagship interaction, headless.

Draw a triangle, post equal(AB, AC) and a length for BC plus a base angle,
solve, and verify the two selected segments actually equalized in the solved
coordinates — the exact scenario the GUI demos.
"""

from __future__ import annotations

import math

from fastapi.testclient import TestClient

from symgeo_gui.app import app

client = TestClient(app)


def _dist(coords: dict[str, list[float]], a: str, b: str) -> float:
    return math.hypot(coords[b][0] - coords[a][0], coords[b][1] - coords[a][1])


class TestScenario:
    def test_triangle_equalize_and_measure(self) -> None:
        sid = client.post("/api/session").json()["session_id"]

        r = client.post(
            f"/api/session/{sid}/object",
            json={
                "type": "triangle",
                "name": "ABC",
                "positions": {"A": [100, 100], "B": [300, 120], "C": [180, 320]},
            },
        )
        assert r.status_code == 200
        assert {"A", "B", "C"} <= set(r.json()["points"])

        # equalize two sides, pin the base and one base angle (isosceles, rigid)
        for predicate, args in [
            ("equal", ["AB", "AC"]),
            ("distance", ["B", "C", 6.0]),
            ("angle_value", ["ABC", 50.0]),
        ]:
            r = client.post(
                f"/api/session/{sid}/constraint", json={"predicate": predicate, "args": args}
            )
            assert r.status_code == 200, r.text

        r = client.post(f"/api/session/{sid}/solve", json={"targets": ["AB"]})
        assert r.status_code == 200
        sol = r.json()["solution"]
        assert sol is not None
        assert sol["values"].get("AB") is not None
        coords = sol["coordinates"]
        assert coords is not None
        # the two constrained segments really equalized
        assert math.isclose(_dist(coords, "A", "B"), _dist(coords, "A", "C"), rel_tol=1e-3)
        assert math.isclose(_dist(coords, "B", "C"), 6.0, rel_tol=1e-3)

        # measure a distance on demand
        r = client.post(
            f"/api/session/{sid}/query", json={"kind": "distance", "points": ["A", "B"]}
        )
        assert r.status_code == 200
        q = r.json()
        assert q["target"] == "AB"
        assert q["value"] is not None
        assert q["provenance"] in {"symbolic", "symbolic+auxiliary", "algebraic", "numeric"}

    def test_undo_removes_last_constraint(self) -> None:
        sid = client.post("/api/session").json()["session_id"]
        client.post(
            f"/api/session/{sid}/object",
            json={"type": "triangle", "name": "ABC", "positions": {}},
        )
        client.post(
            f"/api/session/{sid}/constraint", json={"predicate": "equal", "args": ["AB", "AC"]}
        )
        n_before = len(client.get(f"/api/session/{sid}").json()["facts"])
        client.post(f"/api/session/{sid}/undo")
        n_after = len(client.get(f"/api/session/{sid}").json()["facts"])
        assert n_after == n_before - 1

    def test_invalid_predicate_rejected(self) -> None:
        sid = client.post("/api/session").json()["session_id"]
        r = client.post(
            f"/api/session/{sid}/constraint", json={"predicate": "frobnicate", "args": []}
        )
        assert r.status_code == 422

    def test_discover_on_thales_configuration(self) -> None:
        sid = client.post("/api/session").json()["session_id"]
        client.post(
            f"/api/session/{sid}/object",
            json={"type": "circle", "center": "O", "positions": {"O": [200, 200]}},
        )
        for p in ("A", "B", "M"):
            client.post(
                f"/api/session/{sid}/object", json={"type": "point", "name": p, "positions": {}}
            )
        cname = "Circle(O,r)"
        for predicate, args in [
            ("on_circle", ["A", cname]),
            ("on_circle", ["B", cname]),
            ("on_circle", ["M", cname]),
            ("midpoint", ["O", "AB"]),
        ]:
            r = client.post(
                f"/api/session/{sid}/constraint", json={"predicate": predicate, "args": args}
            )
            assert r.status_code == 200, r.text
        r = client.post(f"/api/session/{sid}/discover")
        assert r.status_code == 200
        rules = r.json()["rules"]
        assert any(
            "right(angle(A,M,B))" == c["conclusion"] and c["status"] == "proved" for c in rules
        ), [c["conclusion"] for c in rules]
