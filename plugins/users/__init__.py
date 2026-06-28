"""Users plugin — CRUD over an in-memory store the plugin injects itself.

Shows a plugin *contributing* a shared dependency (user_store) and reading it
back via Robyn's DI, plus request body + path params.
"""

import json

from robyn import Request, SubRouter

PLUGIN_NAME = "users"

router = SubRouter(__file__, prefix="/api/users")


@router.get("/")
def list_users(global_dependencies):
    return {"users": list(global_dependencies["user_store"].values())}


@router.post("/")
def create_user(request: Request, global_dependencies):
    store = global_dependencies["user_store"]
    body = json.loads(request.body or "{}")
    uid = max(store, default=0) + 1
    store[uid] = {"id": uid, **body}
    return store[uid]


@router.get("/:id")
def get_user(path_params, global_dependencies):
    store = global_dependencies["user_store"]
    return store.get(int(path_params["id"]), {})


def register(app) -> None:
    # dict store, lost on restart. Swap for a DB handle (also via
    # inject_global) when persistence matters; handlers don't change.
    app.inject_global(user_store={})
    app.include_router(router)
