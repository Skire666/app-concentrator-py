# AGENTS.md — Concentrator

Operating manual for coding agents (Claude Code, Codex, …) and humans working on this repository.
Everything in this repository is **English**: code, comments, docstrings, docs, commit messages, log
messages. The only French content is the UI catalog `assets/i18n/fr.json`.

## 1. Project

Concentrator is a local, single-user, single-window desktop application for **Windows 11**, written in
**Python 3.14** with **PySide6 (>= 6.11)**. It combines a countdown **timer** with alarms, timer
**favorites**, an **hourly chime** and a full **TODO list manager**. The focus queue of release 1.0.0 was
removed (ADR-046); the timer, favorites and hourly chime have their own Clock page (ADR-047). The **Lock**
page blocks distracting sites through the Windows hosts file (ADR-048).

- No network, no console window, no command-line options, one instance only. Concentrator never runs
  elevated: each change of the hosts file starts the small hosts helper with one UAC request (ADR-048).
- User data: one TOML file chosen by the user at first launch (default proposed).
- Qt-only UI state (geometry, splitters, column widths, sorts): QSettings `.ini`.
- Application constants: shipped `concentrator.ini` (editable without redeploying).
- UI languages: English and French, switchable live from the status bar.

```
┌────────┬───────────────────────────────────────────────────────────────────┐
│ Module │ Menu A "Focus" (default page): TODO manager on the whole width    │
│ bar    │ list tabs · toolbar · quick add · filters · table · details       │
│ 100 px │ "Lock" page: state · free time · sites · hosts file · top sites   │
│ full   │ "Clock" page: timer · favorites · options in a centered column    │
│ height │ Menu B "Journal" and Menu C "Settings" take the same place        │
│        ├───────────────────────────────────────────────────────────────────┤
│        │ Status bar (1 line): last save state · language button FRA/ENG    │
└────────┴───────────────────────────────────────────────────────────────────┘
```

Specifications are split into phases in `docs/specs/`. Decisions and their rationale are in
`docs/decisions.md`. When this file and a phase spec disagree, the phase spec wins for that phase and
this file must be updated in the same change.

## 2. Non-negotiable rules

1. Respect the dependency map (§4). `furryp check concentrator` enforces it. Never weaken
   `furryp.json`, `pyproject.toml` lint/type settings or coverage thresholds to make a gate pass.
2. No Qt (`PySide6`, `shiboken6`) in `domain/`, `application/`, `presentation/`.
3. Backend operations never return a bare entity and never raise for expected failures. They return
   `DataResult[T]` or `ValidationResult` carrying `ErrorCodeEnum` codes. No error strings.
4. No silent exception. Catch the narrowest type, log the technical detail, convert to an error code.
   `except Exception` is allowed in exactly two places: the global exception hooks and `EventBus`
   dispatch (handler isolation). Both log with the traceback and forward the error to the shared
   `ErrorReporterPort`, so the user sees the error dialog (ADR-021).
5. Every enum subclasses `BaseIntEnum` (an `IntEnum`), is named `*Enum`, lives in `*_enum.py`, and
   defines `UNKNOWN = -1` and `UNSET = 0`.
6. Business rules live in domain `*Rules` classes that return a `ValidationResult`.
7. Entities have `id`, `created_at`, `updated_at` (timezone-aware UTC). A group of entities is always
   wrapped in its dedicated `*Collection` class.
8. Widgets are dumb: they render a snapshot and emit signals. No business logic and no service calls
   in `ui/`.
9. One render entry point: `RenderCoordinator.request(...)`. Never call `render_snapshot()` directly.
10. Every user action goes through `ActionGate` (>= 100 ms cooldown, control disabled while busy,
    INFO log when the operation takes > 200 ms).
11. Use cases are synchronous and in-memory. Every user-data disk write goes through the single
    writer thread.
12. No hard-coded tunables: read them from `AppConfig` (loaded from `concentrator.ini`). No
    user-visible literal strings: use i18n keys.
13. No `print()`. Use `logging.getLogger(__name__)`.
14. All gates green before every commit (§14). No `# ruff: ignore[...]`, `# type: ignore` or
    `# pyright: ignore` without a rule and a one-line justification (ruff >= 0.17 rejects `# noqa`).
15. Work phase by phase. Never implement a later phase's feature. Stop at the phase review gate.

## 3. Repository layout

```
app-concentrator-py/
├── AGENTS.md  CLAUDE.md  CONTRIBUTING.md  README.md  USAGE.md  LICENSE
├── pyproject.toml  uv.lock  furryp.json  .python-version  .gitignore
├── .vscode/                     settings.json, extensions.json, launch.json
├── assets/
│   ├── config/concentrator.ini  application constants (copied next to the exe at build)
│   ├── i18n/en.json  fr.json    flat UI catalogs (plain JSON, no compiled files)
│   ├── icons/                   concentrator.ico, module icons (.svg/.png)
│   └── sounds/                  built-in alarm and chime .mp3 files (CC0, owned, or a license the
│                                owner confirmed; SOURCES.md names them, ADR-038)
├── concentrator/                source package (see §4)
├── tests/                       unit/, integration/, ui/, architecture/, fakes/, data/
├── scripts/                     check.py, coverage_gate.py, build.py, clean.py, bench_storage.py,
│                                bench_app.py
└── docs/                        decisions.md, specs/phase-*.md
```

Source package:

```
concentrator/
├── __main__.py           entry point: calls bootstrap.app.main()
├── domain/
│   ├── common/           BaseIntEnum, SeverityEnum, ErrorCodeEnum, ValidationIssue,
│   │                     ValidationResult, DataResult, ids, MultilineText, Identified protocol
│   ├── timer/            TimerConfig, TimerSession, TimerPreset(+Collection), HourlyChime, *Rules
│   ├── todo/             TaskList, Task, TaskEvent, Recurrence, LinkTarget, collections, *Rules
│   ├── settings/         UserSettings, LanguageEnum, UserSettingsRules
│   └── site_lock/        SiteLock, HostName, BlockedSites, FreeTimeLedger, UnlockChallenge, SiteLockRules
├── application/
│   ├── ports/            Protocols implemented by infrastructure (readers, writers, clock, ...)
│   ├── common/           EventBus, events, AppConfig (plain frozen dataclasses)
│   ├── storage/          load/recover/save coordination (SaveCoordinator, StartupCommands,
│   │                     ExternalChangeCommands, startup plan, storage events)
│   └── timer/ todo/ settings/ journal/ site_lock/   *_commands.py (writes), *_queries.py (reads),
│                         runtime engines (TimerEngine, ChimeService, SiteLockEngine)
├── infrastructure/
│   ├── persistence/      TOML codec, pydantic schemas, mappers, atomic writer, writer thread,
│   │                     in-memory UserDataStore, readers/writers
│   ├── config/           concentrator.ini loader -> AppConfig
│   ├── i18n/             JSON catalog loader, Translator
│   ├── logging/          setup, ring buffer handler, exception hooks
│   ├── system/           SystemClock, Uuid7IdGenerator, AppPaths, Windows shell helpers (ctypes)
│   ├── audio/            MiniaudioSoundPlayer (MP3 playback on miniaudio, ADR-045)
│   ├── hosts/            hosts file block (bytes), safe rewriting, request files of the elevated
│   │                     helper, ElevatedHostsFile (ADR-048)
│   ├── browser/          ChromeHistoryReader (sqlite3 on a copy of the history)
│   └── qt/               Qt-backed driven adapters: attention, single instance, scheduler,
│                         main-thread dispatcher, link opener, QSettings stores, Qt log bridge
├── presentation/         Qt-free view logic
│   ├── ports/            Protocols implemented by ui (DialogPort, ...)
│   ├── common/           RenderCoordinator, ActionGate, ActionIdEnum, RenderSectionEnum,
│   │                     FormState, ButtonSnapshot, formatters
│   └── shell/ storage/ timer/ todo/ journal/ settings/ site_lock/   *_presenter.py, *_snapshot.py
├── ui/                   Qt widgets only
│   ├── windows/          MainWindow, pages and dialogs: compose panels, wire signals
│   ├── panels/           compose widgets, expose signals, render_snapshot(snapshot)
│   ├── widgets/          small reusable controls, SnapshotTableModel
│   └── support/          styles, icons, Qt helpers, QtDialogService (implements DialogPort)
├── bootstrap/            composition root: startup sequence, wiring, shutdown
└── hosts_helper/         entry point of ConcentratorHostsHelper.exe, the only code run elevated (ADR-048)
```

## 4. Architecture

Hexagonal (ports and adapters). Dependencies point inward: `ui -> presentation -> application -> domain`,
and `infrastructure -> application -> domain`. `bootstrap` wires everything.

### 4.1 Layers and responsibilities

| Layer | Responsibility | Rules |
|---|---|---|
| `domain` | Entities, value objects, enums, `*Rules`, `*Collection`, results, error codes | Pure stdlib. Deterministic: time and ids are passed in. No I/O, no logging. |
| `application` | Use cases (`*Commands`, `*Queries`), ports, events, runtime engines (timer, chime), save coordination | Depends on domain and its own ports only. Synchronous. |
| `infrastructure` | Driven adapters: TOML persistence, ini config, i18n, logging, clock, ids, Qt-backed system services | Implements `application.ports`. Converts exceptions to error codes. |
| `presentation` | Presenters, snapshots, forms, render coordination, action gating, formatting | Qt-free, fully unit-testable. Builds translated, display-ready snapshots. |
| `ui` | Qt widgets in three tiers: window, panel, widget | Renders snapshots, emits signals. Implements `presentation.ports`. |
| `bootstrap` | Composition root, startup and shutdown sequences | The only place that instantiates adapters and knows every layer. |

### 4.2 Dependency map

| Importing layer | May import from | Must NEVER import from |
|---|---|---|
| `domain` | stdlib, `domain` | `application`, `infrastructure`, `presentation`, `ui`, `bootstrap`, `PySide6`, `shiboken6`, `pydantic`, `tomllib` |
| `application` | stdlib, `domain`, `application` | `infrastructure`, `presentation`, `ui`, `bootstrap`, `PySide6`, `shiboken6`, `pydantic`, `tomllib` |
| `presentation` | stdlib, `domain`, `application` | `infrastructure`, `ui`, `bootstrap`, `PySide6`, `shiboken6`, `pydantic`, `tomllib` |
| `infrastructure` (except `qt`) | stdlib, `domain`, `application`, `pydantic` (persistence, config), `tomllib` (persistence only), `miniaudio` (`infrastructure.audio` only), `sqlite3` (Chrome history reader only), `winreg` (hosts path only) | `presentation`, `ui`, `bootstrap`, `PySide6`, `shiboken6` |
| `infrastructure.qt` | stdlib, `domain`, `application`, `PySide6` | `presentation`, `ui`, `bootstrap`, `pydantic`, `tomllib` |
| `ui` | stdlib, `presentation`, `PySide6` | `domain`, `application`, `infrastructure`, `bootstrap`, `pydantic`, `tomllib` |
| `ui.widgets` | + `ui.support` | `ui.panels`, `ui.windows` |
| `ui.panels` | + `ui.widgets`, `ui.support` | `ui.windows` |
| `bootstrap` | everything | — (only `__main__` imports it) |
| `hosts_helper` | stdlib, `domain`, `infrastructure.hosts`, `infrastructure.system` | `application`, `presentation`, `ui`, `bootstrap`, `PySide6`, `pydantic`, `tomllib`, `miniaudio` |

Feature isolation in the domain: `domain.timer`, `domain.todo` and `domain.site_lock` never import each
other; `domain.common` imports no other feature.

Ports live in the layer that consumes them. Adapters explicitly subclass the Protocol they implement
(so basedpyright checks conformance at definition) and mark methods with `@override`.

### 4.3 Runtime flow

