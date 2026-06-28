"""Health plugin — liveness endpoint + a startup hook. Shows ordering + lifecycle."""

from robyn import SubRouter

PLUGIN_NAME = "health"
PLUGIN_ORDER = 0  # load before everything else

router = SubRouter(__file__, prefix="/health")


@router.get("/")
def health(global_dependencies):
    return {"status": "ok", "env": global_dependencies["config"]["env"]}


def register(app) -> None:
    app.include_router(router)

    async def startup():
        print("[health] ready")

    app.startup_handler(startup)
