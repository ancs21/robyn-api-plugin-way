# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Commands

This project uses [uv](https://docs.astral.sh/uv/) and [Robyn](https://robyn.tech).

```bash
uv sync                                       # install deps from pyproject.toml
uv run python app.py                          # run the server (default :8080; set PORT to change)
uv run ty check                               # type check (Astral's ty)

# self-checks (each core module has one under `if __name__ == "__main__"`)
uv run python core/saga.py                          # saga forward run + reverse compensation
PYTHONPATH=. uv run python core/loader.py           # load real plugins against a stub app
PYTHONPATH=. uv run python plugins/external/__init__.py  # external plugin async self-check
```

There is no test framework. Verification is the per-module self-checks above plus
`ty check`. The `compute` plugin needs a Rust toolchain (`cargo`) on PATH; its
Rust compiles on first import.

## Architecture

A plugin-based Robyn API. The host (`app.py`) knows nothing about features: it
injects shared `config`, calls `core.loader.discover_plugins(app)`, and starts.
Adding a feature means dropping a module or folder into `plugins/`; the host
never changes.

The plugin contract is one function:

```python
def register(app) -> None: ...   # mount a SubRouter, inject deps, hook startup
```

`discover_plugins` imports every module in `plugins/` (stdlib `pkgutil` +
`importlib`) and calls `register(app)` on any that has it. Optional module
globals: `PLUGIN_NAME`, `PLUGIN_ORDER` (lower loads first, default 100).

There are four extension seams; most patterns attach to one of them: discovery
(the loader), wiring (`register`), resources (DI via `inject_global` /
`global_dependencies`), orchestration (shared runners like `saga.run_saga`).
`DESIGN.md` explains the rationale and how other patterns compose onto these.

Shared, reusable pieces live in `core/`, not in `plugins/`: `core.loader`
(discovery), `core.saga` (orchestrator), `core.web` (`json_response`). Each
feature is a folder under `plugins/` whose `__init__.py` defines `register`;
`plugins/compute/` also holds `native_compute.rs` next to its Python.

## Robyn and project specifics (non-obvious)

- Custom HTTP status: return `core.web.json_response(body, status)`. A bare dict is
  always 200, and Robyn's tuple form needs a 3-element `(body, headers, status)`;
  a 2-tuple `(body, status)` raises "Tuple should have 3 elements".
- DI is by parameter name, resolved after the request arg via `inspect.signature`.
  Reserved names: `global_dependencies`, `router_dependencies`, `path_params`,
  `query_params`. A handler decorator must use `functools.wraps` to keep the
  signature; an async handler needs an `async def` wrapper (see `upstream_safe`
  in `plugins/external/__init__.py`).
- Plugins import shared code as `from core.web import ...` / `from core.saga
  import ...`; these resolve only with the repo root on `sys.path`. `uv run
  python app.py` works (cwd is root); running a plugin or module directly needs
  `PYTHONPATH=.`.
- Use a standard CPython (pinned in `.python-version`); the free-threaded build
  has no Robyn wheel. In non-TTY environments set `PORT` to avoid Robyn's
  interactive prompt when a port is taken.
- Sync vs async is chosen per plugin: I/O-bound handlers are async (`external`,
  with an `httpx.AsyncClient` and `asyncio.gather`); CPU-bound stay sync
  (`compute`) so a tight loop does not block the event loop.
- Rust (`compute`): `plugins/compute/native_compute.rs` keeps `// rustimport:pyo3`
  as line 1 and pins pyo3 0.29 with its own `#[pymodule]` (rustimport's default
  pyo3 0.18 is too old for current Python). `plugins/compute/__init__.py` adds its
  own folder to `sys.path` so rustimport's import hook finds the `.rs`. The
  compiled `.so` is a gitignored build artifact, rebuilt on import. ty cannot see
  the dynamically built module, so the import carries `# ty: ignore[unresolved-import]`.

## Conventions

- Plugin loading is fail-fast: a broken plugin stops boot rather than being
  skipped silently.
- Non-trivial modules ship a runnable self-check in `if __name__ == "__main__"`
  rather than a separate test suite.
