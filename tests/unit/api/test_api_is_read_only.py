"""The API is publicly reachable and has no authentication, so it must stay read-only."""

import pytest
from fastapi.routing import iter_route_contexts

from src.api.main import app

_READ_METHODS = {"GET", "HEAD", "OPTIONS"}


@pytest.mark.unit
def test_api_exposes_no_write_route():
    """A route without `methods` (websocket, mount) fails too: both can carry writes."""
    routes = list(iter_route_contexts(app.routes))
    offenders = [
        (route.path, sorted(route.methods or []))
        for route in routes
        if not route.methods or not set(route.methods) <= _READ_METHODS
    ]
    assert not offenders, f"the unauthenticated API must be read-only: {offenders}"
    # Guards against a vacuous pass: the included routers must have been walked.
    assert "/api/instruments/{symbol}" in {route.path for route in routes}
