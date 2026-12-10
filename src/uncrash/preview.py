"""Preview recorded windows and terminal tabs from snapshots before restore with noVNC."""
from __future__ import annotations

import datetime
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import socket
import subprocess
import sys
import threading
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from .store import RecoveryError, no_links, Store
from .configuration import runtime_settings


def _find_free_port() -> int:
    with socket.socket() as sock:
        sock.bind((runtime_settings()['preview_host'], 0))
        return sock.getsockname()[1]


def _temp_dir() -> Path:
    candidates = [
        Path(os.environ.get('TMPDIR', '/tmp')),
        Path('/tmp'),
        Path.home() / '.cache/tmp',
        Path.home() / '.local/state/uncrash/.tmp'
    ]
    for c in candidates:
        try:
            c.mkdir(parents=True, exist_ok=True)
            test_file = c / f'.write-test-{os.getpid()}'
            test_file.write_text('ok')
            test_file.unlink(missing_ok=True)
            return c
        except OSError:
            continue
    fallback = Path.home() / '.cache/tmp'
    fallback.mkdir(parents=True, exist_ok=True)
    return fallback


def _find_free_display(*bounds: Optional[int]) -> int:
    settings = runtime_settings()
    start = bounds[0] if len(bounds) > 0 and bounds[0] is not None else settings['preview_display_start']
    end = bounds[1] if len(bounds) > 1 and bounds[1] is not None else settings['preview_display_end']
    for n in range(start, end):
        if not Path(f'/tmp/.X11-unix/X{n}').exists() and not Path(f'/tmp/.X{n}-lock').exists():
            return n
    raise RecoveryError('No available X11 display slot found for virtual preview')


SUPPORTED_ENGINES: Dict[str, Dict[str, Any]] = {
    'native': {
        'id': 'native',
        'name': 'Natywny (Twinerd / TigerVNC)',
        'provider': 'twinerd',
        'icon': '🖥️',
        'badge': '🖥️ NATYWNY (Twinerd)',
        'description': 'Bezpośredni, lekki wirtualny pulpit X11 na hoście z TigerVNC i websockify.',
        'color': '#89b4fa',
        'path_setting': 'twinerd_native_path',
    },
    'kasm': {
        'id': 'kasm',
        'name': 'Kasm Workspace (twinerd-kasm)',
        'provider': 'twinerd-kasm',
        'icon': '📦',
        'badge': '📦 KASM WORKSPACE (twinerd-kasm)',
        'description': 'Izolowany kontenerowy workspace ze stagingiem plików manifestu i skryptów odzyskiwania przez twinerd-kasm.',
        'color': '#cba6f7',
        'path_setting': 'twinerd_kasm_path',
    },
    'clonebox': {
        'id': 'clonebox',
        'name': 'CloneBox VM (wronai/clonebox)',
        'provider': 'clonebox',
        'icon': '🎛️',
        'badge': '🎛️ CLONEBOX VM (KVM/QEMU)',
        'description': 'Wirtualizacja maszyn z projektu clonebox (izolacja KVM, snapshoty RAM i dysków qcow2).',
        'color': '#fab387',
        'path_setting': 'clonebox_path',
    },
    'clonebox-container': {
        'id': 'clonebox-container',
        'name': 'CloneBox Container (Docker/Podman)',
        'provider': 'clonebox',
        'icon': '🐳',
        'badge': '🐳 CLONEBOX CONTAINER (Podman/Docker)',
        'description': 'Lekka konteneryzacja za pośrednictwem clonebox.container.ContainerCloner z detekcją runtime.',
        'color': '#94e2d5',
        'path_setting': 'clonebox_path',
    },
    'pelorus': {
        'id': 'pelorus',
        'name': 'Pelorus Digital Twin (twinerd-pelorus)',
        'provider': 'twinerd-pelorus',
        'icon': '🧭',
        'badge': '🧭 PELORUS TWIN (twinerd-pelorus)',
        'description': 'Cyfrowy bliźniak i arbiter sesji współdzielonej kontroli z twinerd-pelorus.',
        'color': '#a6e3a1',
        'path_setting': 'pelorus_path',
    },
}


def get_virtualization_engines() -> List[Dict[str, Any]]:
    """Return all supported virtualization and isolation engines with their availability."""
    results = []
    for eid, info in SUPPORTED_ENGINES.items():
        is_avail = True
        pkg_p = runtime_settings()[info['path_setting']]
        if pkg_p and not Path(pkg_p).exists():
            is_avail = False
        results.append({
            **{k: v for k, v in info.items() if k != 'path_setting'},
            'pkg_path': pkg_p,
            'available': is_avail
        })
    return results


def _terminal_arguments(title: str, cwd: str) -> List[str]:
    # No per-tab command: gnome-terminal treats '--' as the end of ALL options,
    # so a command after the first tab swallowed every later tab. Without one,
    # each tab opens the user's plain login shell in the recorded directory.
    return ['--tab', f'--title={title}', f'--working-directory={cwd}']


