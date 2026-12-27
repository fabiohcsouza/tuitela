# Pipeline

A dataflow toy on the node editor: numbers go through sums, products and negations into a result
box, and every box shows its value.

## What it shows

- `NodeEditor` over a `NodeEditorState` kept in the model, with one callback, `on_change`: the
  editor sends an `Edit` (a box moved, a wire drawn or removed, a number changed) and the model
  decides what to do with it.
- The values are computed in topological order after every change. A box with an input left open
  says which one it needs.
- Undo as a tuple of earlier graphs: `u` puts the graph back as it was before the last change.
- The mouse: boxes are dragged, and wires are drawn from one port to another.
- A `Footer` that shows the hints of the editor while a wire is being drawn, and the keys of the
  page otherwise.

## Run

```bash
uv run python examples/pipeline.py
```

## Keys

- `n`: add a number. `a`: add an addition. `m`: add a multiplication. `x`: add a negation.
  `r`: add a result.
- `tab`: select the next box. Arrows: move it. `c`: connect two boxes. `delete`: remove.
- `+` and `-`: change the selected number. `u`: undo. `o`: arrange the boxes.
- `?`: help. `q`: quit.

![Pipeline: a number changes and the values flow; a box is wired with the mouse](../../assets/images/pipeline-demo.gif)

[Source](../../examples/pipeline.py)
