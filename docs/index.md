---
hide: [navigation, toc]
---

# tuitela

Terminal UIs in pure Python. Your app is one immutable model, an `update` that turns messages into a new model, and a
`view` that draws the model as a tree of widgets.

Python 3.10 or newer, no dependencies, on Linux, macOS and Windows 10 or newer.

=== "uv"

    ```bash
    uv add tuitela
    ```

=== "pip"

    ```bash
    pip install tuitela
    ```

[Getting started](getting-started.md){ .md-button .md-button--primary }
[Gallery](README.md){ .md-button }

![The demo of tuitela: moving through its pages, typing in a form and opening a dialog](../assets/images/demo.gif)

To try this demo without installing anything, run `uvx tuitela`.

<div class="grid cards" markdown>

-   :lucide-refresh-cw:{ .lg .middle } **Model, update and view**

    ---

    How an app works: where a message goes, how a key finds its function, what an effect is.

    [Read the guide](guides/model-update-view.md)

-   :lucide-layout-grid:{ .lg .middle } **Gallery**

    ---

    Every widget in use, with the code of each sample.

    [See the widgets](README.md)

-   :lucide-book-open:{ .lg .middle } **API**

    ---

    Every public name, from the docstrings of the code.

    [Look up a name](api/index.md)

</div>
