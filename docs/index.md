---
title: tuitela
description: Terminal UIs in pure Python, with no dependencies.
template: home.html
home:
  name: tuitela
  buttons:
    - { label: Get started, href: getting-started/ }
    - { label: Components, href: components/button/ }
    - { label: GitHub, href: "https://github.com/fabiohcsouza/tuitela" }
  picture:
    light: assets/images/demo.gif
    dark: assets/images/demo.gif
    alt: The demo of tuitela, moving through its pages, filling in a form and opening a dialog
  highlights:
    - { icon: lucide/refresh-cw, title: "Model, update, view", text: "All the state is one value. A function draws it." }
    - { icon: lucide/layout-grid, title: Widgets that wire themselves, text: "A widget takes its state from your model. There is no binding code." }
    - { icon: lucide/flask-conical, title: Tests without a terminal, text: "A test presses keys and reads the screen." }
    - { icon: lucide/package, title: Nothing else to install, text: "Standard library only, on Linux, macOS and Windows." }
  install:
    - { label: uv, command: uv add tuitela }
    - { label: pip, command: pip install tuitela }
---

To see every widget before you install anything, run `uvx tuitela`.
