"""Compute plugin — CPU-bound work in Rust, with a Python baseline to compare.

This is where Rust actually pays off in Robyn: tight numeric loops, not network
calls. The Rust lives in native_compute.rs and is compiled on first import by
rustimport (a Robyn dependency). Robyn docs: api_reference/using_rust_directly.
"""

import os
import sys

import rustimport.settings

rustimport.settings.compile_release_binaries = True  # compile Rust in release (optimized) mode

# native_compute.rs lives in this folder; put it on the path so rustimport's
# import hook can find and compile it.
sys.path.insert(0, os.path.dirname(__file__))

import rustimport.import_hook  # noqa: E402,F401  lets `import native_compute` build the .rs
import native_compute  # ty: ignore[unresolved-import]  built from native_compute.rs at runtime

from robyn import SubRouter

from core.web import json_response

PLUGIN_NAME = "compute"
PLUGIN_ORDER = 50

router = SubRouter(__file__, prefix="/compute")


def _py_count_primes(n):
    count = 0
    for k in range(2, n):
        is_prime = True
        d = 2
        while d * d <= k:
            if k % d == 0:
                is_prime = False
                break
            d += 1
        if is_prime:
            count += 1
    return count


@router.get("/primes/:n")
def primes(path_params, query_params):
    try:
        n = int(path_params["n"])
    except (TypeError, ValueError):
        return json_response({"error": "n must be an integer"}, 400)
    n = max(0, min(n, 2_000_000))  # clamp untrusted input
    engine = query_params.get("engine", "rust")
    if engine == "python":
        return {"engine": "python", "n": n, "count": _py_count_primes(n)}
    return {"engine": "rust", "n": n, "count": native_compute.count_primes(n)}


def register(app):
    app.include_router(router)
