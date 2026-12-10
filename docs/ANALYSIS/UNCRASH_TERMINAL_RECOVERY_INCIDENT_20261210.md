---
{
  "schema": "wellmanifest.docs/document/v2",
  "id": "uncrash-terminal-recovery-incident-20261210",
  "kind": "analysis",
  "version": 1,
  "title": "Closed terminal recovery incident (2026-12-10)",
  "status": "implemented",
  "owner": "semcod/uncrash",
  "scope": "repository",
  "updated": "2026-12-10",
  "source_revision": "0126e6edcb91d6e25f0113a5c53cad58e0fcbb16",
  "priority": "P1",
  "evidence": [
    "artifact://ticket-049",
    "artifact://ticket-050",
    "artifact://uncrash-snapshot-20261210T093748465924-ad4797bd9067",
    "artifact://cline-hub-daemon-log-20261210"
  ]
}
---

# Closed terminal recovery incident (2026-12-10)

<!-- docs:section summary -->
## Cel i rezultat

10 grudnia 2026 o 10:02 CET zamknięto okno gnome-terminal z 13 zakładkami agentów (Claude Code, Cline, Antigravity). `uncrash` nie miał żadnego snapshotu: od 1 grudnia każde przechwycenie kończyło się `UNCRASH-CAPTURE-BUDGET` (2662 próby), a usługa była `active`. Sesje odtworzono ręcznie z transkryptów. Przyczyny usunięto w ticketach 049–050.

<!-- docs:section details -->
## Zakres i rozwiązanie

| Ustalenie | Dowód | Naprawa |
| --- | --- | --- |
| `codex-sessions` (15,1 GiB) + `agy-sessions` (15,7 GiB) > `UNCRASH_MAX_BYTES` 16 GiB; odrzucano całe przechwycenie, także `session_hosts` | Pomiar `include_globs`: 31,2 GiB; dysk 96% | #48: `max_age_seconds` na profil (14 dni ≈ 4,6 GiB); `sqlite_backup_files` nigdy nie są pomijane |
| `--launch-tabs` dodawało `-- bash -c` po każdym `--tab`; `--` kończy opcje gnome-terminal, więc otwierała się jedna zakładka | Próba ręczna tą metodą | #48: zakładki bez komendy |
| Snapshot miał 2 z 15 zakładek: natywny Claude to `claude/versions/<wersja>`, Cline nie był dostawcą | Skan `/proc` (Python i Rust) | #49: oba skanery; `--cline-hub-daemon`, `--chrome-native-host` jako `server` |
| Brak profili `~/.claude2/projects` i Cline | Konfiguracja | Nowe profile |

Ręcznie: sesje urwane o 10:02 wskazały czasy transkryptów; każdą zakładkę otwarto osobnym gnome-terminal z `claude --resume`, `cline -i --id` lub `agy --resume`. Dziedziczony `CLAUDE_CONFIG_DIR` dawał „No conversation found”; trzeba go ustawiać per zakładka.

Komunikat Cline „The app running this task disconnected” wystawia `cline --cline-hub-daemon`, gdy klient TUI obsługujący hooki znika na ponad 7 s. Wszystkie takie wpisy w `hub-daemon.log` przypadają na 10:02:23–38, czyli zamknięcie terminala; komunikat zostaje w historii, a zadanie wznawia nowa wiadomość.

`uncrash` odtwarza tylko powłoki w katalogach, nie rozmowy ([granice](../DECISION/UNCRASH_RECOVERY_LIMITS.md)).

<!-- docs:section validation -->
## Weryfikacja

Snapshot po wdrożeniu `ef3ba73` (6,0 GiB, 33 s) ma 15 zakładek, a plan gnome-terminal 15 `--tab` bez `--`. Skanery Python i Rust zgodne na żywym `/proc`. Testy: 564 i 565 zaliczonych, 9 pominiętych. Wdrożone `5ea06db`; `wellman check` bez błędów.

<!-- docs:section risks -->
## Ryzyka i następny krok

Przez 9 dni jedynym sygnałem były wpisy `capture-failed`; `uncrash diagnose` (`UNCRASH-BACKUP-STALE`) wykrywa ten stan, ale nikt go nie uruchamiał. Potrzebny alert na nieudane przechwycenia. Okno 14 dni pomija starsze sesje. Runbooki: [`errors/`](../../errors/README.md). Właściciel: semcod/uncrash. Następny krok: powiązanie rozmowy z zakładką ([diagnostyka](UNCRASH_SESSION_ORIGIN_DIAGNOSTICS.md)).
