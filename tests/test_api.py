import asyncio
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import pytest
from uncrash.api import create_fastapi_app, create_mcp_server, OPERATIONS_REGISTRY

def test_registry_standards():
    assert len(OPERATIONS_REGISTRY) >= 4
    for op in OPERATIONS_REGISTRY:
        assert "id" in op
        assert "name" in op
        assert "protocols" in op
        # Every operation is reachable over REST and MCP; CLI only where a
        # real subcommand exists (checked in test_api_registry_drift.py).
        assert {"rest", "mcp"}.issubset(set(op["protocols"]))

def test_fastapi_endpoints():
    from fastapi.testclient import TestClient
    app = create_fastapi_app()
    client = TestClient(app)

    res = client.get("/api/v1/health")
    assert res.status_code == 200
    assert res.json()["status"] == "ok"
    assert "wellmanifest/nl-api-llm" in res.json()["standards"]

    reg = client.get("/api/v1/registry")
    assert reg.status_code == 200
    assert reg.json()["standard"] == "wellmanifest/nl-api-llm"
    assert len(reg.json()["operations"]) >= 4

    apps_res = client.get("/api/v1/apps")
    assert apps_res.status_code == 200
    assert "applications" in apps_res.json()

def test_mcp_server_tools():
    server = create_mcp_server()
    async def run_mcp_checks():
        tools = await server.list_tools()
        tool_names = [t.name for t in tools]
        assert "uncrash_list_gui_apps" in tool_names
        assert "uncrash_close_gui_app" in tool_names
        assert "uncrash_get_jetbrains_state" in tool_names
        assert "uncrash_get_desktop_inventory" in tool_names
        assert "uncrash_list_workspaces" in tool_names
        assert "uncrash_create_workspace" in tool_names
        assert "uncrash_close_workspace" in tool_names
        assert "uncrash_get_gpu_status" in tool_names
        assert "uncrash_get_installed_applications" in tool_names

        call_res = await server.call_tool("uncrash_list_gui_apps", {})
        assert len(call_res.content) > 0
        parsed = json.loads(call_res.content[0].text)
        assert "applications" in parsed

        inv_res = await server.call_tool("uncrash_get_desktop_inventory", {})
        assert len(inv_res.content) > 0
        parsed_inv = json.loads(inv_res.content[0].text)
        assert "launchers" in parsed_inv

        ws_res = await server.call_tool("uncrash_list_workspaces", {})
        assert len(ws_res.content) > 0
        parsed_ws = json.loads(ws_res.content[0].text)
        assert "workspaces" in parsed_ws

        gpu_res = await server.call_tool("uncrash_get_gpu_status", {})
        assert len(gpu_res.content) > 0
        parsed_gpu = json.loads(gpu_res.content[0].text)
        assert "present" in parsed_gpu

        apps_res = await server.call_tool("uncrash_get_installed_applications", {})
        assert len(apps_res.content) > 0
        parsed_apps = json.loads(apps_res.content[0].text)
        assert "categories" in parsed_apps
        assert "total_installed" in parsed_apps

    asyncio.run(run_mcp_checks())


def test_web_dashboard_and_snapshot_endpoints(tmp_path):
    from fastapi.testclient import TestClient
    from uncrash.store import Store

    store = Store(tmp_path / 'store', 'test-origin')
    source = tmp_path / 'source'
    source.mkdir()
    (source / 'test.txt').write_text('content')
    config = {'origin': 'test-origin', 'profiles': [{'id': 'app', 'state_dir': str(source), 'argv': []}]}
    sid = store.capture(config)['snapshot']

    app = create_fastapi_app(store=store, config=config)
    client = TestClient(app)

    res = client.get("/")
    assert res.status_code == 200
    assert "text/html" in res.headers["content-type"]
    assert "uncrash" in res.text.lower()

    snaps_res = client.get("/api/v1/snapshots")
    assert snaps_res.status_code == 200
    data = snaps_res.json()
    assert data["schema"] == "uncrash.snapshots-list/v1"
    assert data["count"] >= 1
    assert any(s["id"] == sid for s in data["snapshots"])

    snap_res = client.get(f"/api/v1/snapshots/{sid}")
    assert snap_res.status_code == 200
    snap_data = snap_res.json()
    assert snap_data["snapshot"] == sid
    assert "terminal_tabs" in snap_data

    launch_res = client.post(f"/api/v1/snapshots/{sid}/launch-tabs?dry_run=true")
    assert launch_res.status_code == 200


