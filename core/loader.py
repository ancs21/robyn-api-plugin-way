"""Plugin loader — the whole plugin mechanism, in stdlib.

Contract: a plugin is any module under the `plugins/` package that exposes

    def register(app: Robyn) -> None: ...

Inside register() a plugin wires itself into the app however it likes —
SubRouter + app.include_router, app.inject_global, app.startup_handler, ...
The host calls discover_plugins(app) once at boot; it never names a feature.

Optional module-level attrs:
    PLUGIN_NAME: str   display name (defaults to the module's own name)
    PLUGIN_ORDER: int  load priority, lower first (defaults to 100)
"""

from __future__ import annotations

import importlib
import pkgutil

import plugins


def discover_plugins(app) -> list[str]:
    """Import every module in `plugins/`, call its register(app) in order.

    Returns the loaded plugin names, in the order they were registered.
    """
    found = []
    for info in pkgutil.iter_modules(plugins.__path__, plugins.__name__ + "."):
        module = importlib.import_module(info.name)
        if not hasattr(module, "register"):
            continue  # not a plugin, skip silently
        order = getattr(module, "PLUGIN_ORDER", 100)
        name = getattr(module, "PLUGIN_NAME", info.name.rsplit(".", 1)[-1])
        found.append((order, name, module))

    found.sort(key=lambda t: (t[0], t[1]))
    for _order, _name, module in found:
        # fail-fast: one broken plugin crashes boot. Wrap in
        # try/except + log here if you want plugin isolation instead.
        module.register(app)
    return [name for _order, name, _module in found]


if __name__ == "__main__":
    # self-check: load the real plugins against a stub app, assert
    # order + that DI/lifecycle hooks got wired. Needs `robyn` installed.
    class _StubApp:
        def __init__(self):
            self.routers, self.deps, self.hooks = [], {}, []

        def include_router(self, r):
            self.routers.append(r)

        def inject_global(self, **kw):
            self.deps.update(kw)

        def startup_handler(self, fn):
            self.hooks.append(fn)

    stub = _StubApp()
    names = discover_plugins(stub)
    assert names and names[0] == "health", f"health should load first: {names}"
    assert "users" in names, names
    assert "user_store" in stub.deps, stub.deps
    assert stub.hooks, "expected at least one startup handler"
    print("plugin_loader self-check OK:", names)
