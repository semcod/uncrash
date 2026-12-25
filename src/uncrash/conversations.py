"""Bind agent conversations to snapshots and reopen them in terminal tabs.

Provider stores are read only. A conversation ID is placed in a shell command
only after it matches a strict pattern, and every argument is shell-quoted.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shlex
import shutil
import sqlite3
import subprocess
import time
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote

from .store import RecoveryError

PROVIDERS = ('agy', 'claude', 'cline', 'codex', 'opencode')
ID_PATTERN = re.compile(r'[A-Za-z0-9][A-Za-z0-9_-]{5,95}')
DURATION = re.compile(r'(\d+)([mhd])')
OPEN_AS = ('tab', 'window', 'project')
# Providers whose TUIs share one SQLite file: concurrent cold starts collide on
# its write lock ("database is locked"), so their launches are spaced further.
SHARED_STORE_DELAY = {'opencode': 4.0, 'agy': 2.0}
DEFAULT_DELAY = 0.7
EARLY_EXIT_SECONDS = 10
RETRY_DELAY_SECONDS = 5
META_LIMIT = 4 * 1024**2
HISTORY_TAIL = 16 * 1024**2


@dataclass
class Conversation:
    provider: str
    id: str
    cwd: str
    last_activity: float
    binding: str = 'activity'
    title: str | None = None
    config_dir: str | None = None
    fingerprint: str | None = None
    started: float | None = None

    def to_dict(self):
        data = asdict(self)
        for key in ('last_activity', 'started'):
            if data[key] is not None:
                data[key] = datetime.fromtimestamp(data[key], timezone.utc).isoformat()
        data['resume_command'] = resume_command(self)
        return data


def parse_duration(text):
    match = DURATION.fullmatch(str(text).strip())
    if not match:
        raise RecoveryError('Duration must look like 30m, 2h or 3d')
    return int(match[1]) * {'m': 60, 'h': 3600, 'd': 86400}[match[2]]


def _read_json(path, limit=META_LIMIT):
    with open(path, 'rb') as stream:
        raw = stream.read(limit + 1)
    if len(raw) > limit:
        raise ValueError('metadata too large')
    return json.loads(raw)


def _timestamp(value):
    if value in (None, ''):
        return None
    if isinstance(value, (int, float)):
        return value / 1000 if value > 10**11 else float(value)
    try:
        return datetime.fromisoformat(str(value).replace('Z', '+00:00')).timestamp()
    except ValueError:
        return None


def claude_config_dirs(home):
    """~/.claude plus alternate CLAUDE_CONFIG_DIR homes such as ~/.claude2."""
    home = Path(home)
    found = [home / '.claude'] if (home / '.claude').is_dir() else []
    for path in sorted(home.glob('.claude?*')):
        if path.is_dir() and not path.is_symlink() and (path / 'projects').is_dir() and path not in found:
            found.append(path)
    return found


def _in_window(activity, started, since, until):
    """Active at or after ``since`` and already existing at ``until``."""
    return activity >= since and (started is None or started <= until)


def _claude_head(path):
    """Working directory and first timestamp from the start of a transcript."""
    cwd = started = None
    with open(path, 'rb') as stream:
        for _ in range(200):
            line = stream.readline(1024**2)
            if not line:
                break
            try:
                record = json.loads(line)
            except ValueError:
                continue
            if not isinstance(record, dict):
                continue
            started = started or _timestamp(record.get('timestamp'))
            cwd = cwd or (record['cwd'] if isinstance(record.get('cwd'), str) else None)
            if cwd and started:
                break
    return cwd, started


def claude_conversations(home, since, until):
    for config in claude_config_dirs(home):
        for path in (config / 'projects').glob('*/*.jsonl'):
            try:
                mtime = path.stat().st_mtime
                if mtime < since or path.stem.startswith('agent-'):
                    continue
                cwd, started = _claude_head(path)
            except OSError:
                continue
            if cwd and _in_window(mtime, started, since, until):
                yield Conversation('claude', path.stem, cwd, mtime, config_dir=str(config), started=started)


def claude_pid_binding(home, pid, start_ticks):
    """Exact: Claude Code records its own PID, process start and session ID."""
    for config in claude_config_dirs(home):
        try:
            data = _read_json(config / 'sessions' / f'{int(pid)}.json', 1024**2)
        except (OSError, ValueError, TypeError):
            continue
        if str(data.get('procStart')) == str(start_ticks) and isinstance(data.get('sessionId'), str):
            return data['sessionId'], str(config), data.get('cwd')
    return None


def _cline_fingerprint(path):
    """Hash of the first messages: a session resumed after a hub restart keeps them."""
    try:
        with open(path, 'rb') as stream:
            head = stream.read(65536)
    except OSError:
        return None
    index = head.find(b'"messages"')
    return hashlib.sha256(head[index:index + 2048]).hexdigest()[:16] if index >= 0 else None


def _cline_db_sessions(home):
    """The hub's own session index: it keeps ``ended_at`` current, including
    for sessions resumed by a later hub whose PID it does not rewrite."""
    database = Path(home) / '.cline/data/db/sessions.db'
    if not database.is_file():
        return None
    try:
        connection = sqlite3.connect('file:' + quote(str(database), safe='/') + '?mode=ro', uri=True, timeout=2)
        try:
            connection.row_factory = sqlite3.Row
            rows = connection.execute(
                'SELECT session_id, pid, started_at, ended_at, updated_at, cwd, messages_path, metadata_json '
                'FROM sessions WHERE is_subagent = 0 AND interactive = 1').fetchall()
        finally:
            connection.close()
    except sqlite3.Error:
        return None
    found = []
    for row in rows:
        try:
            metadata = json.loads(row['metadata_json'] or '{}')
        except ValueError:
            metadata = {}
        meta = {'session_id': row['session_id'], 'pid': row['pid'], 'cwd': row['cwd'],
                'started_at': row['started_at'], 'ended_at': row['ended_at'],
                'metadata': metadata if isinstance(metadata, dict) else {}}
        messages = Path(row['messages_path']) if row['messages_path'] else (
            Path(home) / '.cline/data/sessions' / row['session_id'] / f"{row['session_id']}.messages.json")
        found.append((meta, _timestamp(row['updated_at']) or 0.0, messages))
    return found


def cline_sessions(home):
    indexed = _cline_db_sessions(home)
    if indexed is not None:
        yield from (item for item in indexed if item[0].get('cwd'))
        return
    root = Path(home) / '.cline/data/sessions'
    if not root.is_dir():
        return
    for directory in root.iterdir():
        sid = directory.name
        try:
            meta = _read_json(directory / f'{sid}.json')
            activity = max(p.stat().st_mtime for p in directory.iterdir() if p.is_file())
        except (OSError, ValueError):
            continue
        if not isinstance(meta, dict) or meta.get('interactive') is False or not meta.get('cwd'):
            continue
        yield meta, activity, directory / f'{sid}.messages.json'


def _cline(meta, activity, messages, binding):
    title = (meta.get('metadata') or {}).get('title') if isinstance(meta.get('metadata'), dict) else None
    return Conversation('cline', str(meta.get('session_id') or ''), meta['cwd'], activity, binding,
                        title=title, fingerprint=_cline_fingerprint(messages),
                        started=_timestamp(meta.get('started_at')))


def cline_conversations(home, since, until):
    for meta, activity, messages in cline_sessions(home):
        if _in_window(activity, _timestamp(meta.get('started_at')), since, until):
            yield _cline(meta, activity, messages, 'activity')


def cline_live(home, observed):
    """Sessions open at the observation time while a Cline hub was running."""
    for meta, activity, messages in cline_sessions(home):
        started, ended = _timestamp(meta.get('started_at')), _timestamp(meta.get('ended_at'))
        if started and started <= observed and (ended is None or ended >= observed):
            yield _cline(meta, activity, messages, 'live')


def codex_conversations(home, since, until):
    root = Path(home) / '.codex/sessions'
    for path in root.rglob('rollout-*.jsonl') if root.is_dir() else ():
        try:
            mtime = path.stat().st_mtime
            if mtime < since:
                continue
            with open(path, 'rb') as stream:
                first = json.loads(stream.readline(1024**2))
        except (OSError, ValueError):
            continue
        payload = first.get('payload') if isinstance(first, dict) else None
        if not (isinstance(payload, dict) and payload.get('id') and payload.get('cwd')):
            continue
        started = _timestamp(payload.get('timestamp') or first.get('timestamp'))
        if _in_window(mtime, started, since, until):
            yield Conversation('codex', payload['id'], payload['cwd'], mtime, started=started)


def opencode_conversations(home, since, until):
    database = Path(home) / '.local/share/opencode/opencode.db'
    if not database.is_file():
        return
    try:
        connection = sqlite3.connect('file:' + quote(str(database), safe='/') + '?mode=ro', uri=True, timeout=2)
        try:
            rows = connection.execute(
                'SELECT id, directory, title, time_updated, time_created FROM session WHERE parent_id IS NULL '
                'AND time_archived IS NULL AND time_updated >= ? AND time_created <= ?',
                (int(since * 1000), int(until * 1000))).fetchall()
        finally:
            connection.close()
    except sqlite3.Error:
        return
    for sid, directory, title, updated, created in rows:
        if sid and directory:
            yield Conversation('opencode', sid, directory, updated / 1000, title=title, started=created / 1000)


AGY_ROOT = '.gemini/antigravity-cli'
AGY_LOCK = re.compile(r'([0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12})\.lock')


def agy_history(home):
    """Interactive prompts by conversation: first and last prompt time and the
    last workspace. One-shot ``agy --print`` runs are not in this file."""
    found = {}
    try:
        with open(Path(home) / AGY_ROOT / 'history.jsonl', 'rb') as stream:
            size = stream.seek(0, os.SEEK_END)
            stream.seek(max(0, size - HISTORY_TAIL))
            if size > HISTORY_TAIL:
                stream.readline()
            lines = stream.read(HISTORY_TAIL).splitlines()
    except OSError:
        return found
    for line in lines:
        try:
            record = json.loads(line)
        except ValueError:
            continue
        if not isinstance(record, dict):
            continue
        sid, cwd, when = record.get('conversationId'), record.get('workspace'), _timestamp(record.get('timestamp'))
        if isinstance(sid, str) and sid and isinstance(cwd, str) and cwd and when:
            started, last, _ = found.get(sid, (when, when, cwd))
            found[sid] = (min(started, when), max(last, when), cwd)
    return found


def _agy_summaries(home, ids):
    """Title and last change, which moves on while a long answer is running."""
    database = Path(home) / AGY_ROOT / 'conversation_summaries.db'
    if not ids or not database.is_file():
        return {}
    ids, rows = list(ids), []
    try:
        connection = sqlite3.connect('file:' + quote(str(database), safe='/') + '?mode=ro', uri=True, timeout=2)
        try:
            for index in range(0, len(ids), 500):
                part = ids[index:index + 500]
                rows += connection.execute(
                    'SELECT conversation_id, title, last_modified_time FROM conversation_summaries '
                    f"WHERE conversation_id IN ({','.join('?' * len(part))})", part).fetchall()
        finally:
            connection.close()
    except sqlite3.Error:
        return {}
    return {sid: (title or None, _timestamp(changed)) for sid, title, changed in rows}


def agy_conversations(home, since, until):
    history = agy_history(home)
    summaries = _agy_summaries(home, history)
    for sid, (started, last, cwd) in history.items():
        name, changed = summaries.get(sid, (None, None))
        activity = max(last, changed or last)
        if _in_window(activity, started, since, until):
            yield Conversation('agy', sid, cwd, activity, title=name, started=started)


def agy_pid_binding(home, pid, start_ticks, proc_root=Path('/proc'), history=None):
    """Exact: a running agy keeps the presence lock of its conversation open.
    Several locks count only when one of them has interactive prompts."""
    base = Path(proc_root) / str(int(pid))
    presence = str(Path(home) / AGY_ROOT / 'presence')
    held = set()
    try:
        for link in (base / 'fd').iterdir():
            try:
                target = os.readlink(link)
            except OSError:
                continue
            folder, _, name = target.rpartition('/')
            match = AGY_LOCK.fullmatch(name)
            if match and folder == presence:
                held.add(match[1])
        # Checked after reading: a reused PID must not lend its files.
        if (base / 'stat').read_text().rsplit(')', 1)[1].split()[19] != str(start_ticks):
            return None
    except (OSError, ValueError, IndexError):
        return None
    if len(held) > 1:
        held &= set(agy_history(home) if history is None else history)
    return held.pop() if len(held) == 1 else None


READERS = {'agy': agy_conversations, 'claude': claude_conversations, 'cline': cline_conversations,
           'codex': codex_conversations, 'opencode': opencode_conversations}


RESUME_FLAGS = {'agy': (b'--conversation', b'--resume', b'-r'), 'claude': (b'--resume', b'-r'), 'cline': (b'--id',), 'opencode': (b'-s', b'--session'),
                'codex': (b'resume',)}


def argv_binding(provider, pid, start_ticks, proc_root=Path('/proc')):
    """The conversation a resumed TUI names on its own command line. Only the
    validated value after a resume flag is kept, never any other argument."""
    base = Path(proc_root) / str(int(pid))
    try:
        stat = (base / 'stat').read_text()
        if stat.rsplit(')', 1)[1].split()[19] != str(start_ticks):
            return None
        args = (base / 'cmdline').read_bytes().split(b'\0')
    except (OSError, ValueError, IndexError, TypeError):
        return None
    for flag, value in zip(args, args[1:]):
        if flag in RESUME_FLAGS.get(provider, ()):
            text = value.decode(errors='replace')
            if ID_PATTERN.fullmatch(text):
                return text
    return None


def bind_session_hosts(hosts, home=None, proc_root=Path('/proc')):
    """Attach exact conversation IDs to a session_hosts observation.

    Claude clients bind through their own PID file fenced by the process start,
    agy clients through the presence lock they hold open.
    Cline sessions bind to the observed hub; a client is attached only when it
    is the single client in the session's directory. Every live conversation is
    listed under ``conversations``, attached to a tab or not."""
    home = Path(home or Path.home())
    rows = [r for r in hosts.get('processes', []) if isinstance(r, dict)]
    observed = _timestamp(hosts.get('observed_at')) or time.time()
    live = []
    for row in rows:
        if row.get('provider') == 'claude' and row.get('role') == 'client':
            bound = claude_pid_binding(home, row.get('pid'), row.get('start_ticks'))
            if bound:
                row['conversation_id'], config, _ = bound
                row['conversation_binding'] = 'exact-pid-file'
                live.append(Conversation('claude', bound[0], row.get('cwd') or bound[2] or str(home),
                                         observed, 'exact', config_dir=config))
        elif row.get('provider') == 'agy' and row.get('role') == 'client':
            sid = agy_pid_binding(home, row.get('pid', 0), row.get('start_ticks'), proc_root)
            if sid:
                row['conversation_id'], row['conversation_binding'] = sid, 'exact-presence-lock'
                live.append(Conversation('agy', sid, row.get('cwd') or str(home), observed, 'exact'))
    hub = any(r.get('provider') == 'cline' and r.get('role') == 'server' for r in rows)
    sessions = list(cline_live(home, observed)) if hub else []
    clients = [r for r in rows if r.get('provider') == 'cline' and r.get('role') == 'client']
    for row in clients:
        here = [s for s in sessions if s.cwd == row.get('cwd')]
        same_dir = [c for c in clients if c.get('cwd') == row.get('cwd')]
        if len(here) == 1 and len(same_dir) == 1:
            row['conversation_id'], row['conversation_binding'] = here[0].id, 'hub-session-cwd'
        elif here:
            row['conversation_binding'] = 'ambiguous'
    live.extend(sessions)
    known = {c.id for c in live}
    for row in rows:
        if row.get('role') != 'client' or row.get('conversation_id') or row.get('provider') not in PROVIDERS:
            continue
        named = argv_binding(row['provider'], row.get('pid', 0), row.get('start_ticks'), proc_root)
        if named:
            row['conversation_id'], row['conversation_binding'] = named, 'exact-argv'
            if named not in known:
                known.add(named)
                live.append(Conversation(row['provider'], named, row.get('cwd') or str(home), observed, 'exact'))
    hosts['conversations'] = [c.to_dict() for c in live if ID_PATTERN.fullmatch(c.id)]
    return hosts


def _from_record(record):
    try:
        conv = Conversation(record['provider'], record['id'], record['cwd'],
                            _timestamp(record.get('last_activity')) or 0.0, record.get('binding', 'exact'),
                            record.get('title'), record.get('config_dir'), record.get('fingerprint'),
                            _timestamp(record.get('started')))
    except (KeyError, TypeError):
        return None
    return conv if conv.provider in PROVIDERS else None


def snapshot_live(manifest, home):
    """Conversations live when a snapshot was taken, also for older snapshots
    taken before capture-time binding existed."""
    hosts = manifest.get('session_hosts') if isinstance(manifest, dict) else None
    if not isinstance(hosts, dict):
        return []
    found = [c for c in map(_from_record, hosts.get('conversations') or []) if c]
    if not hosts.get('conversations'):
        rows = [r for r in hosts.get('processes', []) if isinstance(r, dict)]
        if any(r.get('provider') == 'cline' and r.get('role') == 'server' for r in rows):
            found.extend(cline_live(home, _timestamp(hosts.get('observed_at')) or 0))
    return found


INFERENCE_LOOKBACK = 14 * 86400


def infer_unbound_clients(manifest, home, wanted, chosen):
    """For interactive client rows that carry no binding (older snapshots, idle
    Codex/OpenCode TUIs), pick the most recently active conversations of that
    provider in the same directory that existed when the snapshot was taken."""
    hosts = manifest.get('session_hosts') or {}
    observed = _timestamp(hosts.get('observed_at')) or time.time()
    need = {}
    for row in hosts.get('processes', []):
        if (isinstance(row, dict) and row.get('role') == 'client' and row.get('provider') in wanted
                and row.get('terminal') and not row.get('conversation_id') and row.get('cwd')):
            key = (row['provider'], row['cwd'])
            need[key] = need.get(key, 0) + 1
    taken = {(c.provider, c.cwd) for c in chosen}
    inferred = []
    for provider in sorted({p for p, _ in need}):
        pool = _dedupe(READERS[provider](home, observed - INFERENCE_LOOKBACK, observed))
        for (prov, cwd), count in need.items():
            if prov != provider:
                continue
            already = sum(1 for c in chosen if (c.provider, c.cwd) == (prov, cwd))
            missing = count - already if (prov, cwd) in taken else count
            for conv in sorted((c for c in pool if c.cwd == cwd), key=lambda c: -c.last_activity)[:max(0, missing)]:
                conv.binding = 'inferred'
                inferred.append(conv)
    return inferred


def unrestored_clients(manifest, wanted, chosen):
    """Interactive clients seen in the snapshot that no conversation covers, so
    a plan never looks complete when a tool was left out."""
    bound = {(c.provider, c.id) for c in chosen}
    spare, missing = {}, {}
    for conv in chosen:
        key = (conv.provider, conv.cwd)
        spare[key] = spare.get(key, 0) + 1
    rows = [r for r in (manifest.get('session_hosts') or {}).get('processes', [])
            if isinstance(r, dict) and r.get('role') == 'client' and r.get('terminal') and r.get('provider')
            and (r['provider'] in wanted or r['provider'] not in PROVIDERS)]
    # Clients with a known conversation first: they use up their own entry.
    for row in sorted(rows, key=lambda r: not r.get('conversation_id')):
        key = (row['provider'], row.get('cwd') or '')
        if row.get('conversation_id'):
            covered = (row['provider'], row['conversation_id']) in bound
        else:
            covered = spare.get(key, 0) > 0
        if covered:
            spare[key] = spare.get(key, 0) - 1
        else:
            missing[key] = missing.get(key, 0) + 1
    return [{'provider': p, 'cwd': cwd, 'count': n} for (p, cwd), n in sorted(missing.items())]


def current_boot(proc_root=Path('/proc')):
    boot_id = (Path(proc_root) / 'sys/kernel/random/boot_id').read_text().strip()
    for line in (Path(proc_root) / 'stat').read_text().splitlines():
        if line.startswith('btime '):
            return boot_id, float(line.split()[1])
    raise RecoveryError('Boot time is unavailable')


def pre_restart_snapshot(store, boot_id):
    """The newest snapshot recorded during an earlier boot."""
    for sid in reversed(store.list()):
        try:
            _, _, _, manifest = store.load(sid)
        except (RecoveryError, OSError, ValueError):
            continue
        hosts = manifest.get('session_hosts') or {}
        if hosts.get('boot_id') and hosts.get('boot_id') != boot_id:
            return manifest
    raise RecoveryError('No snapshot from an earlier boot records session hosts')


def open_conversation_ids(home, proc_root=Path('/proc')):
    """IDs already open now: any own process naming them, Claude PID files of
    running processes, presence locks held by agy, and Cline sessions whose hub
    is still running."""
    found, alive, hub = set(), set(), False
    history = None
    for path in Path(proc_root).iterdir():
        if not path.name.isdecimal():
            continue
        try:
            if path.stat().st_uid != os.getuid():
                continue
            args = (path / 'cmdline').read_bytes()
        except OSError:
            continue
        alive.add(int(path.name))
        hub = hub or b'\0--cline-hub-daemon' in args
        found.update(m.decode() for m in re.findall(rb'[A-Za-z0-9_-]{6,96}', args))
        if args.split(b'\0', 1)[0].rpartition(b'/')[2] == b'agy':
            try:
                start = (path / 'stat').read_text().rsplit(')', 1)[1].split()[19]
            except (OSError, IndexError):
                continue
            history = agy_history(home) if history is None else history
            held = agy_pid_binding(home, path.name, start, proc_root, history)
            if held:
                found.add(held)
    for config in claude_config_dirs(home):
        for path in (config / 'sessions').glob('*.json'):
            try:
                data = _read_json(path, 1024**2)
            except (OSError, ValueError):
                continue
            if data.get('pid') in alive and isinstance(data.get('sessionId'), str):
                found.add(data['sessionId'])
    if hub:
        for meta, _, _ in cline_sessions(home):
            if not meta.get('ended_at'):
                found.add(str(meta.get('session_id')))
    return found


def _dedupe(conversations):
    """One entry per conversation; a resumed Cline session supersedes its parent."""
    best = {}
    for conv in conversations:
        key = (conv.provider, conv.cwd, conv.fingerprint) if conv.fingerprint else (conv.provider, conv.id)
        current = best.get(key)
        rank = (conv.binding != 'activity', conv.last_activity)
        if current is None or rank > (current.binding != 'activity', current.last_activity):
            best[key] = conv
    unique = {}
    for conv in best.values():
        unique.setdefault((conv.provider, conv.id), conv)
    return sorted(unique.values(), key=lambda c: (c.provider, c.cwd, -c.last_activity))


def select_conversations(store, *, providers=('all',), last='restart', snapshot=None, grace='15m',
                         include_open=False, limit=40, home=None, proc_root=Path('/proc'), now=None):
    home = Path(home or Path.home())
    wanted = PROVIDERS if 'all' in providers else tuple(providers)
    unknown = sorted(set(wanted) - set(PROVIDERS))
    if unknown:
        raise RecoveryError('Unknown provider: ' + ', '.join(unknown))
    now = now or time.time()
    found, basis, manifest = [], {'last': last}, None
    if last == 'restart' or snapshot:
        if snapshot:
            _, _, _, manifest = store.load(snapshot)
            until = now
        else:
            boot_id, until = current_boot(proc_root)
            manifest = pre_restart_snapshot(store, boot_id)
        observed = _timestamp((manifest.get('session_hosts') or {}).get('observed_at')) or until
        since = observed - parse_duration(grace)
        found.extend(snapshot_live(manifest, home))
        for provider in wanted:
            found.extend(READERS[provider](home, since, until))
        found.extend(infer_unbound_clients(manifest, home, wanted, _dedupe(found)))
        basis.update(snapshot=manifest.get('id'), observed_at=manifest.get('session_hosts', {}).get('observed_at'))
    else:
        since, until = now - parse_duration(last), now
        for provider in wanted:
            found.extend(READERS[provider](home, since, until))
    basis.update(since=datetime.fromtimestamp(since, timezone.utc).isoformat(),
                 until=datetime.fromtimestamp(until, timezone.utc).isoformat())
    chosen = [c for c in _dedupe(found) if c.provider in wanted and ID_PATTERN.fullmatch(c.id)
              and Path(c.cwd).is_absolute()]
    unrestored = unrestored_clients(manifest, wanted, chosen) if manifest else []
    skipped_open = []
    if not include_open:
        opened = open_conversation_ids(home, proc_root)
        skipped_open = [c.id for c in chosen if c.id in opened]
        chosen = [c for c in chosen if c.id not in opened]
    return {'schema': 'uncrash.conversation-plan/v1', 'basis': basis, 'providers': list(wanted),
            'conversations': chosen[:limit], 'truncated': max(0, len(chosen) - limit),
            'skipped_open': skipped_open, 'unrestored': unrestored}


def resume_command(conv):
    if not ID_PATTERN.fullmatch(conv.id):
        raise RecoveryError('Conversation ID failed validation')
    sid = shlex.quote(conv.id)
    if conv.provider == 'claude':
        prefix = ''
        if conv.config_dir and Path(conv.config_dir) != Path.home() / '.claude':
            prefix = 'CLAUDE_CONFIG_DIR=' + shlex.quote(conv.config_dir) + ' '
        return f'{prefix}claude --resume {sid}'
    return {'agy': f'agy --conversation {sid}', 'cline': f'cline -i --id {sid}', 'codex': f'codex resume {sid}',
            'opencode': f'opencode -s {sid}'}[conv.provider]


def tab_script(conv):
    """Run the resume command; retry once only when it exits early with an
    error (a transient lock), never after a session the user worked in."""
    command = resume_command(conv)
    return (f'cd {shlex.quote(conv.cwd)} || exit 1; start=$SECONDS; {command}; rc=$?; '
            f'if [ $rc -ne 0 ] && [ $((SECONDS-start)) -lt {EARLY_EXIT_SECONDS} ]; then '
            f'echo "uncrash: {conv.provider} exited early ($rc); retrying once in {RETRY_DELAY_SECONDS}s"; '
            f'sleep {RETRY_DELAY_SECONDS}; {command}; fi; exec bash')


def title(conv):
    label = (conv.title or Path(conv.cwd).name or conv.cwd).strip().replace('\n', ' ')
    return f'{conv.provider}: {label[:40]}'


def launch_plan(conversations, open_as='tab'):
    if open_as not in OPEN_AS:
        raise RecoveryError('--open-as must be tab, window or project')
    commands, groups = [], set()
    for conv in conversations:
        group = {'tab': 'all', 'window': (conv.provider, conv.id), 'project': conv.cwd}[open_as]
        mode = '--tab' if group in groups else '--window'
        groups.add(group)
        commands.append({'provider': conv.provider, 'id': conv.id, 'cwd': conv.cwd,
                         'argv': ['gnome-terminal', mode, f'--title={title(conv)}',
                                  f'--working-directory={conv.cwd}', '--', 'bash', '-ic', tab_script(conv)]})
    return commands


def launch(conversations, open_as='tab', *, dry_run=False, popen=subprocess.Popen, sleep=time.sleep):
    commands = launch_plan(conversations, open_as)
    if dry_run or not commands:
        return {'status': 'planned' if commands else 'empty', 'dry_run': dry_run, 'commands': commands}
    if not shutil.which('gnome-terminal'):
        raise RecoveryError('gnome-terminal not found; use --dry-run and run the planned commands')
    # Launch one by one: a '--tab' opens in the window created just before it.
    launched, started = [], set()
    for item in commands:
        if launched:
            shared = item['provider'] in started and item['provider'] in SHARED_STORE_DELAY
            sleep(SHARED_STORE_DELAY[item['provider']] if shared else DEFAULT_DELAY)
        popen(item['argv'], start_new_session=True, stdin=subprocess.DEVNULL,
              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        launched.append(item)
        started.add(item['provider'])
    return {'status': 'launched', 'dry_run': False, 'commands': launched}