def test_workspace_endpoints(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from uncrash.store import Store
    from uncrash.preview import VirtualPreviewDesktop

    store = Store(tmp_path / 'store', 'test-origin')
    source = tmp_path / 'source'
    source.mkdir()
    (source / 'test.txt').write_text('content')
    config = {'origin': 'test-origin', 'profiles': [{'id': 'app', 'state_dir': str(source), 'argv': []}]}
    sid = store.capture(config)['snapshot']

    app = create_fastapi_app(store=store, config=config)
    client = TestClient(app)

    class DummyProc:
        def poll(self): return None
        def terminate(self): pass
        def kill(self): pass
        def wait(self, timeout=None): pass

    def dummy_start(self, *args, **kwargs):
        self.display = 99
        self.rfb_port = 5999
        self.ws_port = 6099
        self.processes = [DummyProc()]
        return {
            'display': ':99',
            'rfb_port': 5999,
            'ws_port': 6099,
            'novnc_url': 'http://127.0.0.1:6099/vnc.html?autoconnect=true&resize=scale',
            'status': 'running'
        }

    monkeypatch.setattr(VirtualPreviewDesktop, 'start', dummy_start)

    # 1. List workspaces (empty or twinerd)
    res = client.get("/api/v1/workspaces")
    assert res.status_code == 200
    assert "workspaces" in res.json()

    # 2. Create workspace
    create_res = client.post(f"/api/v1/snapshots/{sid}/workspace")
    assert create_res.status_code == 200
    ws_data = create_res.json()
    assert ws_data["workspace_id"] == f"ws-{sid}"
    assert ws_data["display"] == ":99"
    assert ws_data["status"] == "running"

    # 3. Get workspace details
    get_res = client.get(f"/api/v1/workspaces/ws-{sid}")
    assert get_res.status_code == 200
    assert get_res.json()["workspace_id"] == f"ws-{sid}"

    # 4. Close workspace
    close_res = client.post(f"/api/v1/workspaces/ws-{sid}/close")
    assert close_res.status_code == 200
    assert close_res.json()["closed"] is True

    # 5. Get closed workspace returns 404
    get_closed = client.get(f"/api/v1/workspaces/ws-{sid}")
    assert get_closed.status_code == 404

    # 6. Create Kasm workspace
    kasm_res = client.post(f"/api/v1/snapshots/{sid}/workspace?engine=kasm")
    assert kasm_res.status_code == 200
    kasm_data = kasm_res.json()
    assert kasm_data["workspace_id"] == f"kasm-{sid}"
    assert kasm_data["engine"] == "kasm"
    assert kasm_data["status"] == "running"
    assert "workspace_dir" in kasm_data

    # Close Kasm workspace
    close_kasm = client.post(f"/api/v1/workspaces/kasm-{sid}/close")
    assert close_kasm.status_code == 200
    assert close_kasm.json()["closed"] is True

    # 7. Virtualization engines catalog endpoint
    eng_res = client.get("/api/v1/virtualization/engines")
    assert eng_res.status_code == 200
    eng_data = eng_res.json()
    assert eng_data["schema"] == "uncrash.virtualization-engines/v1"
    assert eng_data["count"] >= 5
    engine_ids = [e["id"] for e in eng_data["engines"]]
    assert "native" in engine_ids
    assert "kasm" in engine_ids
    assert "clonebox" in engine_ids
    assert "clonebox-container" in engine_ids
    assert "pelorus" in engine_ids

    # 8. Create CloneBox VM workspace
    cb_res = client.post(f"/api/v1/snapshots/{sid}/workspace?engine=clonebox")
    assert cb_res.status_code == 200
    cb_data = cb_res.json()
    assert cb_data["workspace_id"] == f"cb-{sid}"
    assert cb_data["engine"] == "clonebox"
    assert cb_data["status"] == "running"
    assert "workspace_dir" in cb_data
    assert cb_data["staged_files_count"] >= 3

    # Close CloneBox workspace
    close_cb = client.post(f"/api/v1/workspaces/cb-{sid}/close")
    assert close_cb.status_code == 200
    assert close_cb.json()["closed"] is True

    # 9. Create CloneBox Container workspace
    cbc_res = client.post(f"/api/v1/snapshots/{sid}/workspace?engine=clonebox-container")
    assert cbc_res.status_code == 200
    cbc_data = cbc_res.json()
    assert cbc_data["workspace_id"] == f"cbc-{sid}"
    assert cbc_data["engine"] == "clonebox-container"
    assert cbc_data["status"] == "running"
    assert "workspace_dir" in cbc_data

    # Close CloneBox Container workspace
    close_cbc = client.post(f"/api/v1/workspaces/cbc-{sid}/close")
    assert close_cbc.status_code == 200
    assert close_cbc.json()["closed"] is True

    # 10. Create Pelorus Twin workspace
    pel_res = client.post(f"/api/v1/snapshots/{sid}/workspace?engine=pelorus")
    assert pel_res.status_code == 200
    pel_data = pel_res.json()
    assert pel_data["workspace_id"] == f"pelorus-{sid}"
    assert pel_data["engine"] == "pelorus"
    assert pel_data["status"] == "running"
    assert "workspace_dir" in pel_data

    # 11. Launch app in workspace
    create_ws2 = client.post(f"/api/v1/snapshots/{sid}/workspace?force_new=true")
    assert create_ws2.status_code == 200
    ws2_id = create_ws2.json()["workspace_id"]

    launch_app_res = client.post(f"/api/v1/workspaces/{ws2_id}/launch-app", json={
        "name": "PyCharm",
        "cmd": "echo pycharm-test",
        "profile_id": "jetbrains-settings"
    })
    assert launch_app_res.status_code == 200
    launch_data = launch_app_res.json()
    assert launch_data["status"] == "launched"
    assert launch_data["workspace_id"] == ws2_id
    assert launch_data["app"]["name"] == "PyCharm"

    # Empty cmd returns 400
    empty_launch = client.post(f"/api/v1/workspaces/{ws2_id}/launch-app", json={"name": "NoCmd", "cmd": ""})
    assert empty_launch.status_code == 400

    # Nonexistent workspace returns 400
    nonexistent_launch = client.post("/api/v1/workspaces/ws-nonexistent/launch-app", json={"name": "App", "cmd": "echo 1"})
    assert nonexistent_launch.status_code == 400

    # 12. Create workspace with initial app parameters
    app_ws_res = client.post(f"/api/v1/snapshots/{sid}/workspace?force_new=true&app_name=Gateway&app_cmd=echo+gateway&app_profile=jetbrains-settings")
    assert app_ws_res.status_code == 200
    app_ws_data = app_ws_res.json()
    assert len(app_ws_data["gui_apps"]) == 1
    assert app_ws_data["gui_apps"][0]["name"] == "Gateway"

    # Clean up
    client.post(f"/api/v1/workspaces/{ws2_id}/close")
    client.post(f"/api/v1/workspaces/{app_ws_data['workspace_id']}/close")


def test_gpu_and_applications_endpoints(monkeypatch):
    from fastapi.testclient import TestClient
    from uncrash import inventory
    monkeypatch.setattr(inventory, 'desktop_inventory', lambda: [
        {'id': 'jetbrains-pycharm', 'name': 'Synthetic PyCharm',
         'executable': '/fixture/pycharm', 'executable_present': True},
        {'id': 'cli-tmux', 'name': 'Synthetic terminal',
         'executable': '/fixture/tmux', 'executable_present': True},
    ])
    app = create_fastapi_app()
    client = TestClient(app)

    # 1. GPU status endpoint
    gpu_res = client.get("/api/v1/system/gpu")
    assert gpu_res.status_code == 200
    gpu_data = gpu_res.json()
    assert "present" in gpu_data
    if gpu_data["present"]:
        assert "NVIDIA" in gpu_data["name"]
        assert "driver_version" in gpu_data
        assert "cuda_version" in gpu_data
        assert "memory_total_mb" in gpu_data
        assert gpu_data["memory_total_mb"] > 0
        assert "tools" in gpu_data
        assert gpu_data["tools"].get("nvidia-smi") is True

    # 2. Installed applications matrix endpoint
    apps_res = client.get("/api/v1/system/applications")
    assert apps_res.status_code == 200
    apps_data = apps_res.json()
    assert apps_data["schema"] == "uncrash.application-matrix/v1"
    assert apps_data["total_installed"] >= 1
    categories = apps_data["categories"]
    assert "gpu_hardware" in categories
    assert "ai_agents" in categories
    assert "jetbrains" in categories
    assert "code_terminals" in categories
    assert "browsers" in categories
    assert "virtualization" in categories

    # Check that at least some apps have active recovery profiles
    all_apps = [a for cat in categories.values() for a in cat.get('apps', [])]
    has_profile_apps = [a for a in all_apps if a.get("has_recovery_profile")]
    assert [(a['id'], a['profile_id']) for a in has_profile_apps] == [
        ('jetbrains-pycharm', 'jetbrains-settings')]


def test_applications_endpoint_accepts_empty_installed_inventory(monkeypatch):
    from fastapi.testclient import TestClient
    from uncrash import inventory
    monkeypatch.setattr(inventory, 'desktop_inventory', lambda: [])
    response = TestClient(create_fastapi_app()).get('/api/v1/system/applications')
    assert response.status_code == 200
    data = response.json()
    assert data['total_installed'] == 0
    assert all(category['apps'] == [] for category in data['categories'].values())


def test_native_list_snapshots_and_api_fallback(tmp_path, monkeypatch):
    import hashlib
    from fastapi.testclient import TestClient
    from uncrash.api import native_list_snapshots, create_fastapi_app
    from uncrash.store import Store, build_native

    store = Store(tmp_path)
    worker = build_native(tmp_path / "owned-worker")
    monkeypatch.setattr("uncrash.api.find_native_worker", lambda *a, **k: worker)
    sid = '20261011T110000000000-aaaaaaaaaaaa'
    s_dir = tmp_path / 'snapshots' / sid
    s_dir.mkdir(parents=True)
    manifest = {
        'schema': 'uncrash.snapshot/v1',
        'id': sid,
        'origin': store.origin,
        'encryption': 'none',
        'created_at': '2026-10-11T11:00:00+00:00',
        'profiles': [{'id': 'codex-sessions'}],
        'session_hosts': {
            'processes': [{'pid': 50, 'role': 'client', 'provider': 'codex', 'cwd': '/home/test', 'terminal': '/dev/pts/1'}]
        },
        'jetbrains': {
            'open_projects': ['/home/test/project1'],
            'closed_projects': ['/home/test/project2']
        }
    }
    raw = json.dumps(manifest).encode()
    (s_dir / 'manifest.json').write_bytes(raw)
    (s_dir / 'manifest.sha256').write_text(hashlib.sha256(raw).hexdigest())

    items = native_list_snapshots(tmp_path)
    assert items is not None
    assert len(items) == 1
    assert items[0]['id'] == sid
    assert items[0]['profiles'] == ['codex-sessions']
    assert items[0]['terminal_tabs_count'] == 1
    assert items[0]['gui_projects_count'] == 2

    store = Store(tmp_path)
    app = create_fastapi_app(store=store)
    client = TestClient(app)

    res = client.get('/api/v1/snapshots')
    assert res.status_code == 200
    assert res.json()['count'] == 1
    assert res.json()['snapshots'][0]['id'] == sid

    # Fallback when native worker is unavailable
    monkeypatch.setattr('uncrash.api.find_native_worker', lambda *a, **kw: None)
    monkeypatch.setattr('shutil.which', lambda *a, **kw: None)
    assert native_list_snapshots(tmp_path) is None

    res_fallback = client.get('/api/v1/snapshots')
    assert res_fallback.status_code == 200
    assert res_fallback.json()['count'] == 1
    assert res_fallback.json() == res.json()






@pytest.mark.parametrize('defect', ['origin', 'schema', 'encryption', 'identity', 'checksum-link'])
def test_native_listing_preserves_store_refusal(tmp_path, monkeypatch, defect):
    import hashlib
    from fastapi.testclient import TestClient
    from uncrash import api
    from uncrash.store import Store, build_native
    store = Store(tmp_path, origin='fixture-origin')
    worker = build_native(tmp_path / 'worker')
    monkeypatch.setattr(api, 'find_native_worker', lambda *a, **k: worker)
    sid = '20261011T130000000000-012345abcdef'
    p = store.snapshots / sid
    p.mkdir()
    manifest = {'schema': 'uncrash.snapshot/v1', 'id': sid, 'origin': store.origin,
                'encryption': 'none', 'profiles': [], 'created_at': '2026-10-11T13:00:00+00:00'}
    if defect == 'identity':
        manifest['id'] = 'wrong-id'
    elif defect != 'checksum-link':
        manifest[defect] = 'invalid-value'
    raw = json.dumps(manifest).encode()
    (p / 'manifest.json').write_bytes(raw)
    (p / 'manifest.sha256').write_text(hashlib.sha256(raw).hexdigest())
    if defect == 'checksum-link':
        outside = tmp_path / 'outside.sha256'
        outside.write_text(hashlib.sha256(raw).hexdigest())
        (p / 'manifest.sha256').unlink()
        (p / 'manifest.sha256').symlink_to(outside)
    client = TestClient(api.create_fastapi_app(store=store))
    with monkeypatch.context() as pure:
        pure.setattr(api, 'native_list_snapshots', lambda *a, **k: None)
        expected = client.get('/api/v1/snapshots').json()
    assert expected['snapshots'] == [{'id': sid, 'error': 'unreadable'}]
    assert client.get('/api/v1/snapshots').json() == expected


def test_cold_listing_never_compiles(tmp_path, monkeypatch):
    from uncrash import api
    monkeypatch.setattr(api, 'find_native_worker', lambda *a, **k: None)
    monkeypatch.setattr(api.subprocess, 'run', lambda *a, **k: pytest.fail('Cold listing started a compiler'))
    assert api.native_list_snapshots(tmp_path) is None


def test_native_listing_keeps_authenticated_encrypted_fallback(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from uncrash import api
    from uncrash.store import Store, build_native
    store = Store(tmp_path / 'store')
    source = tmp_path / 'source'
    source.mkdir()
    (source / 'fixture.txt').write_text('owned fixture')
    config = {'encrypt': True, 'snapshot_engine': 'python', 'profiles': [
        {'id': 'fixture', 'state_dir': str(source), 'include': ['*.txt']}]}
    sid = store.capture(config)['snapshot']
    worker = build_native(tmp_path / 'worker')
    monkeypatch.setattr(api, 'find_native_worker', lambda *a, **k: worker)
    assert api.native_list_snapshots(store.root, store.origin) is None
    client = TestClient(api.create_fastapi_app(store=store))
    with monkeypatch.context() as pure:
        pure.setattr(api, 'native_list_snapshots', lambda *a, **k: None)
        expected = client.get('/api/v1/snapshots').json()
    assert client.get('/api/v1/snapshots').json() == expected
    assert expected['snapshots'][0]['id'] == sid and 'error' not in expected['snapshots'][0]
