# Katalog błędów i runbooków diagnostycznych (`uncrash`)

Katalog kodów błędów i procedur diagnostycznych (runbooks) dla `semcod/uncrash` zgodny ze standardem `wellmanifest/logs`.

Każde nieudane przechwycenie demona zapisuje w dzienniku `{"event": "capture-failed", "code": "<KOD>"}`
oraz zdarzenie `error_raised` w godzinowym strumieniu `~/.local/state/uncrash/logs/uncrash-YYYYMMDD-HH.jsonl`.

- Katalog kodów: [`logs-error-catalog.v1.json`](logs-error-catalog.v1.json) (`wellmanifest.logs/adopter-error-catalog/v1`, przestrzeń nazw `UNCRASH`).
- Runbooki (jeden plik na kod, blok `log-error-dsl`):

| Kod | Kategoria | Znaczenie |
|---|---|---|
| [UNCRASH-CAPTURE-BUDGET](runbooks/UNCRASH-CAPTURE-BUDGET.md) | RESOURCE | Snapshot przekracza budżet bajtów (np. zbyt duże historie sesji) |
| [UNCRASH-CAPTURE-FAILED](runbooks/UNCRASH-CAPTURE-FAILED.md) | RUNTIME | Nieklasyfikowany błąd przechwytywania |
| [UNCRASH-LOG-INVALID](runbooks/UNCRASH-LOG-INVALID.md) | CHAIN | Nie można dopisać zdarzenia do łańcucha dziennika |
| [UNCRASH-NATIVE-FAILED](runbooks/UNCRASH-NATIVE-FAILED.md) | DEPENDENCY | Worker Rust nie zbudował się lub przekroczył czas |
| [UNCRASH-SOURCE-CHANGED](runbooks/UNCRASH-SOURCE-CHANGED.md) | CONCURRENCY | Plik zmienił się w trakcie kopiowania |
| [UNCRASH-SOURCE-UNREADABLE](runbooks/UNCRASH-SOURCE-UNREADABLE.md) | SECURITY | Brak uprawnień do danych aplikacji |
| [UNCRASH-SQLITE-BACKUP](runbooks/UNCRASH-SQLITE-BACKUP.md) | STORAGE | Kopia online SQLite nie powiodła się |
| [UNCRASH-STORAGE-FULL](runbooks/UNCRASH-STORAGE-FULL.md) | STORAGE | Brak miejsca na dysku magazynu snapshotów |

Walidacja (zaufany checkout standardu `wellmanifest/logs`):

```bash
python3 standard/logs_check.py error-adoption --root . --catalog <uncrash>/errors/logs-error-catalog.v1.json
```