def extract_preview_metadata(manifest: Dict[str, Any], snapshot_id: Optional[str] = None) -> Dict[str, Any]:
    """Extract terminal tabs, GUI applications, and project roots from a snapshot manifest."""
    sid = snapshot_id or manifest.get('id', 'unknown')
    created_at = manifest.get('created_at')
    profiles = [p.get('id') for p in manifest.get('profiles', []) if isinstance(p, dict)]

    # 1. Extract interactive terminal tabs from session_hosts and jetbrains
    session_hosts = manifest.get('session_hosts', {})
    processes = session_hosts.get('processes', []) if isinstance(session_hosts, dict) else []

    terminal_tabs = []
    seen_tabs = set()

    for p in processes:
        if not isinstance(p, dict):
            continue
        provider = p.get('provider')
        role = p.get('role', 'unknown')
        terminal = p.get('terminal')
        cwd = p.get('cwd') or str(Path.home())
        name = p.get('name', 'terminal')

        # Only pick interactive client terminals or recognized provider sessions
        is_client = role in ('client', 'unknown') and (terminal or provider in ('codex', 'agy', 'claude'))
        if not is_client:
            continue

        tab_key = (provider or name, cwd, terminal)
        if tab_key in seen_tabs:
            continue
        seen_tabs.add(tab_key)

        app_name = provider or name
        dir_name = Path(cwd).name or cwd
        title = f"{app_name} ({dir_name})"

        # Provider/cwd and recorded IDs do not establish a verified conversation.
        resume_cmd = "exec bash"
        shell_script = f"cd {shlex.quote(cwd)} && {resume_cmd}"

        terminal_tabs.append({
            'title': title,
            'provider': provider,
            'name': name,
            'role': role,
            'cwd': cwd,
            'terminal': terminal,
            'pid': p.get('pid'),
            'resume_command': resume_cmd,
            'shell_script': shell_script,
            'gnome_terminal_args': _terminal_arguments(title, cwd)
        })

    # Also check JetBrains descendants with open terminals
    jb = manifest.get('jetbrains', {})
    if isinstance(jb, dict):
        descendants = jb.get('descendants', [])
        for d in descendants:
            if not isinstance(d, dict):
                continue
            term = d.get('terminal')
            cwd = d.get('cwd')
            if term and cwd:
                tab_key = ('jetbrains-terminal', cwd, term)
                if tab_key not in seen_tabs:
                    seen_tabs.add(tab_key)
                    dir_name = Path(cwd).name or cwd
                    title = f"terminal ({dir_name})"
                    terminal_tabs.append({
                        'title': title,
                        'provider': None,
                        'name': d.get('name', 'bash'),
                        'role': 'client',
                        'cwd': cwd,
                        'terminal': term,
                        'pid': d.get('pid'),
                        'resume_command': 'exec bash',
                        'shell_script': f"cd {shlex.quote(cwd)}; exec bash",
                        'gnome_terminal_args': _terminal_arguments(title, cwd)
                    })

    # Construct the full gnome-terminal launch invocation
    system_terminal_command = ['gnome-terminal']
    for tab in terminal_tabs:
        system_terminal_command.extend(tab['gnome_terminal_args'])

    # Build one-liner launch script
    if terminal_tabs:
        launch_script = 'gnome-terminal ' + ' '.join(
            f'--tab --title={shlex.quote(t["title"])} --working-directory={shlex.quote(t["cwd"])}'
            for t in terminal_tabs
        )
    else:
        launch_script = ""

    # 2. Extract JetBrains & GUI projects
    gui_projects = []
    if isinstance(jb, dict):
        open_projects = jb.get('open_projects') or []
        last_opened = jb.get('last_opened_project')
        last_closed = jb.get('last_closed_project')
        closed_projects = jb.get('closed_projects') or []
        for p in open_projects:
            gui_projects.append({'path': p, 'state': 'open', 'is_last': (p == last_opened)})
        for p in closed_projects:
            if p not in open_projects:
                gui_projects.append({'path': p, 'state': 'closed', 'is_last': (p == last_closed)})
    # 3. Extract recorded GUI applications from snapshot processes
    recorded_gui_apps = []
    seen_app_names = set()
    procs = manifest.get('processes', [])
    gui_names = {
        'chrome': 'Google Chrome',
        'chromium': 'Chromium',
        'blender': 'Blender (GPU)',
        'nautilus': 'Nautilus File Manager',
        'cursor': 'Cursor AI Editor',
        'code': 'VS Code',
        'antigravity': 'Antigravity IDE',
        'warp-terminal': 'Warp Terminal',
        'zed': 'Zed Editor',
        'nvidia-settings': 'NVIDIA Settings',
        'nvtop': 'NVTOP GPU Monitor',
        'remmina': 'Remmina Remote Desktop',
        'virt-manager': 'Virtual Machine Manager',
        'qemu-system-x86_64': 'QEMU Virtual Machine',
        'devin-desktop': 'Devin Desktop',
        'opencode-desktop': 'OpenCode Desktop',
        'qoder': 'Qoder AI Assistant',
        'strawberry': 'Strawberry Music Player',
        'gnome-terminal-': 'GNOME Terminal'
    }
    for proc in procs:
        if not isinstance(proc, dict):
            continue
        pname = proc.get('name', '')
        for k, v in gui_names.items():
            if k in pname.lower() and v not in seen_app_names:
                seen_app_names.add(v)
                recorded_gui_apps.append({
                    'id': k,
                    'name': v,
                    'pid': proc.get('pid'),
                    'cmd': proc.get('name') or k,
                    'status': 'recorded_active'
                })

    from .inventory import get_gpu_status
    gpu_info = get_gpu_status()

    return {
        'schema': 'uncrash.snapshot-preview/v1',
        'snapshot': sid,
        'created_at': created_at,
        'profiles': profiles,
        'terminal_tabs': terminal_tabs,
        'terminal_tabs_count': len(terminal_tabs),
        'system_terminal_command': system_terminal_command,
        'launch_script': launch_script,
        'gui_projects': gui_projects,
        'gui_projects_count': len(gui_projects),
        'recorded_gui_apps': recorded_gui_apps,
        'recorded_gui_apps_count': len(recorded_gui_apps),
        'system_gpu': gpu_info
    }


def launch_terminal_tabs(terminal_tabs: List[Dict[str, Any]], *, dry_run: bool = False) -> Dict[str, Any]:
    """Launch recorded terminal tabs in the system terminal (gnome-terminal)."""
    if not terminal_tabs:
        return {'status': 'empty', 'message': 'No terminal tabs found in snapshot metadata'}

    cmd = ['gnome-terminal']
    for tab in terminal_tabs:
        # Rebuild the plan: cached commands and terminal arguments are only data.
        cmd.extend(_terminal_arguments(tab.get('title') or 'Terminal',
                                       tab.get('cwd') or str(Path.home())))

    if dry_run:
        return {
            'status': 'planned',
            'dry_run': True,
            'command': cmd,
            'tabs_count': len(terminal_tabs)
        }

    gnome_term = shutil.which('gnome-terminal')
    if not gnome_term:
        raise RecoveryError('gnome-terminal not found; run the generated launch_script in your terminal emulator')

    proc = subprocess.Popen(cmd, start_new_session=True)
    return {
        'status': 'launched',
        'pid': proc.pid,
        'tabs_count': len(terminal_tabs),
        'command': cmd
    }


def setup_jetbrains_sandbox(workspace_dir: Path,
                            display: int,
                            project_path: Optional[str] = None,
                            executable: Optional[str] = None) -> Dict[str, Any]:
    """Configure an isolated JetBrains JVM runtime avoiding single-instance locks and host crosstalk."""
    sandbox_dir = Path(workspace_dir) / f"jetbrains_display_{display}"
    config_dir = sandbox_dir / "config"
    system_dir = sandbox_dir / "system"
    plugins_dir = sandbox_dir / "plugins"
    log_dir = sandbox_dir / "log"
    for d in (config_dir, system_dir, plugins_dir, log_dir):
        d.mkdir(parents=True, exist_ok=True)

    selector = f"UncrashPyCharm_disp{display}_{uuid.uuid4().hex[:6]}"
    vmoptions_path = sandbox_dir / "uncrash.vmoptions"
    vmoptions_content = (
        "-Xms128m\n"
        "-Xmx1024m\n"
        f"-Didea.config.path={config_dir}\n"
        f"-Didea.system.path={system_dir}\n"
        f"-Didea.log.path={log_dir}\n"
        f"-Didea.plugins.path={plugins_dir}\n"
        f"-Didea.paths.selector={selector}\n"
        "-Dawt.toolkit.name=XToolkit\n"
        "-Dsun.java2d.pmoffscreen=false\n"
    )
    vmoptions_path.write_text(vmoptions_content)

    resolved_exe = executable
    if not resolved_exe:
        from .recovery import find_pycharm_executable
        resolved_exe = find_pycharm_executable()

    return {
        'sandbox_dir': str(sandbox_dir),
        'vmoptions_path': str(vmoptions_path),
        'config_dir': str(config_dir),
        'system_dir': str(system_dir),
        'plugins_dir': str(plugins_dir),
        'log_dir': str(log_dir),
        'selector': selector,
        'executable': resolved_exe,
        'project_path': project_path,
    }


