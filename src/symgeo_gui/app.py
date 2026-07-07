"""FastAPI backend for SymGeo-GUI.

Every endpoint is a thin JSON wrapper over the SymGeo declarative API: the
GUI's gestures arrive as object/constraint/goal operations, are replayed into
a Solver, and solve results (values + provenance + trace + coordinates) go
back to the canvas.

Run with:  uvicorn symgeo_gui.app:app --reload
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from symgeo_gui.session import GuiSession, SessionStore

app = FastAPI(title="SymGeo GUI")
store = SessionStore()

_STATIC = Path(__file__).resolve().parent.parent.parent / "static"


class ObjectRequest(BaseModel):
    type: str
    name: str | None = None
    a: str | None = None
    b: str | None = None
    center: str | None = None
    radius_label: str = "r"
    positions: dict[str, tuple[float, float]] = Field(default_factory=dict)


class ConstraintRequest(BaseModel):
    predicate: str
    args: list[Any]


class SolveRequest(BaseModel):
    values: dict[str, float] = Field(default_factory=dict)
    targets: list[str] = Field(default_factory=list)
    enable_aux: bool = False


class QueryRequest(BaseModel):
    kind: str  # "distance" | "angle" | "area"
    points: list[str]
    values: dict[str, float] = Field(default_factory=dict)


def _session(sid: str) -> GuiSession:
    try:
        return store.get(sid)
    except KeyError:
        raise HTTPException(status_code=404, detail=f"no session {sid}") from None


@app.post("/api/session")
def create_session() -> dict[str, Any]:
    return store.create().state()


@app.get("/api/session/{sid}")
def get_session(sid: str) -> dict[str, Any]:
    return _session(sid).state()


@app.post("/api/session/{sid}/object")
def add_object(sid: str, req: ObjectRequest) -> dict[str, Any]:
    session = _session(sid)
    args = {k: v for k, v in req.model_dump().items() if k != "type" and v not in (None, {})}
    try:
        session.add_object(req.type, args)
    except (ValueError, TypeError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    return session.state()


@app.post("/api/session/{sid}/constraint")
def add_constraint(sid: str, req: ConstraintRequest) -> dict[str, Any]:
    session = _session(sid)
    try:
        session.add_constraint(req.predicate, req.args)
    except (ValueError, TypeError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    return session.state()


@app.post("/api/session/{sid}/undo")
def undo(sid: str) -> dict[str, Any]:
    session = _session(sid)
    session.undo()
    session.last_solution = None
    return session.state()


@app.post("/api/session/{sid}/solve")
def solve(sid: str, req: SolveRequest) -> dict[str, Any]:
    session = _session(sid)
    for target in req.targets:
        session.add_goal(target)
    solver = session.build_solver()
    solution = solver.solvefor(req.values or None, enable_aux=req.enable_aux)
    if solution.coordinates is None:
        # Symbolic/algebraic solve: still lay the figure out for the canvas.
        coords = solver.layout(req.values or None)
        if coords is not None:
            solution.coordinates = coords
    session.last_solution = solution
    return session.state()


@app.post("/api/session/{sid}/query")
def query(sid: str, req: QueryRequest) -> dict[str, Any]:
    session = _session(sid)
    if req.kind == "distance" and len(req.points) == 2:
        target = "".join(sorted(req.points))
    elif req.kind == "angle" and len(req.points) == 3:
        left, right_arm = sorted([req.points[0], req.points[2]])
        target = f"{left}{req.points[1]}{right_arm}"
    elif req.kind == "area" and len(req.points) >= 3:
        target = f"area({''.join(req.points)})"
    else:
        raise HTTPException(status_code=422, detail=f"bad query {req.kind}({req.points})")

    solver = session.build_solver()
    solver.add_unknown(target)
    solver.add_goal(target)
    solution = solver.solvefor(req.values or None)
    value = solution.values.get(target)
    return {
        "target": target,
        "value": float(value) if value is not None else None,
        "provenance": solution.provenance,
        "trace": solution.trace,
    }


@app.post("/api/session/{sid}/discover")
def discover(sid: str) -> dict[str, Any]:
    session = _session(sid)
    solver = session.build_solver()
    rules = solver.derive_rules()
    return {
        "rules": [
            {
                "conclusion": r.conclusion,
                "status": r.validation_status,
                "assumptions": r.assumptions,
            }
            for r in rules
        ]
    }


@app.get("/")
def index() -> FileResponse:
    return FileResponse(_STATIC / "index.html")


app.mount("/static", StaticFiles(directory=str(_STATIC)), name="static")
