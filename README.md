# robyn-api-plugin-way

A small, working example of a plugin architecture for a [Robyn](https://robyn.tech)
API. The host loads whatever lives in `plugins/` and starts. You add a feature by
dropping in a file; the host never changes.

It also works as a reference for wiring common patterns into Robyn: dependency
injection, a saga, an external-API adapter, async I/O, Scalar API docs, and
calling Rust from a handler.

## Quick start

This project uses [uv](https://docs.astral.sh/uv/).

```bash
uv sync                  # create the venv and install deps from pyproject.toml
uv run python app.py     # serves http://localhost:8080  (set PORT to change it)
```

```bash
curl localhost:8080/                            # {"app": ..., "plugins": [...]}
curl localhost:8080/health/
curl -X POST localhost:8080/api/users/ -d '{"name":"ada"}'
curl localhost:8080/api/users/
```

Needs Python 3.9+ (any standard CPython; the free-threaded build has no Robyn
wheel yet). The `compute` plugin also needs a Rust toolchain (`cargo`); see
[Calling Rust](#calling-rust) if you would rather skip it.

## Adding a plugin

A plugin is any module or package under `plugins/` that defines one function:

```python
def register(app) -> None:
    # wire yourself in: SubRouter + app.include_router, app.inject_global,
    # app.startup_handler, app.before_request, and so on.
```

On boot, `core.loader.discover_plugins(app)` imports every entry in `plugins/`
and calls `register(app)` on each one that has it. A single `.py` file and a
folder with an `__init__.py` both work, so a feature can grow from one file to
several without changing how it loads. That is the whole contract. No base
class, no manifest, no registry to keep in sync.

Two optional module-level settings:

```python
PLUGIN_NAME = "billing"   # display name (defaults to the module name)
PLUGIN_ORDER = 0          # load order, lower first (defaults to 100)
```

## What's included

Each plugin is a small, self-contained example of one thing:

| Plugin | Shows |
|---|---|
| `health` | the basics: a SubRouter, a startup hook, and `PLUGIN_ORDER` (loads first) |
| `users` | CRUD over a store the plugin injects itself, read back through DI |
| `orders` | a place-order saga (reserve, charge, confirm) with reverse compensation on failure |
| `external` | an async outbound adapter to JSONPlaceholder via an injected `httpx` client |
| `docs` | a [Scalar](https://scalar.com) API reference at `/scalar/` |
| `compute` | CPU-bound work in Rust, with a Python baseline to compare against |

## How it uses Robyn

Each plugin owns a `SubRouter` with a prefix and mounts it with
`app.include_router`, so routes never collide. Shared resources go through
`app.inject_global(...)` and come back via the `global_dependencies` argument in
any handler. The host injects `config`; plugins inject their own stores and
clients. Lifecycle hooks (`app.startup_handler`, `app.shutdown_handler`) are
registered the same way, per plugin.

## Dependency injection

DI is how features get their resources without importing each other. A handler
asks for a name, and the host or another plugin supplies the value:

```python
def register(app):
    app.inject_global(user_store={})

@router.get("/")
def list_users(global_dependencies):
    return {"users": list(global_dependencies["user_store"].values())}
```

Swap the store for a database handle in one line and the handlers stay the same.
Tests pass a fake.

## Saga

`orders` runs a place-order transaction as a saga: a list of `(name, do, undo)`
steps. `saga.run_saga` runs them in order, and if any step fails it runs the
completed steps' `undo` in reverse. So a declined payment releases the stock
that was already reserved.

```bash
curl -X POST localhost:8080/api/orders/ -d '{"sku":"widget","qty":1,"amount":50}'  # ok
curl -X POST localhost:8080/api/orders/ -d '{"sku":"widget","qty":1,"amount":0}'   # declined; stock released
```

## External API

`external` wraps JSONPlaceholder behind an async `HttpClient` (base URL, timeout,
error translation) injected as `jsonplaceholder`. Handlers call the client, never
`httpx` directly, so it is swappable and configurable. `user_summary` runs its
two upstream calls at the same time with `asyncio.gather`.

```bash
curl 'localhost:8080/external/posts?limit=5'
curl localhost:8080/external/posts/1
curl localhost:8080/external/users/1/summary   # user + post count
```

Because these handlers are `async`, one worker can hold many in-flight requests
at once. CPU-bound plugins like `compute` stay synchronous on purpose, so they
run in the worker pool instead of blocking the event loop.

## API docs

Robyn serves the OpenAPI spec at `/openapi.json` and Swagger UI at `/docs`. The
`docs` plugin adds a Scalar reference at `/scalar/` pointed at the same spec. For
richer output, give the host an `openapi=OpenAPI(OpenAPIInfo(...))` and annotate
routes with Pydantic `Body` and `JSONResponse` types.

## Calling Rust

Robyn bundles `rustimport`, so a plugin can call a compiled Rust function. It
helps for tight CPU loops, not for I/O. In this repo `count_primes` runs about
30x faster in Rust than in Python; the network-bound `external` plugin would gain
nothing from Rust.

```bash
curl localhost:8080/compute/primes/200000                  # rust
curl 'localhost:8080/compute/primes/200000?engine=python'  # python
```

The Rust lives in `plugins/compute/native_compute.rs` and compiles on first
import (about eight seconds, then cached). Two things to know if you write your
own:

1. The `// rustimport:pyo3` directive has to be the first line of the file.
2. The template's default pyo3 (0.18) is too old for current Python, so
   `native_compute.rs` pins pyo3 0.29 and defines its own `#[pymodule]`.

This plugin needs `cargo` on the path. If you do not want a Rust dependency,
delete the `plugins/compute/` folder; the rest of the app runs without it.

## Layout

```
app.py             host: inject shared deps, discover plugins, start. Feature-agnostic.
core/              shared building blocks used across plugins:
  loader.py          plugin discovery (pkgutil + importlib, standard library only).
  saga.py            the saga orchestrator.
  web.py             json_response() helper for non-200 JSON replies.
plugins/           one folder per feature; each __init__.py defines register(app).
  compute/           also holds native_compute.rs (the Rust source).
```

## Tests and types

The core modules carry a small self-check you can run directly:

```bash
uv run python core/saga.py                          # forward run + reverse compensation
PYTHONPATH=. uv run python core/loader.py           # loads the real plugins against a stub app
PYTHONPATH=. uv run python plugins/external/__init__.py
```

Type checking uses [ty](https://github.com/astral-sh/ty):

```bash
uv run ty check
```

## Notes

A few deliberate shortcuts:

- Plugin loading is fail-fast. A broken plugin stops boot rather than failing
  quietly. Wrap the `register(app)` call in `core/loader.py` if you want one
  bad plugin skipped instead.
- The example stores live in memory and reset on restart. Swap in a database
  handle the same way they are injected now.
- Auto-importing `plugins/` runs that code at startup, so only put code you trust
  there.

## License

No license yet. Add a `LICENSE` file (MIT is a common default) before you publish.
