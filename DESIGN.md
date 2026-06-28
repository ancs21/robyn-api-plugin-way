# Plugin pattern: design notes

## Why bother

A Robyn app is just routes hanging off one `app` object. That works until you
have twenty features and one `app.py` that everyone edits and nobody fully
understands. Two people add a route in the same week and you get a merge
conflict over a file that had no business being shared in the first place.

The plugin pattern fixes exactly one thing: a feature owns its own file. The
host never learns the feature exists. You add a feature by adding a file, not by
editing the core.

## The whole idea

A plugin is a Python module with one function:

```python
def register(app):
    ...
```

The host scans `plugins/`, imports each module, and calls `register(app)` on
anything that has it. That is the entire contract. No base class to inherit, no
manifest to fill in, no central registry to keep in sync.

Inside `register`, the plugin does whatever Robyn allows: mount a SubRouter,
inject a shared dependency, hook startup. The host does not care which of those
you use, or in what combination.

## How it leans on Robyn

I did not invent any machinery here. Every moving part is something Robyn
already ships.

Routes live on a `SubRouter` with a prefix, and `app.include_router` mounts it.
So `/api/users` belongs to `plugins/users/` and nothing else reaches into it.

Shared state goes through `app.inject_global`. The host injects `config`; a
plugin can inject its own store. Anyone reads it back through the
`global_dependencies` argument. That is the bus plugins use to reach each other
without importing each other.

Lifecycle is `app.startup_handler`. A plugin that needs a warm cache or an open
connection sets it up there.

The loader itself is `pkgutil.iter_modules` plus `importlib.import_module`, both
from the standard library. There was no reason to write a discovery framework
when two stdlib functions already do the job.

## Sync or async, per plugin

Robyn runs sync handlers in a worker pool and async handlers on the event loop,
and each plugin picks for itself. The `external` plugin is async, so one worker
holds many in-flight upstream calls at once instead of one call per worker. The
`compute` plugin stays sync, because a tight CPU loop inside an `async def` would
block the event loop and stall every other request. Match the handler to the
work: an async client with `await` for network calls, a plain sync handler for
computation. The win is real and measured here: the async external plugin went
from about 4 requests per second to about 146 at 20 concurrent requests on a
single worker.

## What I left out, and why

Load order is alphabetical, with an optional `PLUGIN_ORDER` integer when a
plugin genuinely must go first (health does, so its banner prints before the
rest). There is no dependency graph between plugins. If you find yourself
wanting one, that is usually a sign two plugins should be one.

Loading is fail-fast. A plugin that throws on import takes the whole boot down
with it. For a small app I would rather see the stack trace at startup than find
out at 2am that a route silently never registered. If you are hosting plugins
written by other people, wrap the `register` call so one bad plugin cannot sink
the rest. Most apps are not in that situation.

Auto-importing a directory runs whatever code lives there. That is a trust
boundary. Fine for code you wrote and reviewed, and a bad idea for a plugin a
stranger handed you.

## When not to use this

If your API has four routes, skip all of it and write them in one file. The
pattern pays off when features get added by different people over time, or when
you want to ship a build with some features turned off by leaving their file
out. Below that, it is folders for the sake of folders.

## Composing with other patterns

The plugin pattern decides one thing: how a feature attaches to the app. It says
nothing about what happens inside a feature, or how features talk to each other.
That narrowness is why it sits under almost any other pattern without a fight.
You are not picking plugins instead of hexagonal, or plugins instead of
event-driven. You layer them.

This design has four places where another pattern can hook in:

- Discovery: the loader that finds plugins.
- Wiring: the `register(app)` call.
- Resources: dependency injection through `global_dependencies`.
- Orchestration: shared runners like the saga.

Most enterprise patterns slot into one of those four.

| Pattern | Seam it uses | How it attaches |
|---|---|---|
| Layered / hexagonal | inside register | handler calls a service, the service uses an injected repo |
| Repository | DI | `inject_global(repo=PostgresRepo())`; swap dict for DB in one line |
| Strategy / factory | DI | register picks the impl by config: Stripe in prod, a fake in tests |
| Cross-cutting concerns | wiring | `before_request` / `after_request` and `AuthenticationHandler` set up in register |
| Event-driven / pub-sub | DI and wiring | inject a bus; subscribe in register, publish in handlers |
| CQRS | wiring | one read SubRouter (cached), one write SubRouter per plugin |
| Saga | orchestration | `run_saga` over injected resources |
| Outbox / unit of work | DI | inject a transaction; saga steps enlist in it for durability |
| Feature flags / modular monolith | discovery | the loader skips a plugin by config; its prefix is a future service boundary |

### Inside a plugin

A single plugin is a good home for layered or hexagonal structure. The handler
is the inbound adapter: it parses the request and calls a service. The service
holds the use-case logic and stays plain Python you can test without Robyn. The
repository is the outbound port, and it arrives through DI, so you can swap a
dict for Postgres without touching the service.

```
plugins/billing/
  __init__.py    register() + @router.post(...)   inbound adapter (Robyn)
  service.py     charge()                          use-case (plain Python)
  repo via global_dependencies["billing_repo"]     outbound port via DI
```

### The boundary is also a seam for later

The prefix a plugin owns, say `/api/billing`, together with the resources it
pulls from DI, is the exact line you would cut if billing ever has to become its
own service. You do not plan the split up front. The plugin already drew the
line, so the day you need it you lift one folder out.

### What I would actually add, and when

Enterprise does not mean every pattern at once. Each one is a cost you carry for
the life of the project, so add them when something hurts, not before.

- From day one: thin handlers, a service layer, repositories through DI. Cheap,
  and it pays off the first time you write a test or change a database.
- When plugins start reaching into each other: add an injected event bus so they
  talk through events instead of imports.
- When a transaction spans services: use a saga, and add an outbox table so a
  crash mid-saga can recover.
- When teams or traffic outgrow one process: split a plugin's prefix into its own
  service.
- Hold off on CQRS, event sourcing, and heavy DDD until you feel the specific
  pain they solve. Most apps never do, and carrying them early is expensive.
