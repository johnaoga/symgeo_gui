# SymGeo GUI

An interactive graphical front-end for [SymGeo](https://github.com/johnaoga/symgeo).
Every gesture on the canvas emits exactly one call of SymGeo's declarative API —
the GUI is a thin view over the DSL, which is only possible because the solver
operates on geometric objects and predicates rather than coordinates.

## Modes

1. **Draw** — place points, segments, triangles, circles on the canvas.
2. **Constrain** — select objects; context buttons offer only the predicates
   valid for the selection (two segments → equal/parallel/perpendicular; three
   points → right angle/angle value/collinear; point+segment → midpoint/on;
   one segment → length…).
3. **Solve** — runs the full SymGeo pipeline; the figure animates from your
   sketch to the solved configuration, with a provenance badge
   (symbolic / algebraic / numeric) and the step-by-step proof trace.
4. **Measure** — select 2 points (distance) or 3 points (angle) and click
   Measure; the value is solved on demand.
5. **Discover** — mines candidate theorems from the drawn configuration
   (`derive_rules`), with proved/plausible badges.

## Run

```bash
# from a venv that has symgeo installed (e.g. pip install -e ../symgeo)
pip install -e ".[dev]"
uvicorn symgeo_gui.app:app --reload
# open http://127.0.0.1:8000
```

## Quick demo (the "two segments equalize" scenario)

1. Triangle tool → click three vertices.
2. Select tool → click side AB, click side AC → press **equal**.
3. Select side BC → **length…** → 6.
4. **Solve** → the triangle animates into an isosceles shape.
5. Select A, B → **Measure** → distance with provenance badge.
