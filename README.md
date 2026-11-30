# Blender Extension Template

A starting point for Blender extensions (add-ons), for **Blender 5.2 LTS** and newer.

- **A uv dev setup** whose Python (3.13) matches Blender's, with tests that run both
  outside Blender and inside it.
- **Dependencies the official way.** A PyPI package ships inside the extension zip as a
  wheel, at the version `uv.lock` pins. Nothing is pip-installed or downloaded at runtime.
- **NumPy next to Blender's built-in `mathutils`**, solving the same problem both ways.
- **Every place an extension can show up in Blender's UI**, one small module each. Remove any
  of them by commenting out one line.
- **Debugging from any editor** that speaks DAP, and a packaging command built on Blender's
  own `extension build`.

## Quick start

You need [uv](https://docs.astral.sh/uv/) and Blender 5.2.

```bash
uv sync                                     # dev venv: Python 3.13, the same as Blender 5.2
uv run python tools/fetch_wheels.py         # the bundled wheels, at uv.lock's versions
uv run python tools/dev.py link             # link src/extension_template into Blender
uv run python tools/dev.py run              # start Blender with the extension enabled
```

`link` makes a directory junction on Windows, or a symlink elsewhere. An edit to the source is
live after toggling the extension off and on in Preferences. There's no rebuild and no
reinstall.

`tools/dev.py` finds Blender on `PATH` or in the usual install folders. Set `BLENDER` to the
executable to pick one.

To keep your own Blender profile out of it, set `BLENDER_USER_EXTENSIONS` to a throwaway
folder before `link`, `run` and `test`.

## Tests

```bash
uv run pytest                                # unit tests: no Blender needed
uv run python tools/dev.py test              # the whole suite, inside Blender (real bpy)
uv run python tools/dev.py test -- -k nodes  # anything after -- goes to pytest
```

The in-Blender suite covers:
- every example registering, and unregistering without leaving a menu entry, shortcut or
  handler behind;
- each example registering **on its own**, which is what makes commenting one out safe;
- the operators;
- the NumPy and mathutils fits agreeing.

The unit tests check that the manifest, `pyproject.toml` and `uv.lock` agree.

## Debugging

```bash
uv run python tools/dev.py debug             # Blender, with a debugpy server on port 5678
uv run python tools/dev.py debug --wait      # ...waiting for you to attach before loading
```

This starts a [debugpy](https://github.com/microsoft/debugpy) server inside Blender. Any
editor that speaks the Debug Adapter Protocol can attach to it, so no Blender plugin is
needed. `--wait` holds Blender until you attach, so a breakpoint in `register()` is hit too.

Give your editor the **path mapping** `dev.py debug` prints. Blender imports the extension
through the link, so the code it runs carries the link's paths:

- **With the mapping**, every stop opens the file in `src/`.
- **Without it**, a breakpoint still hits on Windows, because debugpy resolves the junction,
  but the editor opens the linked copy of the file.

Both behaviours were checked with a real DAP client stopping in an operator.

**VS Code**, in `.vscode/launch.json`, with the Python extension installed:

```json
{
  "version": "0.2.0",
  "configurations": [
    {
      "name": "Attach to Blender",
      "type": "debugpy",
      "request": "attach",
      "connect": { "host": "127.0.0.1", "port": 5678 },
      "justMyCode": false,
      "pathMappings": [
        {
          "localRoot": "${workspaceFolder}/src/extension_template",
          "remoteRoot": "<remoteRoot, as dev.py debug prints it>"
        }
      ]
    }
  ]
}
```

**Neovim**, with [nvim-dap](https://github.com/mfussenegger/nvim-dap):

```lua
local dap = require("dap")
dap.adapters.blender = { type = "server", host = "127.0.0.1", port = 5678 }
dap.configurations.python = dap.configurations.python or {}
table.insert(dap.configurations.python, {
  type = "blender",
  request = "attach",
  name = "Attach to Blender",
  justMyCode = false,
  pathMappings = {
    {
      localRoot = vim.fn.getcwd() .. "/src/extension_template",
      remoteRoot = "<remoteRoot, as dev.py debug prints it>",
    },
  },
})
```

**Any other DAP client:** attach to `127.0.0.1:5678` with the same `pathMappings`.

### Editor plugins

These are alternatives to `dev.py`:

- **VS Code:** [blender_vscode](https://github.com/JacquesLucke/blender_vscode) supports
  4.2+ extensions. Point it at the extension in `.vscode/settings.json` with
  `"blender.addonFolders": ["src/extension_template"]`.
  - It starts Blender, links the extension and attaches its debugger itself. It may install
    the packages it needs into Blender's own Python; see its README.
  - Like any linked extension, the bundled wheels aren't unpacked there, so **Compare**
    reports `tabulate` missing. Use `dev.py run`, or install the built zip.
- **Neovim:** as of writing, [blender.nvim](https://github.com/b0o/blender.nvim) finds an
  add-on by `bl_info` in `__init__.py` and loads it as a legacy add-on. This extension has no
  `bl_info`, so use nvim-dap with `dev.py debug`, as above.

## Editors and type checking

- `.python-version` pins 3.13 for uv, pyenv and editors.
- `[tool.pyright]` in `pyproject.toml` points Pylance, pyright and basedpyright at `.venv`,
  so the `bpy` stubs from `fake-bpy-module` are found without activating anything.
- It switches off only the checks that Blender's dynamic API trips, each with its reason
  alongside. The template checks clean:

```bash
uv run --with basedpyright basedpyright     # 0 errors
```

## Build and publish

```bash
uv run python tools/dev.py validate          # Blender's own manifest check
uv run python tools/dev.py build             # the installable zip, into dist/
```

`build` packages with Blender's own `blender --command extension build`, which validates the
manifest and zips the package minus `[build] paths_exclude_pattern`. Before that, it:

- refuses to run if a listed wheel is missing;
- removes this extension's old zips from `dist/`, because Blender writes beside them and
  a same-version zip would look identical.

With `platforms` in the manifest it builds one zip per platform. It prints each zip's size and
SHA-256.

Before publishing, install the zip into a clean profile and check it:

1. Point `BLENDER_USER_RESOURCES` at an empty folder.
2. Install the zip and use the extension a little. A module that was never imported can't
   be flagged.
3. Run Blender's own policy check. It must return `{}`:

```python
import addon_utils
addon_utils._extensions_warnings_get._is_first = True
print(addon_utils._extensions_warnings_get())
```

The template passes that check as it is. It also starts no threads and leaves the
environment untouched.

## Where the examples show up

Each example is one module in `src/extension_template/`, listed in `EXAMPLES` in
`__init__.py`. It owns its operators, UI and hooks, and depends only on the core
(`properties.py`, `operators.py`).

| Module | Where to look in Blender | What it shows |
|---|---|---|
| `ui_sidebar.py` | 3D Viewport › Sidebar (N) › **Template** | The actions, then **every widget** in collapsible sections: text, buttons, toggles, numbers, vectors and colour, enums, text input, datablocks, progress, layouts, menus and popovers. Also a UIList, and a panel with a checkbox in its header |
| `ui_properties_editor.py` | Properties editor: Object, Data, Material, Modifiers, Constraints, Physics, Scene, Render, Output, View Layer, World | A panel in each tab, generated from a table |
| `ui_editor_sidebars.py` | Sidebar of the Image Editor, Sequencer, Clip Editor, Text Editor, Graph Editor, Dope Sheet, NLA and Spreadsheet | A Template tab in each |
| `ui_menus.py` | Top bar **Template** menu; Object menu; Add › Mesh; right-click in Object and Edit mode; Outliner right-click; File › Import and Export; Help; menus in five other editors | A menu with a submenu, entries appended to built-in menus, an Add Mesh operator, and Import/Export operators with a file browser |
| `ui_header.py` | 3D Viewport header, Node Editor header, status bar | Small buttons and a label |
| `ui_popups.py` | F3 search, or the window icon in the 3D Viewport header | A confirmation, a dialog, a popup message, reports at each level, a progress indicator, a popover |
| `ui_pie.py` | **Ctrl+Shift+Alt+T** in the 3D Viewport | A pie menu with its shortcut in the add-on keymap |
| `ui_nodes.py` | Node editors: Shift+A, and Sidebar › Template | Node groups for **Geometry Nodes, Shader and Compositor**, a Geometry Nodes modifier, and a node tool (Object › Unassigned) |
| `ui_tool.py` | 3D Viewport toolbar (T), Object mode | A tool: click to drop an Empty |
| `ui_gizmo.py` | On the active object, once turned on in Sidebar › Template › Viewport Extras | An arrow gizmo dragging a property |
| `ui_overlay.py` | Bottom left of the 3D Viewport, turned on the same way | Text drawn with a draw handler |
| `preferences.py` | Edit › Preferences › Add-ons › Extension Template | Add-on preferences |
| `handlers.py` | Sidebar › Template › Status | App handlers for scene updates and file loads |

**To drop an example:** comment out its line in `EXAMPLES`, then delete the file. The tests
read `EXAMPLES` from the source, so nothing else needs editing.

### Not included for now

These are possible places too, not yet shown:

- **Asset shelves** (`bpy.types.AssetShelf`), which need assets to display;
- **modal operators**, which run until the user confirms or cancels;
- **timers** (`bpy.app.timers`), which call a function after a delay.

## Dependencies

Blender extensions may not install anything at runtime. The
[Python Wheels](https://docs.blender.org/manual/en/latest/advanced/extensions/python_wheels.html)
page of the Blender manual describes the one sanctioned route. A dependency is one of three
kinds:

| Kind | Example here | What to do |
|---|---|---|
| **Already in Blender** | `numpy` (2.3.4 in Blender 5.2), `mathutils`, `bmesh`, `gpu`, `blf` | Just import it. **Never bundle it.** A second NumPy can shadow Blender's, and extensions.blender.org rejects the extension |
| **On PyPI** | `tabulate`, which formats the comparison report | Add it to `pyproject.toml`'s `dependencies` and to `PACKAGES` in `tools/fetch_wheels.py`, then run `uv lock` and `tools/fetch_wheels.py` |
| **Not on PyPI** | none | Copy its source under the package, for example `src/extension_template/vendor/<name>/`. Import it relatively (`from .vendor import name`) and keep its license |

`tools/fetch_wheels.py` downloads each package at **the version `uv.lock` pins**, so the zip
holds exactly what the tests ran against. It then writes the `wheels` list in
`blender_manifest.toml`.

It refuses:
- a package that isn't locked;
- one the lock holds at two versions;
- anything Blender already ships.

To move a package: `uv lock --upgrade-package <name>`, then fetch again.

Dependencies of dependencies are listed explicitly, because the download runs with
`--no-deps`. Resolving automatically drags in optional extras the extension never imports.

**A compiled dependency** ships one wheel per platform. `fetch_wheels.py` already downloads
for Windows, Linux and macOS. Add `platforms = ["windows-x64", "linux-x64", "macos-arm64"]`
to the manifest, and `tools/dev.py build` then makes one zip per platform
(`--split-platforms`), each carrying only its own wheels.

**During development**, a linked extension is never installed, so Blender never unpacks its
wheels. `tools/dev_bootstrap.py` appends the dev venv's `site-packages` instead, which holds
the same versions. It's appended, not prepended, so Blender's own NumPy keeps priority. The
shipped extension never touches `sys.path`.

## NumPy or mathutils?

**Fit Plane** fits a plane through the selected vertices of the active mesh, or all of them
when none are selected, and marks it with an arrow Empty. **Compare** runs it both ways and
writes a table to a Text datablock called *Template Report*:

```text
method     normal                               RMS distance    time (ms)
---------  ---------------------------------  --------------  -----------
numpy      (+0.458013, -0.295520, +0.838387)     2.9871e-16         0.315
mathutils  (+0.458013, -0.295520, +0.838387)     4.08716e-08        0.762
```

- **NumPy** (`core/plane_numpy.py`) solves it the usual way: a least-squares fit via
  `numpy.linalg.svd`. `foreach_get` reads every vertex coordinate in one call, which is the
  idiom to use whenever NumPy meets Blender data.
- **mathutils** (`core/plane_mathutils.py`) has no SVD and no eigensolver, but doesn't need
  one. The normal is the covariance matrix's eigenvector with the smallest eigenvalue, and
  **inverse iteration** finds it with a 3 × 3 inverse and matrix–vector products.

  It's slower on big meshes, because of a Python loop. It's also **single precision**:
  `mathutils` stores 32-bit floats, so it agrees with NumPy to about 1e-7, which is the RMS
  column above.

So NumPy is the fast, precise default, and it ships with every Blender. `mathutils` covers
small jobs, and the vector and matrix types Blender's own API hands you.

## Make it yours

1. **Rename the package.** The folder `src/extension_template` must match the manifest's
   `id`.
2. **Edit `blender_manifest.toml`:**
   - `id`, `name`, `tagline` (at most 64 characters, no final full stop);
   - `maintainer`, `website`, `tags`, `copyright`;
   - `permissions`: `files` here. Add `network` only if you check `bpy.app.online_access`.
3. **Edit `pyproject.toml`:** `name`, `description`, `authors`. Keep `version` equal to the
   manifest's; a unit test checks it.
4. **Replace the prefixes:**
   - the operator prefix `template.`;
   - the class prefix `TEMPLATE_`;
   - the scene property `template`;
   - `WEBSITE` in `ui_menus.py`.
5. **Drop the examples you don't need**, as above.

The template sticks to the extension guidelines, and yours should too:

- relative imports only, with no `bl_ext` in the code and no changes to `sys.path`;
- files written only where the user chose, or under `bpy.utils.extension_path_user()`;
- no threads, and no network access unless declared and `bpy.app.online_access` is on;
- everything `register()` adds is removed by `unregister()`: menu entries, keymaps,
  handlers and draw handlers;
- keymaps go in the **add-on** keyconfig;
- a draw handler puts back any GPU state it changes, because Blender doesn't reset state
  between handlers.

## Layout

```text
src/extension_template/     the extension: this folder is what gets zipped
    blender_manifest.toml   metadata, permissions and wheels (no bl_info)
    __init__.py             CORE and EXAMPLES: register() and unregister()
    properties.py           scene.template: one property of every kind
    operators.py            the shared actions
    geometry.py             reading vertices, and the two fits
    core/                   pure calculations, free of bpy
    ui_*.py, preferences.py, handlers.py    one example each
    wheels/                 fetched by tools/fetch_wheels.py (gitignored)
tools/
    dev.py                  link, run, debug, test, validate, build
    dev_bootstrap.py        runs inside Blender in development only
    fetch_wheels.py         bundled wheels at uv.lock's versions
tests/
    unit/                   no Blender: uv run pytest
    integration/            inside Blender: tools/dev.py test
```

## License

GPL-3.0-or-later, which a Blender add-on needs because it links `bpy`. See `LICENSE`. The
bundled `tabulate` wheel is MIT and ships unmodified, with its license inside the wheel.