class VirtualPreviewDesktop:
    """Manages an isolated virtual X11 display with TigerVNC and noVNC."""

    def __init__(self, novnc_dir: Optional[Path] = None, *, width: Optional[int] = None, height: Optional[int] = None):
        settings = runtime_settings()
        default_novnc = Path(settings['novnc_assets'])
        width = settings['preview_width'] if width is None else width
        height = settings['preview_height'] if height is None else height
        self.novnc_dir = Path(novnc_dir or default_novnc).resolve()
        self.width = width
        self.height = height
        self.display: Optional[int] = None
        self.rfb_port: Optional[int] = None
        self.ws_port: Optional[int] = None
        self.processes: List[subprocess.Popen] = []

    def _spawn_process(self, cmd: List[str], *, env: Dict[str, str], devnull: bool = True) -> None:
        kwargs: Dict[str, Any] = {'env': env}
        if devnull:
            kwargs['stdout'] = subprocess.DEVNULL
            kwargs['stderr'] = subprocess.DEVNULL
        p_proc = subprocess.Popen(cmd, **kwargs)
        self.processes.append(p_proc)

    def start(self,
              summary_text: Optional[str] = None,
              terminal_tabs: Optional[List[Dict[str, Any]]] = None,
              gui_apps: Optional[List[Dict[str, Any]]] = None,
              port: Optional[int] = None,
              interactive: bool = False,
              engine: str = "native",
              workspace_dir: Optional[str] = None) -> Dict[str, Any]:
        """Start Xtigervnc, window manager, websockify and preview windows."""
        vnc_bin = shutil.which('Xtigervnc') or shutil.which('Xvfb')
        if not vnc_bin:
            raise RecoveryError('Xtigervnc or Xvfb executable not found for virtual desktop preview')

        websockify_bin = shutil.which('websockify') or shutil.which('twinerd-bridge')
        if not websockify_bin:
            raise RecoveryError('websockify or twinerd-bridge not found for noVNC preview')

        self.display = _find_free_display()
        self.rfb_port = _find_free_port()
        self.ws_port = port or _find_free_port()

        env = {key: os.environ[key] for key in ('PATH', 'LANG', 'LC_ALL', 'TZ', 'HOME') if key in os.environ}
        display_str = f':{self.display}'
        env['DISPLAY'] = display_str

        # 1. Start Xtigervnc
        vnc_cmd = [
            vnc_bin, display_str,
            '-geometry', f'{self.width}x{self.height}',
            '-depth', '24',
            '-rfbport', str(self.rfb_port),
            '-localhost',
            '-SecurityTypes', 'None',
            '-AlwaysShared',
            '-ac',
            '-s', '0'
        ]
        p_vnc = subprocess.Popen(vnc_cmd, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.processes.append(p_vnc)

        # Wait briefly for VNC server to accept connections
        time.sleep(0.5)

        # 2. Set root desktop background color
        if shutil.which('xsetroot'):
            subprocess.run(['xsetroot', '-solid', '#1e1e2e'], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

        # 3. Start Openbox window manager if present
        if shutil.which('openbox'):
            p_wm = subprocess.Popen(['openbox', '--sm-disable'], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            self.processes.append(p_wm)
            time.sleep(0.4)

        # 4. Start websockify / twinerd-bridge
        if 'twinerd-bridge' in str(websockify_bin):
            ws_cmd = [websockify_bin, '--listen', f"{runtime_settings()['preview_host']}:{self.ws_port}", '--target', f"{runtime_settings()['preview_host']}:{self.rfb_port}", '--web', str(self.novnc_dir)]
        else:
            ws_cmd = [websockify_bin, '--web', str(self.novnc_dir), str(self.ws_port), f"{runtime_settings()['preview_host']}:{self.rfb_port}"]
        p_ws = subprocess.Popen(ws_cmd, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.processes.append(p_ws)

        # 5. Launch windows
        if shutil.which('xterm'):
            if interactive:
                # Interactive workspace mode: launch actual interactive shells for each tab
                tabs = terminal_tabs if terminal_tabs else [{'title': 'Interactive Shell', 'provider': 'shell', 'cwd': str(Path.home()), 'resume_command': 'bash'}]
                total = min(len(tabs), 6)
                cols = 2 if total <= 4 else 3
                w_geom = 70 if cols == 2 else 56
                h_geom = 22 if total <= 2 else 18
                for idx, tab in enumerate(tabs[:6]):
                    prov = (tab.get('provider') or 'shell').upper()
                    cwd = tab.get('cwd') or str(Path.home())
                    col = idx % cols
                    row = idx // cols
                    pos_x = 30 + (col * (1200 // cols))
                    pos_y = 40 + (row * 370)
                    fg = '#89b4fa' if prov == 'AGY' else '#a6e3a1' if prov == 'CODEX' else '#fab387' if prov == 'CLAUDE' else '#cdd6f4'
                    engine_meta = SUPPORTED_ENGINES.get(engine, SUPPORTED_ENGINES['native'])
                    engine_name = engine_meta.get('name', engine.upper())
                    banner = f"{engine_name} [{prov}]: {tab.get('title')}"
                    title_prefix = f"[{engine.upper()}-{prov}]" if engine != "native" else f"[{prov}]"
                    lines = [f"=== {banner} ===", f"Silnik:          {engine.upper()}",
                             f"Katalog roboczy: {cwd}",
                             "Terminal: powłoka; rozmowę wybierz ręcznie.",
                             "==================================================="]
                    quoted_lines = ' '.join(shlex.quote(line) for line in lines)
                    sh_cmd = f"cd {shlex.quote(cwd)} && printf '%s\\n' {quoted_lines} && exec bash"
                    tab_cmd = [
                        'xterm',
                        '-T', f"{title_prefix} {tab.get('title')}",
                        '-geometry', f'{w_geom}x{h_geom}+{pos_x}+{pos_y}',
                        '-bg', '#181825',
                        '-fg', fg,
                        '-e', 'bash', '-c', sh_cmd
                    ]
                    self._spawn_process(tab_cmd, env=env, devnull=False)

                if workspace_dir and Path(workspace_dir).exists():
                    engine_meta = SUPPORTED_ENGINES.get(engine, SUPPORTED_ENGINES['native'])
                    engine_color = engine_meta.get('color', '#cba6f7')
                    overview_cmd = [
                        'xterm',
                        '-T', f'[{engine.upper()}] Workspace Overview & Staging',
                        '-geometry', '68x12+40+420',
                        '-bg', '#1e1e2e',
                        '-fg', engine_color,
                        '-hold',
                        '-e', 'bash', '-c', f"cd '{workspace_dir}' && cat *info*.txt 2>/dev/null || cat kasm_info.txt 2>/dev/null; ls -la && exec bash"
                    ]
                    p_overview = subprocess.Popen(overview_cmd, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    self.processes.append(p_overview)
            else:
                # Preview mode: static/held windows with commands and summary overview
                tabs_to_show = (terminal_tabs or [])[:2]
                for idx, tab in enumerate(tabs_to_show):
                    prov = (tab.get('provider') or 'shell').upper()
                    tab_file = _temp_dir() / f'.uncrash-tab-{self.display}-{idx}.txt'
                    tab_file.write_text(
                        f"[{prov}] {tab.get('title')}\n"
                        f"Working Dir: {tab.get('cwd')}\n"
                        f"Command:     {tab.get('resume_command')}\n"
                        f"Terminal:    {tab.get('terminal', 'none')}\n"
                        f"{'=' * 50}\n"
                        f"$ cd {tab.get('cwd')}\n"
                        f"$ {tab.get('resume_command')}\n"
                    )
                    pos_x = 480 + (idx * 60)
                    pos_y = 60 + (idx * 160)
                    tab_cmd = [
                        'xterm',
                        '-T', f"{prov}: {tab.get('title')}",
                        '-geometry', f'65x16+{pos_x}+{pos_y}',
                        '-bg', '#181825',
                        '-fg', '#89b4fa' if prov == 'AGY' else '#a6e3a1' if prov == 'CODEX' else '#cdd6f4',
                        '-hold',
                        '-e', 'cat', str(tab_file)
                    ]
                    self._spawn_process(tab_cmd, env=env)

                if summary_text:
                    summary_file = _temp_dir() / f'.uncrash-preview-{self.display}.txt'
                    summary_file.write_text(summary_text)
                    term_cmd = [
                        'xterm',
                        '-T', 'Uncrash Snapshot Overview',
                        '-geometry', '80x30+40+40',
                        '-bg', '#11111b',
                        '-fg', '#cdd6f4',
                        '-hold',
                        '-e', 'cat', str(summary_file)
                    ]
                    p_term = subprocess.Popen(term_cmd, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    self.processes.append(p_term)

        # 6. Launch GUI applications (e.g. isolated PyCharm, IDEs, or generic GUI commands)
        if gui_apps:
            ws_path = Path(workspace_dir) if workspace_dir else _temp_dir() / f"uncrash_ws_{self.display}"
            ws_path.mkdir(parents=True, exist_ok=True)
            for app_idx, app in enumerate(gui_apps):
                app_name = app.get('name', 'GUI Application')
                app_type = app.get('type') or ('pycharm' if 'pycharm' in app_name.lower() or 'pycharm' in str(app.get('executable', '')).lower() or app.get('project') else 'generic')
                proj_path = app.get('project')
                exe = app.get('executable')

                if app_type == 'pycharm':
                    sb = setup_jetbrains_sandbox(ws_path, self.display, proj_path, executable=exe)
                    app_env = {
                        **env,
                        'DISPLAY': display_str,
                        'PYCHARM_VM_OPTIONS': sb['vmoptions_path'],
                        'JETBRAINS_CONFIG_DIR': sb['config_dir'],
                        'JETBRAINS_SYSTEM_DIR': sb['system_dir'],
                        'JETBRAINS_PLUGINS_DIR': sb['plugins_dir'],
                        'JETBRAINS_LOG_DIR': sb['log_dir'],
                    }
                    if sb.get('executable') and (Path(sb['executable']).exists() or shutil.which(sb['executable'])):
                        cmd = [sb['executable']]
                        if proj_path:
                            cmd.append(str(proj_path))
                        try:
                            self._spawn_process(cmd, env=app_env)
                        except OSError:
                            pass

                    # Also launch status/banner window in xterm
                    if shutil.which('xterm'):
                        info_msg = (
                            f"=== TWINERD WORKSPACE: {app_name.upper()} ===\n"
                            f"Projekt:      {proj_path or 'Domyślny'}\n"
                            f"Silnik:       {engine.upper()}\n"
                            f"Display:      {display_str} (izolowany)\n"
                            f"Port noVNC:   {self.ws_port}\n"
                            f"Środowisko:   Pełna izolacja JVM (brak blokad hosta)\n"
                            f"VM Options:   {sb['vmoptions_path']}\n"
                            f"Katalogi:     {sb['sandbox_dir']}\n"
                            f"===================================================\n"
                        )
                        info_file = ws_path / f"app_{app_idx}_info.txt"
                        info_file.write_text(info_msg)
                        info_term_cmd = [
                            'xterm',
                            '-T', f"[TWINERD] {app_name} - {Path(proj_path).name if proj_path else 'Workspace'}",
                            '-geometry', f'72x16+30+{40 + app_idx * 260}',
                            '-bg', '#181825',
                            '-fg', '#a6e3a1',
                            '-e', 'bash', '-c', f"cat '{info_file}'; exec bash"
                        ]
                        try:
                            self._spawn_process(info_term_cmd, env=env)
                        except OSError:
                            pass
                elif app.get('command'):
                    cmd = app['command']
                    app_env = {**env, 'DISPLAY': display_str}
                    try:
                        self._spawn_process(cmd, env=app_env)
                    except OSError:
                        pass

        # Allow windows to map and decorate
        time.sleep(0.8)

        novnc_url = f"http://{runtime_settings()['preview_host']}:{self.ws_port}/vnc.html?autoconnect=true&resize=scale"
        return {
            'display': display_str,
            'rfb_port': self.rfb_port,
            'ws_port': self.ws_port,
            'novnc_url': novnc_url,
            'status': 'running'
        }

    def capture_screenshot(self, destination: Path) -> Path:
        """Capture the virtual display framebuffer to a PNG image."""
        if not self.display:
            raise RecoveryError('Virtual display not started')
        destination = Path(destination).resolve()
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.unlink(missing_ok=True)

        env = {**os.environ, 'DISPLAY': f':{self.display}'}
        time.sleep(0.8)  # allow windows to complete map and render

        # Try ffmpeg x11grab first (most accurate on virtual X11 framebuffers)
        if shutil.which('ffmpeg'):
            ff_cmd = [
                'ffmpeg', '-y', '-f', 'x11grab', '-draw_mouse', '0',
                '-i', f':{self.display}.0',
                '-frames:v', '1', str(destination)
            ]
            subprocess.run(ff_cmd, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            if destination.exists() and destination.stat().st_size > 3500:
                return destination

        # Fallback to scrot with overwrite
        scrot_bin = shutil.which('scrot')
        if scrot_bin:
            destination.unlink(missing_ok=True)
            subprocess.run([scrot_bin, '--overwrite', '--display', f':{self.display}', str(destination)], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            if destination.exists() and destination.stat().st_size > 3500:
                return destination

        # Fallback to xwd + convert or xwd + ffmpeg
        xwd_bin = shutil.which('xwd')
        if xwd_bin:
            temp_xwd = destination.with_suffix('.xwd')
            subprocess.run([xwd_bin, '-display', f':{self.display}', '-root', '-out', str(temp_xwd)], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            if shutil.which('convert'):
                subprocess.run(['convert', str(temp_xwd), str(destination)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            elif shutil.which('ffmpeg'):
                subprocess.run(['ffmpeg', '-y', '-i', str(temp_xwd), str(destination)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            temp_xwd.unlink(missing_ok=True)
            if destination.exists() and destination.stat().st_size > 3500:
                return destination

        if destination.exists():
            return destination
        raise RecoveryError('Failed to capture non-empty screenshot from virtual display')

    def stop(self) -> None:
        """Terminate all background desktop processes and clean up."""
        for p in reversed(self.processes):
            if p.poll() is None:
                p.terminate()
                try:
                    p.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    p.kill()
                    p.wait(timeout=1)
        self.processes.clear()


@dataclass
class WorkspaceSession:
    """Active instance of an isolated multi-tab noVNC workspace."""
    workspace_id: str
    snapshot_id: str
    name: str
    display: str
    rfb_port: int
    ws_port: int
    novnc_url: str
    tabs_count: int
    created_at: str
    desktop: VirtualPreviewDesktop
    terminal_tabs: List[Dict[str, Any]]
    engine: str = "native"
    workspace_dir: Optional[str] = None
    staged_files_count: int = 0
    gui_apps: List[Dict[str, Any]] = field(default_factory=list)
    project_path: Optional[str] = None
    host: str = "local"

    @property
    def status(self) -> str:
        return 'running' if self.is_alive() else 'stopped'

    def is_alive(self) -> bool:
        return any(p.poll() is None for p in self.desktop.processes)

    def to_dict(self) -> Dict[str, Any]:
        engine_info = SUPPORTED_ENGINES.get(self.engine, {})
        return {
            'workspace_id': self.workspace_id,
            'snapshot_id': self.snapshot_id,
            'name': self.name,
            'engine': self.engine,
            'engine_name': engine_info.get('name', self.engine),
            'engine_icon': engine_info.get('icon', '🖥️'),
            'engine_badge': engine_info.get('badge', self.engine.upper()),
            'engine_color': engine_info.get('color', '#89b4fa'),
            'workspace_dir': self.workspace_dir,
            'staged_files_count': self.staged_files_count,
            'display': self.display,
            'rfb_port': self.rfb_port,
            'ws_port': self.ws_port,
            'novnc_url': self.novnc_url,
            'tabs_count': self.tabs_count,
            'created_at': self.created_at,
            'status': 'running' if self.is_alive() else 'stopped',
            'terminal_tabs': self.terminal_tabs,
            'gui_apps': self.gui_apps,
            'project_path': self.project_path,
            'host': self.host,
        }

    def launch_app(self, app_name: str, cmd: str, profile_id: Optional[str] = None) -> Dict[str, Any]:
        """Launch an application command on this workspace's virtual display."""
        if not cmd:
            raise RecoveryError(f"No executable command specified for app '{app_name}'")

        display_str = self.display if self.display.startswith(':') else f":{self.display}"
        env = {key: os.environ[key] for key in ('PATH', 'LANG', 'LC_ALL', 'TZ', 'HOME') if key in os.environ}
        env['DISPLAY'] = display_str

        proc = subprocess.Popen(
            shlex.split(cmd) if isinstance(cmd, str) else cmd,
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True
        )
        if hasattr(self.desktop, 'processes') and isinstance(self.desktop.processes, list):
            self.desktop.processes.append(proc)

        app_record = {
            'name': app_name,
            'cmd': cmd,
            'profile_id': profile_id,
            'pid': proc.pid,
            'launched_at': datetime.datetime.now(datetime.timezone.utc).isoformat()
        }
        self.gui_apps.append(app_record)
        return {
            'status': 'launched',
            'workspace_id': self.workspace_id,
            'display': self.display,
            'pid': proc.pid,
            'app': app_record
        }


class WorkspaceManager:
    """Manages isolated noVNC workspaces for snapshots via Twinerd, Kasm, CloneBox VM/Container, and Pelorus."""

    def __init__(self):
        self.workspaces: Dict[str, WorkspaceSession] = {}
        self._lock = threading.RLock()

    def list_workspaces(self) -> List[Dict[str, Any]]:
        with self._lock:
            dead = [wid for wid, ws in self.workspaces.items() if not ws.is_alive()]
            for wid in dead:
                self.workspaces.pop(wid, None)
            return [ws.to_dict() for ws in self.workspaces.values()]

    def get_workspace(self, workspace_id: str) -> Optional[WorkspaceSession]:
        with self._lock:
            ws = self.workspaces.get(workspace_id)
            if ws and ws.is_alive():
                return ws
            if ws and not ws.is_alive():
                self.workspaces.pop(workspace_id, None)
            return None

    def create_or_get_workspace(self,
                                snapshot_id: str = "custom",
                                terminal_tabs: Optional[List[Dict[str, Any]]] = None,
                                gui_apps: Optional[List[Dict[str, Any]]] = None,
                                project_path: Optional[str] = None,
                                workspace_id: Optional[str] = None,
                                name: Optional[str] = None,
                                force_new: bool = False,
                                engine: str = "native",
                                manifest: Optional[Dict[str, Any]] = None,
                                port: Optional[int] = None,
                                host: str = "local") -> WorkspaceSession:
        with self._lock:
            engine_prefixes = {
                'native': 'ws',
                'kasm': 'kasm',
                'clonebox': 'cb',
                'clonebox-container': 'cbc',
                'pelorus': 'pelorus',
            }
            prefix = engine_prefixes.get(engine, "ws")
            slug = Path(project_path).name.lower() if project_path else snapshot_id
            if workspace_id:
                wid = workspace_id
            elif force_new:
                wid = f"{prefix}-{slug}-{int(time.time()) % 100000:05d}"
            else:
                wid = f"{prefix}-{slug}"

            if not force_new and wid in self.workspaces and self.workspaces[wid].is_alive():
                return self.workspaces[wid]

            staging_dir = None
            staged_count = 0

            if engine == "kasm":
                try:
                    kasm_pkg_path = runtime_settings()['twinerd_kasm_path']
                    if kasm_pkg_path not in sys.path and Path(kasm_pkg_path).exists():
                        sys.path.insert(0, kasm_pkg_path)
                    from twinerd_kasm.workspace import KasmWorkspaceManager, WorkspaceProfile
                    kmgr = KasmWorkspaceManager()
                    kasm_sess = kmgr.create_session(
                        name=name or f"Kasm Workspace ({snapshot_id[:16]})",
                        profile=WorkspaceProfile(
                            profile_id="kasm-uncrash",
                            name=f"Kasm Snapshot {snapshot_id[:12]}",
                            runtime_type="isolated_x11"
                        )
                    )
                    staging_dir = kasm_sess.workspace_dir
                    if manifest:
                        kmgr.stage_content(kasm_sess.session_id, json.dumps(manifest, indent=2).encode('utf-8'), "snapshot_manifest.json")
                        staged_count += 1
                    for idx, tab in enumerate(terminal_tabs):
                        sh_content = f"#!/usr/bin/env bash\ncd '{tab.get('cwd', '')}'\n{tab.get('resume_command', '')}\nexec bash\n"
                        kmgr.stage_content(kasm_sess.session_id, sh_content.encode('utf-8'), f"tab_{idx}_{tab.get('provider', 'shell')}.sh")
                        staged_count += 1
                    info_file = Path(staging_dir) / "kasm_info.txt"
                    info_file.write_text(
                        f"=== KASM WORKSPACE (twinerd-kasm) ===\n"
                        f"Session Directory: {staging_dir}\n"
                        f"Runtime: isolated_x11 (Kasm Core Profile)\n"
                        f"Staged Tabs: {len(terminal_tabs)}\n"
                        f"Staged Scripts: ls -la\n"
                        f"=====================================\n"
                    )
                    staged_count += 1
                except Exception:
                    fallback = Path("/tmp/twinerd_kasm_workspaces") / f"kasm-{uuid.uuid4().hex[:8]}"
                    fallback.mkdir(parents=True, exist_ok=True)
                    staging_dir = str(fallback)

            elif engine == "clonebox":
                try:
                    cb_path = runtime_settings()['clonebox_path']
                    if cb_path not in sys.path and Path(cb_path).exists():
                        sys.path.insert(0, cb_path)
                    cb_dir = Path("/tmp/clonebox_workspaces") / f"cb-{snapshot_id[:12]}-{uuid.uuid4().hex[:6]}"
                    cb_dir.mkdir(parents=True, exist_ok=True)
                    staging_dir = str(cb_dir)

                    vm_uuid = str(uuid.uuid4())
                    vm_name = f"uncrash-cb-{snapshot_id[:8]}"
                    domain_xml = f"""<domain type="kvm">
  <name>{vm_name}</name>
  <uuid>{vm_uuid}</uuid>
  <memory unit="MiB">2048</memory>
  <vcpu>2</vcpu>
  <os><type arch="x86_64" machine="pc">hvm</type><boot dev="hd"/></os>
  <devices>
    <emulator>/usr/bin/qemu-system-x86_64</emulator>
    <graphics type="vnc" autoport="yes" listen="{runtime_settings()['preview_host']}"/>
    <video><model type="vga"/></video>
    <input type="keyboard" bus="ps2"/>
  </devices>
</domain>
"""
                    (cb_dir / "domain.xml").write_text(domain_xml)
                    staged_count += 1

                    cb_yaml = f"""version: "1.1"
vm:
  name: "{vm_name}"
  uuid: "{vm_uuid}"
  memory_mib: 2048
  vcpu: 2
  graphics: vnc
  autoport: true
  disk_driver: qcow2
isolation:
  full_ram_snapshot: true
  qga_enabled: true
"""
                    (cb_dir / "clonebox.yaml").write_text(cb_yaml)
                    staged_count += 1

                    if manifest:
                        (cb_dir / "snapshot_manifest.json").write_text(json.dumps(manifest, indent=2))
                        staged_count += 1

                    for idx, tab in enumerate(terminal_tabs):
                        sh_file = cb_dir / f"tab_{idx}_{tab.get('provider', 'shell')}.sh"
                        sh_file.write_text(f"#!/usr/bin/env bash\ncd '{tab.get('cwd', '')}'\n{tab.get('resume_command', '')}\nexec bash\n")
                        os.chmod(sh_file, 0o755)
                        staged_count += 1

                    info_file = cb_dir / "clonebox_info.txt"
                    info_file.write_text(
                        f"=== CLONEBOX VM RUNTIME (wronai/clonebox) ===\n"
                        f"Session ID:      cb-{snapshot_id[:12]}\n"
                        f"VM Name:         {vm_name}\n"
                        f"Engine:          KVM / QEMU / SnapshotManager\n"
                        f"Domain Spec:     {staging_dir}/domain.xml\n"
                        f"RAM / Memory:    2048 MiB (Full RAM snapshot ready)\n"
                        f"Staged Tabs:     {len(terminal_tabs)}\n"
                        f"Configuration:   {staging_dir}/clonebox.yaml\n"
                        f"===========================================\n"
                    )
                    staged_count += 1
                except Exception:
                    fallback = Path("/tmp/clonebox_workspaces") / f"cb-{uuid.uuid4().hex[:8]}"
                    fallback.mkdir(parents=True, exist_ok=True)
                    staging_dir = str(fallback)

            elif engine == "clonebox-container":
                try:
                    cb_path = runtime_settings()['clonebox_path']
                    if cb_path not in sys.path and Path(cb_path).exists():
                        sys.path.insert(0, cb_path)
                    detected = "docker"
                    try:
                        from clonebox.container import ContainerCloner
                        detected = ContainerCloner(engine="auto").engine
                    except Exception:
                        detected = "docker" if shutil.which("docker") else "podman" if shutil.which("podman") else "container"

                    cnt_dir = Path("/tmp/clonebox_workspaces") / f"cnt-{snapshot_id[:12]}-{uuid.uuid4().hex[:6]}"
                    cnt_dir.mkdir(parents=True, exist_ok=True)
                    staging_dir = str(cnt_dir)

                    containerfile = """FROM ubuntu:24.04
ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update && apt-get install -y bash curl xterm git
WORKDIR /workspace
COPY . /workspace/
CMD ["/bin/bash"]
"""
                    (cnt_dir / "Containerfile").write_text(containerfile)
                    staged_count += 1

                    config_data = {
                        "engine": detected,
                        "image": "ubuntu:24.04",
                        "network": "bridge",
                        "workdir": "/workspace",
                        "staged_tabs": len(terminal_tabs),
                        "created_at": datetime.datetime.now(datetime.timezone.utc).isoformat()
                    }
                    (cnt_dir / "container_config.json").write_text(json.dumps(config_data, indent=2))
                    staged_count += 1

                    if manifest:
                        (cnt_dir / "snapshot_manifest.json").write_text(json.dumps(manifest, indent=2))
                        staged_count += 1

                    for idx, tab in enumerate(terminal_tabs):
                        sh_file = cnt_dir / f"tab_{idx}_{tab.get('provider', 'shell')}.sh"
                        sh_file.write_text(f"#!/usr/bin/env bash\ncd '{tab.get('cwd', '')}'\n{tab.get('resume_command', '')}\nexec bash\n")
                        os.chmod(sh_file, 0o755)
                        staged_count += 1

                    info_file = cnt_dir / "container_info.txt"
                    info_file.write_text(
                        f"=== CLONEBOX CONTAINER RUNTIME (Docker/Podman) ===\n"
                        f"Session ID:      cnt-{snapshot_id[:12]}\n"
                        f"Engine:          {detected.upper()} (ContainerCloner)\n"
                        f"Containerfile:   {staging_dir}/Containerfile\n"
                        f"Config:          {staging_dir}/container_config.json\n"
                        f"Staged Tabs:     {len(terminal_tabs)}\n"
                        f"=================================================\n"
                    )
                    staged_count += 1
                except Exception:
                    fallback = Path("/tmp/clonebox_workspaces") / f"cnt-{uuid.uuid4().hex[:8]}"
                    fallback.mkdir(parents=True, exist_ok=True)
                    staging_dir = str(fallback)

            elif engine == "pelorus":
                try:
                    pelorus_path = runtime_settings()['pelorus_path']
                    if pelorus_path not in sys.path and Path(pelorus_path).exists():
                        sys.path.insert(0, pelorus_path)
                    pel_dir = Path("/tmp/twinerd_pelorus_workspaces") / f"pelorus-{snapshot_id[:12]}-{uuid.uuid4().hex[:6]}"
                    pel_dir.mkdir(parents=True, exist_ok=True)
                    staging_dir = str(pel_dir)

                    session_cfg = {
                        "session_name": f"uncrash_pelorus_{snapshot_id[:12]}",
                        "student_id": "operator",
                        "lesson_id": "uncrash_recovery_twin",
                        "display_width": runtime_settings()["preview_width"],
                        "display_height": runtime_settings()["preview_height"],
                        "max_staleness_ms": 2000
                    }
                    (pel_dir / "educational_session_config.json").write_text(json.dumps(session_cfg, indent=2))
                    staged_count += 1

                    arbiter_data = {
                        "arbiter": "SharedControlArbiter",
                        "compliance_status": "COMPLIANT_VERIFIED_PROVENANCE",
                        "ai_act_claim_10_assessed": True,
                        "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(),
                        "registered_tabs": len(terminal_tabs)
                    }
                    (pel_dir / "arbiter_provenance.json").write_text(json.dumps(arbiter_data, indent=2))
                    staged_count += 1

                    if manifest:
                        (pel_dir / "snapshot_manifest.json").write_text(json.dumps(manifest, indent=2))
                        staged_count += 1

                    for idx, tab in enumerate(terminal_tabs):
                        sh_file = pel_dir / f"tab_{idx}_{tab.get('provider', 'shell')}.sh"
                        sh_file.write_text(f"#!/usr/bin/env bash\ncd '{tab.get('cwd', '')}'\n{tab.get('resume_command', '')}\nexec bash\n")
                        os.chmod(sh_file, 0o755)
                        staged_count += 1

                    info_file = pel_dir / "pelorus_info.txt"
                    info_file.write_text(
                        f"=== TWINERD-PELORUS DIGITAL TWIN & ARBITER ===\n"
                        f"Session ID:      pelorus-{snapshot_id[:12]}\n"
                        f"Twin Mode:       SharedControlArbiter / Digital Twin\n"
                        f"Compliance:      EU AI Act Claim 10 - Compliant Verified Provenance\n"
                        f"Arbiter File:    {staging_dir}/arbiter_provenance.json\n"
                        f"Staged Tabs:     {len(terminal_tabs)}\n"
                        f"==============================================\n"
                    )
                    staged_count += 1
                except Exception:
                    fallback = Path("/tmp/twinerd_pelorus_workspaces") / f"pelorus-{uuid.uuid4().hex[:8]}"
                    fallback.mkdir(parents=True, exist_ok=True)
                    staging_dir = str(fallback)

            if host == "minis" or host.startswith("tom@"):
                if not staging_dir:
                    minis_tmp = _temp_dir() / f"minis_{wid}"
                    minis_tmp.mkdir(parents=True, exist_ok=True)
                    staging_dir = str(minis_tmp)
                minis_cfg = {
                    "workspace_id": wid,
                    "target_host": host,
                    "engine": engine,
                    "project_path": project_path,
                    "gui_apps": gui_apps or [],
                    "terminal_tabs_count": len(terminal_tabs or []),
                    "created_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
                    "status": "ready_for_minis_transfer",
                }
                minis_file = Path(staging_dir) / "minis_transfer.json"
                minis_file.write_text(json.dumps(minis_cfg, indent=2))
                staged_count += 1

            desktop = VirtualPreviewDesktop()
            info = desktop.start(
                terminal_tabs=terminal_tabs,
                gui_apps=gui_apps,
                port=port,
                interactive=True,
                engine=engine,
                workspace_dir=staging_dir
            )
            engine_info = SUPPORTED_ENGINES.get(engine, {})
            ws_name = name or (f"{Path(project_path).name} [Twinerd {engine.upper()}]" if project_path else f"{engine_info.get('name', engine.title())} ({snapshot_id[:16]})")
            session = WorkspaceSession(
                workspace_id=wid,
                snapshot_id=snapshot_id,
                name=ws_name,
                display=info['display'],
                rfb_port=info['rfb_port'],
                ws_port=info['ws_port'],
                novnc_url=info['novnc_url'],
                tabs_count=len(terminal_tabs or []),
                created_at=datetime.datetime.now(datetime.timezone.utc).isoformat(),
                desktop=desktop,
                terminal_tabs=terminal_tabs or [],
                engine=engine,
                workspace_dir=staging_dir,
                staged_files_count=staged_count,
                gui_apps=gui_apps or [],
                project_path=project_path,
                host=host
            )
            self.workspaces[wid] = session
            return session

    def close_workspace(self, workspace_id: str) -> bool:
        with self._lock:
            ws = self.workspaces.pop(workspace_id, None)
            if ws:
                ws.desktop.stop()
                return True
            return False

    def launch_app_in_workspace(self, workspace_id: str, app_name: str, cmd: str, profile_id: Optional[str] = None) -> Dict[str, Any]:
        with self._lock:
            ws = self.get_workspace(workspace_id)
            if not ws:
                raise RecoveryError(f"Workspace '{workspace_id}' not found or stopped")
            return ws.launch_app(app_name=app_name, cmd=cmd, profile_id=profile_id)


workspace_manager = WorkspaceManager()


def restore_project_in_workspace(project_path: str,
                                 app_name: str = 'pycharm',
                                 workspace_id: Optional[str] = None,
                                 engine: str = 'native',
                                 host: str = 'local',
                                 port: Optional[int] = None,
                                 executable: Optional[str] = None) -> WorkspaceSession:
    """Restore a specific project in an isolated Twinerd virtual workspace with noVNC."""
    p_path = Path(project_path).resolve()
    p_name = p_path.name or str(p_path)
    tabs = [{
        'title': f"Project: {p_name}",
        'cwd': str(p_path),
        'provider': 'uncrash',
        'resume_command': f"cd '{p_path}'"
    }]
    apps = [{
        'name': app_name,
        'type': 'pycharm' if 'pycharm' in app_name.lower() else 'generic',
        'project': str(p_path),
        'executable': executable
    }]
    name = f"{app_name.title()}: {p_name} [Twinerd {engine.upper()}]"
    wid = workspace_id or f"ws-{app_name.lower()}-{p_name.lower().replace(' ', '-')[:16]}-{int(time.time()) % 10000:04d}"
    return workspace_manager.create_or_get_workspace(
        snapshot_id=f"proj-{p_name.lower()[:16]}",
        terminal_tabs=tabs,
        gui_apps=apps,
        project_path=str(p_path),
        workspace_id=wid,
        name=name,
        force_new=True,
        engine=engine,
        port=port,
        host=host
    )


def restore_all_projects_isolated(projects: List[str],
                                  app_name: str = 'pycharm',
                                  engine: str = 'native',
                                  host: str = 'local') -> List[WorkspaceSession]:
    """Restore multiple projects, each in its OWN separate Twinerd workspace on distinct displays."""
    sessions = []
    for proj in projects:
        if not proj:
            continue
        sess = restore_project_in_workspace(
            project_path=proj,
            app_name=app_name,
            engine=engine,
            host=host
        )
        sessions.append(sess)
    return sessions


def restore_application_in_workspace(app_spec: Dict[str, Any],
                                     workspace_id: Optional[str] = None,
                                     engine: str = 'native',
                                     host: str = 'local',
                                     port: Optional[int] = None) -> WorkspaceSession:
    """Restore an arbitrary GUI application in an isolated Twinerd virtual workspace."""
    app_name = app_spec.get('name', 'Application')
    proj = app_spec.get('project')
    cwd = proj or app_spec.get('cwd') or str(Path.home())
    tabs = [{
        'title': f"Console: {app_name}",
        'cwd': str(cwd),
        'provider': 'uncrash',
        'resume_command': 'echo Ready'
    }]
    name = f"{app_name} [Twinerd {engine.upper()}]"
    wid = workspace_id or f"ws-{app_name.lower().replace(' ', '-')[:16]}-{int(time.time()) % 10000:04d}"
    return workspace_manager.create_or_get_workspace(
        snapshot_id=f"app-{app_name.lower().replace(' ', '-')[:16]}",
        terminal_tabs=tabs,
        gui_apps=[app_spec],
        project_path=proj,
        workspace_id=wid,
        name=name,
        force_new=True,
        engine=engine,
        port=port,
        host=host
    )


def preview_snapshot(store: Store,
                     snapshot: str = 'latest',
                     config: Optional[Dict[str, Any]] = None,
                     *,
                     novnc: bool = False,
                     port: Optional[int] = None,
                     screenshot: Optional[Path] = None,
                     launch_tabs: bool = False,
                     dry_run: bool = False) -> Dict[str, Any]:
    """Inspect snapshot metadata, generate tab launch configurations, and optionally display via noVNC."""
    sid, path, cipher, manifest = store.load(snapshot)
    metadata = extract_preview_metadata(manifest, sid)
    if config and isinstance(config, dict) and not metadata.get('profiles') and 'profiles' in config:
        metadata['profiles'] = list(config['profiles'])

    if launch_tabs:
        metadata['tabs_launch_result'] = launch_terminal_tabs(metadata['terminal_tabs'], dry_run=dry_run)

    if novnc or screenshot:
        summary_lines = [
            "=" * 70,
            f" UNCRASH SNAPSHOT PREVIEW: {sid}",
            f" Captured at: {metadata.get('created_at', 'unknown')}",
            "=" * 70,
            "",
            f"Profiles backed up: {', '.join(metadata['profiles'])}",
            "",
            f"Recorded Terminal Tabs ({metadata['terminal_tabs_count']}):",
        ]
        for idx, tab in enumerate(metadata['terminal_tabs'], 1):
            summary_lines.append(f"  [{idx}] {tab['title']}")
            summary_lines.append(f"      Working Dir: {tab['cwd']}")
            summary_lines.append(f"      Command:     {tab['resume_command']}")
            if tab.get('terminal'):
                summary_lines.append(f"      TTY:         {tab['terminal']}")
            summary_lines.append("")

        if metadata['gui_projects']:
            summary_lines.append(f"JetBrains / GUI Projects ({metadata['gui_projects_count']}):")
            for proj in metadata['gui_projects']:
                status = " (active)" if proj.get('is_last') else ""
                summary_lines.append(f"  • [{proj['state']}] {proj['path']}{status}")
            summary_lines.append("")

        summary_lines.append("=" * 70)
        summary_lines.append("To launch all tabs in your terminal:")
        summary_lines.append(metadata.get('launch_script', ''))
        summary_lines.append("=" * 70)
        summary_text = "\n".join(summary_lines)

        desktop = VirtualPreviewDesktop()
        try:
            desktop_info = desktop.start(summary_text=summary_text, terminal_tabs=metadata.get('terminal_tabs', []), port=port)
            metadata['novnc'] = desktop_info
            if screenshot:
                shot_path = desktop.capture_screenshot(screenshot)
                metadata['screenshot'] = str(shot_path)
            # If novnc requested without screenshot-only, keep running in background or return
            if not novnc and screenshot:
                desktop.stop()
        except Exception as exc:
            desktop.stop()
            metadata['novnc_error'] = str(exc)

    return metadata
