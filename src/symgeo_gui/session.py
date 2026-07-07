"""GUI sessions: an operation log replayed into a fresh SymGeo Solver.

Every gesture in the GUI is one declarative operation (create object, post
constraint, declare goal).  The session stores the ordered operation log plus
the user's sketch positions; the Solver model is rebuilt by replay, which
makes undo trivial (pop the last operation) and keeps the GUI a thin view
over the DSL.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from typing import Any

from symgeo.api import predicates as preds
from symgeo.api.solver import Solution, Solver

# Constraint predicates the GUI may post: name -> (builder, arity).
CONSTRAINTS: dict[str, Any] = {
    "equal": preds.equal,
    "parallel": preds.parallel,
    "perpendicular": preds.perpendicular,
    "right": preds.right,
    "collinear": preds.collinear,
    "midpoint": preds.midpoint,
    "on_circle": preds.on_circle,
    "on_segment": preds.on_segment,
    "distance": preds.distance,
    "angle_value": preds.angle_value,
    "ratio": preds.ratio,
    "bisector": preds.bisector,
    "tangent": preds.tangent,
    "concyclic": preds.concyclic,
}

OBJECT_TYPES = {"point", "segment", "triangle", "square", "rectangle", "polygon", "circle"}


@dataclass
class Operation:
    """One replayable declarative step."""

    kind: str  # "object" | "constraint" | "goal"
    payload: dict[str, Any] = field(default_factory=dict)


@dataclass
class GuiSession:
    """Operation log + sketch positions for one GUI canvas."""

    session_id: str
    ops: list[Operation] = field(default_factory=list)
    sketch: dict[str, tuple[float, float]] = field(default_factory=dict)
    last_solution: Solution | None = None

    def add_object(self, obj_type: str, args: dict[str, Any]) -> None:
        if obj_type not in OBJECT_TYPES:
            raise ValueError(f"unknown object type {obj_type!r}")
        self.ops.append(Operation("object", {"type": obj_type, **args}))
        for name, pos in (args.get("positions") or {}).items():
            self.sketch[str(name)] = (float(pos[0]), float(pos[1]))

    def add_constraint(self, predicate: str, args: list[Any]) -> None:
        if predicate not in CONSTRAINTS:
            raise ValueError(f"unknown predicate {predicate!r}")
        CONSTRAINTS[predicate](*args)  # validate eagerly so bad ops never enter the log
        self.ops.append(Operation("constraint", {"predicate": predicate, "args": args}))

    def add_goal(self, target: str) -> None:
        self.ops.append(Operation("goal", {"target": target}))

    def undo(self) -> Operation | None:
        return self.ops.pop() if self.ops else None

    # -- replay ------------------------------------------------------------

    def build_solver(self) -> Solver:
        s = Solver()
        for op in self.ops:
            if op.kind == "object":
                self._replay_object(s, op.payload)
            elif op.kind == "constraint":
                fact = CONSTRAINTS[op.payload["predicate"]](*op.payload["args"])
                s.post(fact)
            elif op.kind == "goal":
                target = op.payload["target"]
                s.add_unknown(target)
                s.add_goal(target)
        return s

    @staticmethod
    def _replay_object(s: Solver, p: dict[str, Any]) -> None:
        t = p["type"]
        if t == "point":
            s.point(p["name"])
        elif t == "segment":
            s.segment(p["a"], p["b"])
            s.point(p["a"])
            s.point(p["b"])
        elif t == "triangle":
            s.triangle(p["name"])
        elif t == "square":
            s.square(p["name"])
        elif t == "rectangle":
            s.rectangle(p["name"])
        elif t == "polygon":
            s.polygon(size=len(p["name"]), name=p["name"])
        elif t == "circle":
            s.circle(p["center"], p.get("radius_label", "r"))
            s.point(p["center"])

    # -- views -------------------------------------------------------------

    def state(self) -> dict[str, Any]:
        solver = self.build_solver()
        model = solver.model
        objects = [
            {"type": o.geo_type, "name": o.name, "id": o.id} for o in model.objects.all_objects()
        ]
        facts = [{"predicate": f.predicate, "args": [str(a) for a in f.args]} for f in model.facts]
        points = sorted(o.name for o in model.objects.all_objects() if o.geo_type == "Point")
        sol = self.last_solution
        return {
            "session_id": self.session_id,
            "objects": objects,
            "facts": facts,
            "points": points,
            "sketch": {k: list(v) for k, v in self.sketch.items()},
            "solution": _solution_view(sol),
        }


def _solution_view(sol: Solution | None) -> dict[str, Any] | None:
    if sol is None:
        return None
    return {
        "values": {k: float(v) for k, v in sol.values.items()},
        "provenance": sol.provenance,
        "trace": sol.trace,
        "coordinates": (
            {k: list(v) for k, v in sol.coordinates.items()} if sol.coordinates else None
        ),
    }


class SessionStore:
    """In-memory session registry (single-process dev server)."""

    def __init__(self) -> None:
        self._sessions: dict[str, GuiSession] = {}

    def create(self) -> GuiSession:
        sid = uuid.uuid4().hex[:12]
        session = GuiSession(session_id=sid)
        self._sessions[sid] = session
        return session

    def get(self, sid: str) -> GuiSession:
        if sid not in self._sessions:
            raise KeyError(sid)
        return self._sessions[sid]
