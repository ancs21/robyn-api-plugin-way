"""Shared web helpers for plugins."""

import json

from robyn import Headers, Response


def json_response(body, status):
    """A JSON body with a custom status code.

    Robyn returns a bare dict as 200, and its tuple form needs an awkward
    3-element (body, headers, status) that mishandles dict bodies. A Response is
    the clean, reliable way to set a non-200 status with a JSON body.
    """
    return Response(
        status_code=status,
        headers=Headers({"Content-Type": "application/json"}),
        description=json.dumps(body),
    )
