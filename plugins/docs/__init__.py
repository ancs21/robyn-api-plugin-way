"""Docs plugin — render the OpenAPI spec with Scalar at /scalar/.

Robyn already generates the spec at /openapi.json (and a Swagger UI at /docs).
This plugin adds a Scalar reference view pointed at that same spec. Scalar's
script is loaded from CDN in the browser, so there's no extra Python dependency.
https://scalar.com
"""

from robyn import SubRouter, html

PLUGIN_NAME = "docs"

router = SubRouter(__file__, prefix="/scalar")

# CDN + unpinned @scalar/api-reference. Vendor/pin the script if you
# need offline docs or a locked version.
_PAGE = """<!doctype html>
<html>
  <head>
    <title>{title}</title>
    <meta charset="utf-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1" />
  </head>
  <body>
    <div id="app"></div>
    <script src="https://cdn.jsdelivr.net/npm/@scalar/api-reference"></script>
    <script>
      Scalar.createApiReference('#app', {{ url: '/openapi.json' }})
    </script>
  </body>
</html>"""


@router.get("/")
def scalar_docs(global_dependencies):
    return html(_PAGE.format(title=global_dependencies["config"]["app_name"]))


def register(app):
    app.include_router(router)