```
click ─► Panel signal ─► (wired by Window) ─► Presenter.on_xxx()
      ─► ActionGate.run(ActionIdEnum.X, op) ─► *Commands use case ─► domain Rules + entity
      ─► Writer (in-memory UserDataStore) ─► EventBus.publish(event) ─► SaveCoordinator (debounce)
      │                                                               └► writer thread ─► TOML file
      └► Presenter handles event ─► RenderCoordinator.request(section)
         ─► next event-loop turn: build snapshot once, compare with last, Panel.render_snapshot(snapshot)
```

A `QTimer` created in bootstrap ticks `AppTicker.tick()` every `timer.tick_interval_ms`; the timer
engine, chime service and journal polling run from that tick. Nothing in `ui/` owns business timers.

## 5. Domain conventions

### 5.1 Entities and value objects

- `@dataclass(frozen=True, slots=True, kw_only=True)`. Immutable: changes return a new instance via
  `with_*` methods that also set `updated_at`.
- First three fields: `id` (a `NewType` over `str`, e.g. `TaskId`), `created_at`, `updated_at`.
  Ids are UUIDv7 strings (`uuid.uuid7()`, Python 3.14) produced by `IdGeneratorPort`.
- Factories `create(...)` take `new_id` and `now` as arguments. The domain never reads the clock.
- Never name a parameter `id`, `type`, `list`, `format` (ruff `A002`): use `task_id`, `kind`, ...
- Value objects (`Duration`, `Volume`, `MultilineText`, `LinkTarget`, `SoundRef`, `Recurrence`)
  normalize in their factory and are validated by `*Rules`.
