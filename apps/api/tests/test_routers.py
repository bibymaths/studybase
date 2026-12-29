"""main.py only sets up the app; endpoints live in routers/ (#38)."""

from __future__ import annotations

import ast
from pathlib import Path

import main

API_DIR = Path(__file__).resolve().parents[1]

# The core API.  Packs may add routes; none of these may disappear or move.
CORE_ROUTES = {
    ("DELETE", "/datasets/{dataset_id}"),
    ("DELETE", "/measurements/{measurement_id}"),
    ("DELETE", "/studies/{study_id}"),
    ("GET", "/admin/curation"),
    ("GET", "/audit-logs"),
    ("GET", "/datasets"),
    ("GET", "/datasets/{dataset_id}"),
    ("GET", "/datasets/{dataset_id}/export"),
    ("GET", "/datasets/{dataset_id}/matrix"),
    ("GET", "/datasets/{dataset_id}/versions"),
    ("GET", "/features"),
    ("GET", "/features/trajectory"),
    ("GET", "/files/{file_id}"),
    ("GET", "/health"),
    ("GET", "/measurements"),
    ("GET", "/samples"),
    ("GET", "/search"),
    ("GET", "/search/autocomplete"),
    ("GET", "/studies"),
    ("PATCH", "/admin/studies/{study_id}/ontology"),
    ("POST", "/datasets/{dataset_id}/new-version"),
    ("POST", "/search"),
}


def _api_routes() -> set[tuple[str, str]]:
    spec = main.app.openapi()
    return {(method.upper(), path) for path, ops in spec["paths"].items() for method in ops}


def test_core_routes_are_served():
    assert CORE_ROUTES <= _api_routes()


def test_main_defines_no_endpoints():
    tree = ast.parse((API_DIR / "main.py").read_text())
    decorated = [
        node.name
        for node in tree.body
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef)
        for dec in node.decorator_list
        if isinstance(dec, ast.Call)
        and getattr(dec.func, "attr", "") in {"get", "post", "put", "patch", "delete"}
    ]
    assert decorated == []


def test_every_router_module_is_included():
    names = sorted(p.stem for p in (API_DIR / "routers").glob("*.py") if p.stem != "__init__")
    included = {
        m.__name__.split(".")[-1]
        for m in main.__dict__.values()
        if getattr(m, "__name__", "").startswith("routers.")
    }
    assert set(names) == included
