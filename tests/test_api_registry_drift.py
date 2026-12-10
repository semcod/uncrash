"""ticket-053: .governance/api-registry.json must match the real REST, MCP and CLI surface."""
import asyncio
import contextlib
import io
import json
from pathlib import Path

import pytest

from uncrash.api import OPERATIONS_REGISTRY, create_fastapi_app, create_mcp_server
from uncrash.cli import _main

ROOT = Path(__file__).resolve().parent.parent
REGISTRY = json.loads((ROOT / '.governance/api-registry.json').read_text())
PROTOCOL = {'uncrash-rest': 'rest', 'uncrash-mcp': 'mcp', 'uncrash-cli': 'cli'}


def _bindings():
    found = {}
    for endpoint in REGISTRY['endpoints']:
        found.setdefault(endpoint['operationId'], set()).add(PROTOCOL[endpoint['serviceId']])
    return found


def test_registry_covers_exactly_the_code_operations_and_their_protocols():
    code = {op['id']: set(op['protocols']) for op in OPERATIONS_REGISTRY}
    assert _bindings() == code
    gaps = {op for op, protocols in code.items() if 'cli' not in protocols}
    assert set(REGISTRY['gaps']) == gaps


def test_rest_bindings_are_real_routes():
    routes = {(method, route.path) for route in create_fastapi_app().routes
              for method in getattr(route, 'methods', ()) or ()}
    for endpoint in REGISTRY['endpoints']:
        if endpoint['serviceId'] == 'uncrash-rest':
            assert (endpoint['method'], endpoint['path']) in routes, endpoint['id']


def test_mcp_bindings_are_real_tools():
    tools = {tool.name for tool in asyncio.run(create_mcp_server().list_tools())}
    for endpoint in REGISTRY['endpoints']:
        if endpoint['serviceId'] == 'uncrash-mcp':
            assert endpoint['tool'] in tools, endpoint['id']


@pytest.mark.parametrize('endpoint', [e for e in REGISTRY['endpoints'] if e['serviceId'] == 'uncrash-cli'],
                         ids=lambda e: e['id'])
def test_cli_bindings_are_real_subcommands(endpoint):
    argv = endpoint['argv']
    assert argv[0] == 'uncrash'
    with contextlib.redirect_stdout(io.StringIO()) as out, pytest.raises(SystemExit) as stop:
        _main([argv[1], '--help'])
    assert stop.value.code == 0
    for flag in argv[2:]:
        assert flag in out.getvalue(), endpoint['id']