- Multi-line text is `MultilineText(lines: tuple[str, ...])`. Paths and URLs are single-line and
  normalized (`\` replaced by `/`) by the domain, so the UI shows the stored form after saving.
- A line of task text that holds only a path (`C:/`, `D:/`, UNC) or a URL (after an optional `- `
  bullet) is a link (ADR-042): it is only made clickable like a hyperlink and opened as-is, never
  checked for existence or type before opening.

### 5.2 Enums

```python
class TaskStateEnum(BaseIntEnum):
    UNKNOWN = -1
    UNSET = 0
    OPEN = 1
    DONE = 2
    ARCHIVED = 3
```

- `BaseIntEnum.parse(value: int) -> Self` returns `UNKNOWN` for unrecognized values (forward
  compatibility when reading files). Values are explicit and never renumbered or reused.
- `UNSET` means "not chosen yet"; `UNKNOWN` means "value not understood". Rules reject both where a
  real value is required.

### 5.3 Results and error codes

```python
@dataclass(frozen=True, slots=True)
class ValidationIssue:
    code: ErrorCodeEnum
    severity: SeverityEnum
    field: str = ""                                  # dotted path, "" for global
    params: tuple[tuple[str, str], ...] = ()         # message interpolation values

class ValidationResult:  # frozen; always present, even on success
    issues: tuple[ValidationIssue, ...]
    # factories: success(), skipped(), failure(code, field=..., **params), warning(...), of(*issues)
    # queries: is_success, is_failure, has_warnings, is_success_with_warnings, is_skipped,
    #          severity (worst), error_codes, issues_for(field), first_failure, merge(*others)

@dataclass(frozen=True, slots=True)
class DataResult[T]:
    data: T | None
    validation: ValidationResult
    # factories: ok(data, validation=success), fail(validation); queries: is_success, value_or(x)
```

- `SeverityEnum`: `UNKNOWN=-1, UNSET=0, SKIPPED=1, SUCCESS=2, WARNING=3, ERROR=4, CRITICAL=5`.
  Worst severity = highest value; `UNKNOWN` is treated as `ERROR` by `is_failure`.
- `ErrorCodeEnum` uses numeric ranges: `1xxx` common validation, `2xxx` storage, `3xxx` config and
  i18n, `4xxx` timer, `5xxx` todo, `7xxx` system (links, audio, instance), `8xxx` site lock (sites, free
  time, hosts file, administrator request, browser history). `6xxx` (the focus queue, ADR-046) is never reused.
- Every code has a UI message key `error.<code_name_lowercase>` in both catalogs (tested).
- Never discard a returned `ValidationResult` or `DataResult`: handle it, propagate it, or log it.

### 5.4 Rules and collections

- `TaskRules.validate(task) -> ValidationResult`, plus focused methods (`validate_text`, ...) used by
  forms for inline errors. Rules are stateless; limits come from arguments built from `AppConfig`.
- `TasksCollection`, `TaskListsCollection`, `TimerPresetsCollection`: immutable
  wrappers (tuple + id index) with `get(id) -> DataResult[T]`, `contains`, `with_added`,
  `with_replaced`, `without`, `filtered(query)`, `sorted_by(...)`, `__len__`, `__iter__`.
  Group-level business logic (ordering, uniqueness, "next position") lives here.

## 6. Application conventions

### 6.1 Ports (Protocols in `application/ports/`, suffix `Port`)

`ClockPort` (`now_utc()` and `now_local()` in whole seconds, `monotonic()` at full precision,
`to_local(moment)`; ADR-030), `IdGeneratorPort`, `SchedulerPort`
(`call_soon`, `call_later` returning a cancellable handle), `MainThreadDispatcherPort`,
`TranslatorPort`, `LogFeedPort` (`entries_since`, `error_count`), `LoggingControlPort` (root level),
`SoundPlayerPort` (plays a `SoundPlayback`: candidate files tried in order, then the system beep),
`SoundCatalogPort` (built-in sounds, file of a `SoundRef`), `AttentionPort`
(`is_application_active`, `request_attention`), `LinkOpenerPort` (`open_folder`, `open` for the links of the tasks),
`ViewPreferencesPort` (string key-value, `remove_group`), `UserDataFilePort`, `BackgroundWorkerPort` (blocking
jobs on the writer thread), `HostsFilePort` (`inspect`, `lock`, `unlock`; changes ask for administrator rights),
`BrowserHistoryPort`, `RandomNumberPort`, and one `*ReaderPort` /
`*WriterPort` pair per aggregate. Presenters use `presentation.ports` (`DialogPort`, `ClipboardPort`,
...), implemented by `ui.support`.

### 6.2 Data operations (reads separated from writes)

| Operation | Port | Signature | Notes |
|---|---|---|---|
| exist | Reader | `exists(entity_id) -> DataResult[bool]` | |
| read item | Reader | `read_item(entity_id) -> DataResult[T]` | `ENTITY_NOT_FOUND` |
| all items | Reader | `all_items() -> DataResult[TCollection]` | |
| find | Reader | `find(query) -> DataResult[TCollection]` | query = frozen dataclass |
| create | Writer | `create(entity) -> DataResult[T]` | `ENTITY_DUPLICATE_ID` |
| update | Writer | `update(entity) -> DataResult[T]` | `ENTITY_NOT_FOUND` |
| delete | Writer | `delete(entity_id) -> DataResult[T]` | returns the removed entity |
| cp business | Writer | `copy_business(entity_id, new_id, now) -> DataResult[T]` | duplicate: new id, new timestamps, history restarted with a `COPIED_FROM` event, stored |
| cp technical | Writer | `copy_technical(entity_id) -> DataResult[T]` | exact copy (same id, timestamps, history), NOT stored; for export, backup, undo baseline |

Writers of aggregates changed in bulk (tasks, lists) also expose `update_many(entities)` and
`delete_many(entity_ids)`: one write, all or nothing (ADR-041). Singleton aggregates (`UserSettings`,
`TimerConfig`, `HourlyChime`) expose only `read()` and `update(entity)`. A generic `StoreCollectionReader[E]` / `StoreCollectionWriter[E]` in
`infrastructure/persistence/` implements the table once; aggregates specialize it.

### 6.3 Use cases

- One `*_commands.py` (writes) and one `*_queries.py` (reads) per feature; split a class before it
  exceeds about 10 public methods. Each method is a use case returning `ValidationResult` or
  `DataResult[T]`.
- A command: build or change the entity with `now` and ids from ports, validate with `*Rules`, call
  the writer, publish an event on success. Nothing else.
- Cross-feature reactions use the synchronous `EventBus` (e.g. the log level follows
  `UserSettingsChangedEvent`). Features never call each other's writers.

### 6.4 Threads

- Main thread: Qt event loop, use cases, in-memory store, presenters. Use cases must stay fast
  (in-memory only).
- One writer thread (`concurrent.futures.ThreadPoolExecutor(max_workers=1)`): serialization and file
  I/O of immutable `UserData` snapshots, and every other user-data write (startup create, restore,
  quarantine). Results come back through `MainThreadDispatcherPort`; synchronous writes wait with a
  timeout (ADR-028).
- miniaudio plays each sound from its own native audio thread, which calls the sound generator of
  `infrastructure/audio/` (ADR-045). The generator never raises and touches no shared state; the end of a
  sound comes back through `MainThreadDispatcherPort`.
- The writer thread also runs the blocking jobs of the Lock page through `BackgroundWorkerPort`: each change
  of the hosts file (the UAC request and the elevated helper it waits for) and the reading of the Chrome
  history (ADR-048). The helper is a separate process, never a thread.
- No other threads without an approved decision in `docs/decisions.md`.

## 7. Infrastructure

### 7.1 User data file (TOML)

- TOML is a deliberate choice: the file must stay clear for a user who reads or edits it, and literal
  strings `'...'` need no escapes (ADR-035, which replaced JSON5).
- Location chosen at first launch: open an existing file, create at the default location
  (`paths.default_data_file`, i.e. `%APPDATA%/Concentrator/concentrator.toml`), or create elsewhere.
  The chosen path is stored in the UI state `.ini`.
- Content: user settings, timer config, presets, chime, lists, tasks, `schema_version`.
  Running timer state is not persisted.
- Read pipeline: text -> leading BOM removed -> `tomllib.loads` -> schema version check -> native TOML
  dates and times turned into ISO text -> `json.dumps` -> `Schema.model_validate_json` (pydantic,
  `strict=True`, `extra="forbid"`) -> mapper -> domain `*Rules` -> `UserData`. Pydantic only runs on
  JSON, after the TOML transformation. `toml_codec.py` is the only module that imports `tomllib`.
- Write pipeline (writer thread): `UserData` -> mapper -> schema -> `model_dump(mode="json")` (unset
  optional values omitted) -> `TomlCodec.encode` -> header comment -> atomic write.
- Format: TOML 1.0, UTF-8 without BOM, LF, stable key order, enums as ints, UTC timestamps
  `'YYYY-MM-DDTHH:MM:SSZ'` and local dates `'YYYY-MM-DD'` as strings, multi-line text as arrays of
  lines, paths and URLs as one flat string with `/` separators. No `null`: an unset optional value is
  an absent key; an empty collection is `key = []`. Comments written by hand are ignored and lost on
  next save.
- Strings are literal: `'...'`; `'''...'''` (still one line) when the value contains `'`; `"..."` with
  escapes only when it contains `'''` or a control character other than tab.
- Layout: root scalar keys first, then one `[section]` per object and one `[[section]]` per collection
  element in schema order; nested objects are one-line inline tables; other arrays have one element
  per line and a trailing comma.
- Pydantic models are persistence DTOs only (`infrastructure/persistence/schemas/`); never pass them
  outside the adapter. `ValidationError` is caught immediately and converted: one `ValidationIssue`
  per error, `field` = joined `loc`, code from the pydantic error type (`missing` ->
  `STORAGE_FIELD_MISSING`, `extra_forbidden` -> `STORAGE_FIELD_UNEXPECTED`, `*_type`/`*_parsing` ->
  `STORAGE_FIELD_INVALID_TYPE`, others -> `STORAGE_FIELD_INVALID_VALUE`). Details go to the log.
- Schema evolution: additive fields need defaults. Schema version 2 (the focus queue removed, ADR-046) is
  frozen (`tests/data/schema-v2.toml` must read and write back byte for byte); version 1 files are refused,
  without migration (owner decision). Any breaking change bumps `CURRENT_SCHEMA_VERSION` and appends a
  `SchemaMigration` (dict to dict) to the `MigrationChain` of `infrastructure/persistence/migrations/`; the
  chain runs after the newer-version check and before validation (ADR-044).

### 7.2 Atomic save and recovery

1. Write the full content to `<file>.tmp`, `flush()`, `os.fsync()`.
2. Re-read the temporary file and compare its SHA-256 with the bytes written.
3. Check that `<file>` was not changed by someone else since the last load or save (fingerprint:
   size, `mtime_ns`, SHA-256). If it was, delete the `.tmp`, write nothing and fail with
   `STORAGE_FILE_CHANGED_EXTERNALLY`; the user chooses between reloading the file and keeping
   Concentrator's version (ADR-033).
4. If `<file>` exists, copy it to `<file>.bak` (`shutil.copy2`).
5. `os.replace(<file>.tmp, <file>)` (atomic on NTFS). Retry `storage.replace_retry_count` times with
   `storage.replace_retry_delay_ms` on `PermissionError` (antivirus, indexer, sync clients).
6. Optional daily copy into `paths.backup_dir` (`<stem>-YYYY-MM-DD.toml`), keeping
   `storage.daily_backup_retention_days`; retention deletes only files matching that name exactly.

Startup recovery (matrix in ADR-027): load `<file>`; if a valid `<file>.tmp` newer than `<file>`
exists, offer to restore it or keep the current file (the `.tmp` is then renamed
`<file>.tmp.discarded-YYYYMMDD-HHMMSS`); if `<file>` is invalid, show the translated error and offer
the valid `.tmp`/`.bak` candidates, newest first; otherwise offer: choose another file, start empty
(the damaged file is renamed `<file>.corrupt-YYYYMMDD-HHMMSS`), or quit. A locked file or a file
written by a newer version is never renamed or written. Never overwrite a damaged file silently;
creating a data file renames a leftover `.tmp`/`.bak` to `<side file>.discarded-YYYYMMDD-HHMMSS`
first (ADR-037).

Saves use a trailing debounce (`storage.save_debounce_ms`) capped by `storage.save_max_delay_ms`
after the first unsaved change (ADR-029), carry a revision number, and are flushed synchronously on
close, quit and Windows session end (`storage.shutdown_flush_timeout_ms`, ADR-032). The status bar
shows the save state.

### 7.3 Configuration files

| File | Owner | Content | Access |
|---|---|---|---|
| `concentrator.ini` | application (next to the exe; `assets/config/` in dev) | constants and defaults | read-only, validated by pydantic into `AppConfig` at startup |
| `ui-state.ini` | Qt (`QSettings`, `IniFormat`, `paths.ui_state_file`) | geometry, splitters, header states, sorts, filters, active page, data file path (`storage/data_file_path`), language hint for the startup dialogs (`shell/language_hint`, ADR-027) | read-write only through `ViewPreferencesPort`; Qt blobs (geometry, splitter and header states) cross the presentation layer as opaque base64 strings via `LayoutStateKeeper`, under `layout/*` keys (ADR-022); persisted filters are layout keys too, so "Reset layout" removes exactly `layout/*` (ADR-040) |
| user TOML file | user | business data and personal settings | `UserDataFilePort` only |

`AppConfig` values support the tokens `{appdata}`, `{localappdata}` and `{app_dir}`, resolved by
`AppPaths`. A missing or invalid key is a fatal startup error with an explicit message; there are no
silent code-level defaults for ini keys.

### 7.4 Qt-backed adapters (`infrastructure/qt/`)

- Sounds are not played by Qt: `infrastructure/audio/MiniaudioSoundPlayer` (miniaudio, ADR-045) streams
  MP3 files of any size, loops them N times or until stopped, and converts the volume 0-100 with Qt's
  former logarithmic curve. Separate instances for alarm, preview and chime; `QApplication.beep` is the
  last resort. Qt Multimedia and FFmpeg are never imported nor bundled (architecture test, build excludes).
- `QtAttention`: `QApplication.alert(window, 0)` (taskbar button flashes until activated);
  `AlarmCoordinator` asks for it only when no Concentrator window is active
  (`QGuiApplication.applicationState()`) and the user setting `notify_when_inactive` is on.
  Concentrator shows nothing in the notification area: no icon, no Windows notification (owner
  decision, ADR-038, ADR-040).
- `QtSingleInstanceGuard`: `QLockFile` (per user) for exclusivity plus `QLocalServer`/`QLocalSocket`
  so a second launch asks the first instance to show itself, then exits with code 0.
- `QtScheduler`, `QtMainThreadDispatcher` (signal with queued connection), `QtLinkOpener`
  (`QDesktopServices.openUrl`: URLs as they are, paths through `QUrl.fromLocalFile`; creates a missing
  application folder on request), `QSettingsViewPreferences`, Qt message handler bridge to logging.
- `infrastructure/system/windows_shell.py` sets the AppUserModelID (ctypes) before the
  `QApplication` exists, so the taskbar and toasts show Concentrator, not Python.

### 7.5 Logging

- Standard `logging`. Root level from `logging.level` until a data file is open, then from the
  journal detail level of the user settings (`LoggingControlPort`, `LogLevelApplier`, ADR-040). Format:
  `%(asctime)s | %(levelname)-8s | %(threadName)s | %(name)s | %(message)s`.
- Handlers: `RotatingFileHandler` in `paths.log_dir` (UTF-8) and a thread-safe in-memory ring buffer
  (`logging.journal_buffer_size`) read by the journal page through `LogFeedPort`. No stream handler
  when frozen (`sys.stderr` is `None` in windowed builds).
- Two-stage startup (ADR-026): until the single-instance decision, records go only to the ring
  buffer, the optional stream and a `MemoryHandler` without target. The process that keeps running
  (lock held, or unguarded after a lock error) then attaches the `RotatingFileHandler`, flushes the
  buffered records into it and opens the `faulthandler` file. A second launch that hands over to the
  running instance exits without opening the log file: rotation renames the file, which fails on
  Windows while another process holds it open, and the failure would be lost (`sys.stderr` is
  `None` in the frozen exe).
- `sys.excepthook` and `threading.excepthook` log CRITICAL with traceback and show an error dialog.
  `logging.captureWarnings(True)`, Qt messages routed to the `qt` logger, `faulthandler` to a file.
- Log messages are English, technical, and never contain the content of user tasks.

### 7.6 Hosts file and the elevated helper (ADR-048)

- The hosts file comes from the registry (`DataBasePath` of the TCP/IP parameters). Concentrator reads it
  itself; every change runs in `hosts-helper/ConcentratorHostsHelper.exe` (`-m concentrator.hosts_helper` in
  development), started with `ShellExecuteExW` and the `runas` verb: one UAC request per change.
- The application writes a JSON request in `paths.lock_exchange_dir` and passes its path; the helper checks
  everything again (action, names, retries, size; blocking addresses `0.0.0.0` and `::` only; hosts path from
  the registry), refuses a redirected folder, writes its answer next to the request without overwriting, and
  empties the DNS cache. Both files are deleted afterwards.
- Format: one block between two marker comments at the end of the file, each site with and without `www.`;
  the rest of the file is bytes and never rewritten; unlock removes the block only. `hosts.concentrator.bak`
  (the file without the block) is written before each lock; the new content goes through
  `hosts.concentrator.tmp`, a check and `os.replace` with the `[storage]` retries.
- Log messages give counts, never the sites; the Chrome history is copied to a temporary folder, read, and
  forgotten.

## 8. Presentation and UI

### 8.1 Snapshots

- A snapshot is a frozen dataclass describing everything a panel shows at one instant: translated
  texts, formatted values, enabled/visible flags, rows, inline errors. Views never read models,
  services or files; they receive a snapshot.
- Snapshot fields use builtins, tuples and presentation types only (no domain types), so `ui/` never
  imports the domain. Keep them shallow (furryp Demeter depth 3).
- `ButtonSnapshot(text, tooltip, enabled, visible, action)` where `action` is an `ActionIdEnum`.
  Panels emit `action_requested(int)`; presenters dispatch.
- The catalog key `action.<name_lowercase>` (optional `action.<name_lowercase>.tooltip`) is the single
  source of the label of every button and menu item bound to that action; no parallel per-feature
  button keys. State-specific texts that are not action labels (captions, the language button text)
  keep their own keys (ADR-023).

### 8.2 Render coordination

- `RenderCoordinator.register(section, build_snapshot, render)` once per panel (`RenderSectionEnum`).
- `request(*sections)` / `request_all()` collect sections and schedule one flush on the next
  event-loop turn (`SchedulerPort.call_soon`). The flush builds each snapshot once, skips it if equal
  to the last rendered one, then calls `render` once. `request_all()` is reserved for language
  changes and data file switches: snapshot equality skips the render, not the build.
- Panels implement `render_snapshot(snapshot)` idempotently (not `render`, which `QWidget` already
  defines for painting), wrapped in `setUpdatesEnabled(False/True)` and
  `QSignalBlocker` for programmatic value changes.
- Tables use `SnapshotTableModel` (`QAbstractTableModel`) fed with snapshot rows: append-only changes
  insert rows, rows dropped at the head are removed, changed cells of the same rows (same keys, same
  order) are updated in place, other changes reset the model (ADR-041). A widget that changes its own
  state on a click (tab bar, sort indicator) shows the rendered state again at once: the next snapshot
  moves it, and an ignored click produces no snapshot change. Sorting and filtering happen in presenters (testable),
  not in `QSortFilterProxyModel`.

### 8.3 Action gate

`ActionGate.run(action, operation, *, interactive=False)`:
- ignores the call while `action`, or another action of its group, is busy (log DEBUG); groups
  (`presentation/common/action_groups.py`) gather the actions of a button that changes action with the
  state, so the cooldown belongs to the clicked button (ADR-038); a click on an enabled button always
  counts;
- marks it busy and requests only the sections bound to the action
  (`presentation/common/action_sections.py`, every `ActionIdEnum` member mapped), so the bound
  controls become disabled without rebuilding unrelated snapshots (ADR-023);
- runs the operation and measures it with `ClockPort.monotonic()`;
- logs INFO `Action <NAME> took <ms> ms` when above `ui.slow_action_threshold_ms` (not for
  `interactive=True`, e.g. modal dialogs);
- releases it after `max(0, ui.action_cooldown_ms - elapsed)` and requests a render.
Long asynchronous actions use `begin(action) -> ActionToken` and `token.finish()`.

### 8.4 Forms

- `FormState[TDraft]`: `baseline`, `draft`, `errors: ValidationResult`, `is_dirty` (draft differs
  from baseline), `can_submit` (dirty and no failure), `set_field(...)`, `reset()`, `commit()`,
  `rebase(baseline)` (the stored value changed elsewhere: edited fields keep their value).
- Validation runs on every change through the domain `*Rules`; inline errors appear under the field
  (`FieldErrorSnapshot(field, message)`) with an `invalid` dynamic property for styling.
- Closing a dirty form asks for confirmation through `DialogPort`, except where the owner decided
  otherwise: the timer, favorite and hourly chime dialogs close on Cancel, Escape or their close
  button without asking (ADR-038, ADR-039). Leaving the settings page, switching the data file or
  quitting with unsaved settings asks Save / Discard / Cancel (`PendingEdits`, ADR-040).

### 8.5 Window / panel / widget

| Tier | Folder | Does | Never does |
|---|---|---|---|
| Window | `ui/windows/` | `MainWindow`, pages (`FocusPage`, `ClockPage`, `JournalPage`, `SettingsPage`) and dialogs: build layout from panels, connect panel signals to presenter methods, register panels with `RenderCoordinator`, restore layout once before `show()` and export it on close through `LayoutStateKeeper` (base64 Qt blobs; decoding or restore failure: ini defaults + WARNING) | Branching logic, formatting, service calls, reading `QSettings` |
| Panel | `ui/panels/` | Composes widgets, exposes intent signals (`*_requested`), `render_snapshot(snapshot)` | Talks to other panels directly, decides enabled states |
| Widget | `ui/widgets/` | Small reusable control (`DurationDisplayWidget`, `SnapshotButton`, `FieldErrorLabel`, `SnapshotTableModel`) | Knows any feature |

- Presenters ask for confirmations, file pickers and forms through `presentation.ports.DialogPort`;
  `ui.support.QtDialogService` implements it. Dialog buttons use catalog texts.
- Every modal dialog opened while the main window exists runs through `ui.support.ModalHost`
  (ADR-036): a dimming layer covers the window's client area (`ui.dialog_overlay_opacity_percent`),
  the dialog opens centered on the window and cannot be moved outside it. Never call `exec()` on a
  dialog directly.
- Qt rules: new-style signals only; `@override` on overridden Qt methods; parents set for every
  `QObject`; no `processEvents()`; no `QTimer` in ui except purely visual effects.
- Sizes and timings come from `AppConfig` (`ui.module_bar_width_px`, `ui.timer_font_size_px`, ...).
- Rich text: always `html.escape` user content before building HTML for a `QLabel`/`QTextBrowser`.
  A `QLabel` or `QMessageBox` that may show user content uses `Qt.TextFormat.PlainText`; a tooltip of
  user content goes through `plain_tooltip` (a UI test seeds markup and checks the whole window).
- Keyboard (ADR-044): a field caption is bound with `ui.support.mnemonics.bind_caption` and shown with
  `set_caption`, which names the field for screen readers; every control Tab reaches gets an accessible
  name from its snapshot. A widget created by a render takes its Tab place with
  `ui.support.focus_order.insert_before`. The keyboard UI tests walk the focus chain of every dialog and
  page.

## 9. Localization

- Catalogs: `assets/i18n/en.json` and `fr.json`, flat objects with dotted keys
  (`"timer.button.start": "Start"`). Placeholders `{name}`. Plain JSON, loaded at startup.
- `TranslatorPort.tr(key, **params)` and `tr_plural(key, count, **params)` (keys `<key>.one` and
  `<key>.other`; French uses "one" for 0 and 1, English only for 1). Missing key: fall back to English,
  then to the key itself, and log a WARNING once.
- Date/time formats and month/day names are catalog entries (`format.date`, ...). Do not use the
  `locale` module. The formatter zero-pads day, month, hour and minute before filling the
  `{day}`/`{month}`/`{year}`/`{hour}`/`{minute}` templates (`06/11/2026`, never `6/11/2026`).
- Switching language updates the user settings, the translator, then `RenderCoordinator.request_all()`.
  No restart, no widget recreation. The window title is part of the shell snapshot.
- Mnemonics: a caption, dialog button or module button text marks its Alt letter with `&` (one per text,
  an ASCII letter); the texts shown together are listed as a window in
  `tests/architecture/test_mnemonics.py`, which checks that no two share a letter in either language. No
  other text carries a `&` marker; a user text shown where Qt reads `&` goes through `without_mnemonic`.
- Tests: both catalogs have identical key sets and placeholders; every `ErrorCodeEnum` member, every
  `ActionIdEnum` label and every key referenced in code exists.

## 10. Error handling

Example (damaged data file):
1. Pydantic raises `ValidationError` inside the TOML adapter.
2. The adapter logs the technical detail (WARNING, with file path and error list).
3. It returns `DataResult.fail(...)` with one issue per field, e.g.
   `ValidationIssue(STORAGE_FIELD_INVALID_TYPE, ERROR, field="task_lists.0.name")`.
4. The presenter maps it to a translated message: "The data file is damaged: list name invalid.
   Restore the last backup?" (`error.storage_field_invalid_type`, field label `field.task_lists.name`).

Programming errors (violated invariants, impossible states) may raise; global hooks log them as
CRITICAL and show a dialog. Never use exceptions for control flow.

## 11. Coding rules

- PEP 8 via `ruff format` (line length 120, double quotes, spaces, LF). Google-style docstrings on
  every public module, class and function (`Args:`, `Returns:`, `Raises:`).
- Imports at the top of the file in three groups: standard library, third party, first party
  (`concentrator`), enforced by ruff isort. Absolute imports only.
- Typing: basedpyright `strict`, full annotations, PEP 695 generics (`class DataResult[T]`), `Self`,
  `@override`, `Final` for module constants. No `Any` unless a third-party API forces it, isolated in
  an adapter.
- Interfaces are `typing.Protocol` classes. Adapters subclass them explicitly.
- Naming: modules `snake_case.py`; classes `PascalCase`; enums `*Enum` in `*_enum.py`; rules `*Rules`
  in `*_rules.py`; collections `*Collection` in `*_collection.py`; ports `*Port` in `*_port.py`;
  snapshots `*Snapshot`; presenters `*Presenter`; forms `*Form`; ui files `*_window.py`, `*_page.py`,
  `*_dialog.py`, `*_panel.py`, `*_widget.py`; tests `test_<module>.py`.
- OOP and SOLID: small classes, single responsibility, private state with `_` prefix, behavior next
  to data, composition over inheritance, dependency injection through constructors.
- Size limits (furryp/ruff): function <= 26 lines, file <= 1000 lines, cyclomatic complexity <= 9,
  cognitive complexity <= 16, class complexity <= 80, <= 8 arguments, <= 12 locals, <= 35 statements,
  <= 4 nested blocks, <= 20 instance attributes, attribute chains <= 3 (roots `self`/`cls` ignored).
  Qt build code: split into `_build_*` helpers.
- No magic numbers or strings in logic: `AppConfig`, enums, or named `Final` constants.
- `pathlib.Path` for paths; timezone-aware datetimes (ruff `DTZ`).

## 12. Testing

- Framework: `pytest` with `pytest-cov`; `pytest-qt` for `tests/ui` (offscreen, set in
  `tests/conftest.py`: `QT_QPA_PLATFORM=offscreen` before any Qt import).
- Layout mirrors the source: `tests/unit/<layer>/...`, `tests/integration/` (real files in
  `tmp_path`, ini, catalogs), `tests/ui/` (marker `ui`), `tests/architecture/` (enum conventions,
  naming, no `print`, catalog parity), `tests/fakes/` (typed fakes implementing ports: `FakeClock`
  with `advance()`, `FakeIdGenerator`, `ManualScheduler`, `ImmediateDispatcher`, `FakeSoundPlayer`,
  `FakeAttention`, `FakeDialogs`, in-memory readers/writers).
- Prefer fakes over `unittest.mock`. Tests are deterministic: no sleeps, no real clock, no network.
- Name tests `test_<unit>_<scenario>_<expected>`; Arrange / Act / Assert.
- Coverage thresholds (branch coverage, enforced by `scripts/coverage_gate.py`):

| Scope | Minimum |
|---|---|
| `concentrator/domain` | 80 % |
| `concentrator/application` | 75 % |
| `concentrator/presentation` | 70 % |
| overall `concentrator` | 70 % |

- Every bug fix starts with a failing test. Every error code has at least one test producing it.

## 13. Environment (Windows 11)

Prerequisites: Git, uv (`winget install --id astral-sh.uv -e`), VS Code, the `furryp` CLI on `PATH`.

```powershell
uv python install 3.14
uv sync                              # creates .venv and uv.lock from pyproject.toml
uv run concentrator                  # gui-script entry point, no console window
uv run python -m concentrator        # same app, launched from a terminal (debugging)
```

VS Code: extensions `ms-python.python`, `charliermarsh.ruff`, `detachhead.basedpyright`; disable
Pylance (`"python.languageServer": "None"`) to avoid two type checkers; interpreter
`.venv\Scripts\python.exe`; ruff as formatter on save; pytest enabled. Keep `.vscode/` committed.

Dependencies: runtime `pyside6`, `pydantic`, `miniaudio` (sound; its type stub is `typings/miniaudio.pyi`;
the TOML reader is the standard library `tomllib`); dev
`ruff`, `basedpyright`, `pytest`, `pytest-cov`, `pytest-qt`, `pyinstaller`. Add a dependency only with an
entry in `docs/decisions.md`.

## 14. Commands and gates

Before every commit, in this order (or `uv run python scripts/check.py`, which runs the same steps
and stops at the first failure):

```powershell
uv run ruff format
uv run ruff check
uv run basedpyright
furryp check concentrator
uv run pytest --cov --cov-report=term-missing --cov-report=json
uv run python scripts/coverage_gate.py
```

Build and clean:

```powershell
uv run python scripts/build.py        # PyInstaller --onedir --windowed --noupx -> dist/Concentrator/
uv run python scripts/build.py --release  # same, then dist/Concentrator-<version>-win64.zip
uv run python scripts/bench_app.py [--startup]  # phase 8 performance targets on 1,000 tasks
uv run python scripts/clean.py        # removes build/, dist/, caches, coverage files, __pycache__
uv run python scripts/clean.py --all  # also removes .venv
```

`build.py` bundles `assets/` (icons, sounds, i18n) inside the bundle, copies `concentrator.ini` next
to `Concentrator.exe`, uses `assets/icons/concentrator.ico`, writes the spec file and the Windows version
resource (from `pyproject.toml`) into `build/`, removes the Qt parts Concentrator never loads
(`TRIMMED_QT_PARTS`, ADR-044), and fails if the frozen app cannot locate its ini, catalogs and sounds,
decode MP3, render its SVG icons, run SQLite or find the hosts helper (smoke run with the environment
variable `CONCENTRATOR_SELF_CHECK=1`; the app itself accepts no command-line option). It also builds
`ConcentratorHostsHelper` (standard library only) into `dist/Concentrator/hosts-helper/` and checks that it
starts (no argument: exit code 2, the hosts file untouched).

## 15. Workflow for agents

1. Read this file, `docs/decisions.md` and the current phase spec before writing code.
2. Start with a short plan (files to create or change, tests, risks) and wait for approval.
3. Work on branch `phase-<n>-<slug>`. Small commits, Conventional Commits
   (`feat(timer): add snooze`, `fix(storage): ...`, `test(...)`, `docs(...)`, `refactor(...)`).
4. Write tests with the code. Run the gates. Update `USAGE.md` for user-visible behavior and
   `docs/decisions.md` for any decision.
5. At the end of a phase, stop and produce the review report: what was done, deviations from the
   spec, gate output, coverage per layer, manual test script results you could not run (the GUI is
   checked by the human), open questions.
6. Do not start the next phase until the human approves and tags `phase-<n>-accepted`.

Definition of done for any change: gates green, coverage thresholds met, no new warnings, docs
updated, no TODO comments left without an issue reference.

## 16. Anti-patterns (reject in review)

- A widget computing an enabled state, formatting a date, or calling a service.
- A presenter importing PySide6, or a domain object importing logging.
- `except Exception: pass`, `except: ...`, returning `None` to signal an error, error strings.
- Pydantic models or TOML dicts leaking out of `infrastructure/persistence/`.
- Reading `concentrator.ini` or `QSettings` from anywhere other than their adapters.
- Several `render_snapshot()` calls for one user action; timers polling from widgets.
- Mutable entities, public mutable attributes, lists of entities passed around without a
  `*Collection`.
- Writing user data from the main thread, or from more than one thread.
- Hard-coded sizes, durations, paths, colors or UI strings.

## 17. Glossary

| Term | Meaning |
|---|---|
| Module bar | Left vertical bar (100 px) with the buttons Focus (menu A), Lock, Clock, Journal (menu B), Settings (menu C) |
| Menu A / Focus page | TODO manager on the whole width |
| Lock page | Sites blocked through the hosts file, free time, unlock question, most visited sites (ADR-048) |
| Hosts helper | `ConcentratorHostsHelper.exe`, started with one UAC request for one change of the hosts file |
| Free time | Sites unblocked for the time left of 30 min per 3-hour cycle (started by the first free time), blocked again at its end |
| Clock page | Timer, favorites and special options (hourly chime) in a centered column (ADR-047) |
| Menu B / Journal | Application log viewer with level filter |
| Menu C / Settings | Editable user settings |
| Preset / favorite | Saved timer duration (default 15, 30, 45 min) |
| Ringing | Timer reached zero; alarm playing until OK, restart, snooze or auto-stop |
| Snapshot | Immutable description of what a panel shows |
| Business copy | Duplicate with a new identity; technical copy: exact clone, not stored |
