"""Host application — a feature-agnostic Robyn core.

It does three things: provide shared deps, load whatever is in plugins/, start.
Add a feature by dropping a new module into plugins/ — never edit this file.

Run:  python app.py   →  http://localhost:8080
"""

import os

from robyn import Robyn

from core.loader import discover_plugins

app = Robyn(__file__)

# Host-provided shared dependency. Every plugin can read it via
# `global_dependencies["config"]` in any handler.
app.inject_global(config={"app_name": "robyn-api-plugin-way", "env": "dev"})

loaded = discover_plugins(app)


@app.get("/")
def index(global_dependencies):
    return {"app": global_dependencies["config"]["app_name"], "plugins": loaded}


if __name__ == "__main__":
    print(f"Loaded plugins: {', '.join(loaded) or 'none'}")
    app.start(port=int(os.environ.get("PORT", "8080")))
