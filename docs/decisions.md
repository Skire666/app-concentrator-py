# Architecture and technical decisions

Each entry: status, context, decision, alternatives considered, consequences. Add an entry for every
new dependency, thread, file format change or deviation from a spec. Never delete an entry: mark it
superseded.

---

## ADR-001 — Hexagonal layers with a Qt-free presentation layer

- Status: accepted (phase 0).
- Context: widgets must stay dumb and display logic must be testable without opening a window;
  presentation coverage must reach 80 %.
- Decision: `domain` <- `application` <- `presentation` (presenters, snapshots, forms, gating,
  render coordination, no Qt) <- `ui` (Qt widgets: window, panel, widget). Driven adapters in
  `infrastructure`, wiring in `bootstrap`. Enforced by `furryp.json` contracts.
- Alternatives: MVVM with Qt properties in view models (ties logic to Qt); presenters inside `ui`
  (untestable without Qt).
- Consequences: one extra layer and snapshot types per panel; nearly all display logic runs in plain
  pytest.

## ADR-002 — JSON5 for the user data file

- Status: superseded by ADR-035 (owner decision, 2026-11-07). Accepted, owner decision (2026-11-06).
- Context: the brief requires JSON5, with flat Windows paths and multi-line text.
- Decision: JSON5 stays because it is clearer for a user who reads or edits the file (unquoted keys,
  trailing commas, arrays of lines, flat paths). Alternatives (plain JSON, SQLite) are rejected.
- Known limits, handled without changing the format: hand-written comments are lost at the next
  save (a header comment says so); the `json5` package is pure Python, so it is slower than the
  `json` module; task history makes the file grow.
- Safeguards: codec isolated behind `Json5Codec` and `UserDataFilePort`; history capped
  (`todo.max_history_events`); throughput measured in phase 1 and startup time in phase 8. If a
  target is missed, the remedy is a faster JSON5 decoder behind `Json5Codec`, never another format.
- Measurement (phase 1, `scripts/bench_storage.py`, 5.06 MB task-shaped document, `json5` 0.17.3):
  `json5.loads` 30.6 s (0.17 MB/s), `json5.dumps` 0.63 s (8.0 MB/s); the same data as plain JSON
  loads with `json.loads` at about 290 MB/s. Reading is the bottleneck; the choice of a faster JSON5
  decoder is a phase 1 review question.

## ADR-003 — Pydantic only for persistence and config DTOs

- Status: accepted.
- Decision: domain entities are frozen dataclasses validated by `*Rules`; pydantic models live in
  `infrastructure/persistence/schemas` and `infrastructure/config` only, `strict=True`,
  `extra="forbid"`. Pipeline: JSON5 text -> `json5.loads` -> `json.dumps` -> `model_validate_json`
  (since ADR-035: TOML text -> `tomllib.loads` -> `json.dumps` -> `model_validate_json`).
- Consequences: structure/syntax errors (pydantic) and business errors (rules) are reported
  separately, both as error codes; the domain has no third-party dependency.
- Amendment (phase 0): `concentrator.ini` values are all text, so `AppConfigSchema` is validated
  with `model_validate_strings` (`strict=True`, `extra="forbid"`): `"100"` is an int, `"1.5"` is
  not; `missing` maps to `CONFIG_KEY_MISSING`, `extra_forbidden` to `CONFIG_KEY_UNEXPECTED` (3005),
  any other error to `CONFIG_VALUE_INVALID`.

## ADR-004 — MP3 playback with QtMultimedia

- Status: superseded by ADR-045 (miniaudio, 2026-11-12); accepted at phase 2.
- Context: play MP3 of any size, in a loop or N times, with volume, while the app is in the
  background.
- Decision: `QMediaPlayer` + `QAudioOutput` from PySide6 (`PySide6-Addons`, already installed by the
  `pyside6` package). It streams files, supports `setLoops` and an infinite loop constant, and runs
  on Qt's event loop. No extra dependency.
- Alternatives: `pygame-ce` mixer (SDL, large, own event loop), `just_playback`/miniaudio (small,
  less known), `playsound` (unmaintained, no volume or loop control).
- Consequences: the audio adapter lives in `infrastructure/qt/`; the frozen build must include the
  multimedia plugins (verified in phase 2 acceptance).
- Verification (phase 2, 2026-11-07): `scripts/build.py` bundles
  `PySide6/plugins/multimedia/ffmpegmediaplugin.dll` and `assets/sounds`; the frozen self-check now
  fails when MP3 cannot be decoded or the default sound is missing, and it passed. Sound heard in the
  frozen build: manual check at the phase 2 review.

## ADR-005 — Atomic save procedure

- Status: accepted (phase 1).
- Brief: temporary file, rename the old file to backup, rename the new file.
- Decision: write and `fsync` the temporary file, verify its hash, copy the current file to `.bak`,
  then `os.replace(tmp, current)`. The main file therefore always exists and is either the old or
  the new complete version. `os.replace` is retried on `PermissionError` (antivirus, indexer, sync
  clients lock files on Windows).
- Consequences: one file copy per save (small files); recovery logic handles leftover `.tmp`.

## ADR-006 — Synchronous in-memory use cases, one writer thread

- Status: accepted.
- Decision: all use cases run on the UI thread against an in-memory `UserDataStore` (fast); saves
  are debounced and executed by a single `ThreadPoolExecutor(max_workers=1)` on immutable snapshots;
  results return through a queued Qt signal. Flush on quit with a timeout.
- Consequences: no locks in business code; the UI never waits for the disk; at most
  `storage.save_debounce_ms` of changes can be lost on a hard crash (superseded by the amendment).
- Amendment (phase 1, owner decision 2026-11-06): the debounce is trailing with a maximum delay
  (ADR-029). At most `storage.save_max_delay_ms` of changes can be lost on a hard crash. Startup
  writes also run on the writer thread (ADR-028).

## ADR-007 — Single instance with QLockFile and QLocalServer

- Status: accepted (phase 0).
- Context: a `QLocalServer` alone is racy on Windows (two processes started together can both
  listen).
- Decision: `QLockFile` (per user, stale-lock aware) decides exclusivity; `QLocalServer` only carries
  the "show yourself" request from the second process. Windows may refuse to steal focus: the first
  instance then flashes its taskbar button.

## ADR-008 — pytest instead of unittest

- Status: accepted.
- Context: the brief lists pytest as a dependency but the pre-commit command used
  `python -m unittest discover`, which cannot run pytest-style tests, fixtures or `pytest-qt`.
- Decision: pytest + pytest-cov + pytest-qt; per-layer thresholds enforced by
  `scripts/coverage_gate.py` because coverage.py only supports one global `fail_under`.

## ADR-009 — Two ini files with distinct roles

- Status: accepted.
- Decision: `concentrator.ini` holds application constants (shipped, next to the exe, read-only at
  runtime, validated into `AppConfig`, missing key = explicit startup error); `ui-state.ini`
  (`QSettings`, `IniFormat`, `%APPDATA%`) holds Qt-only state and the remembered data file path.
- Consequences: tunables change without redeploying; there is no hidden code default that silently
  diverges from the ini.

## ADR-010 — Integer enums with UNKNOWN and UNSET

- Status: accepted.
- Decision: `BaseIntEnum(IntEnum)` with `UNKNOWN=-1`, `UNSET=0`; values explicit, never renumbered
  or reused; `parse()` maps unrecognized integers to `UNKNOWN` so a file written by a newer version
  degrades into a rules error instead of a crash.
- Trade-off: integers make the JSON5 file less self-explanatory than names; accepted for
  stability.

## ADR-011 — Timer state machine clarifications

- Status: accepted, owner decision (2026-11-07, phase 2 plan review), except the sleep behaviour,
  checked by the phase 2 manual test.
- Decisions on gaps in the brief: a PAUSED state exists (Edit, Reset enabled, Resume); the
  "finished" state shows three buttons (Restart, OK, Snooze 5 min); a duration edited while running
  applies at the next start; favorites start the timer only from IDLE; remaining time is computed
  from the monotonic clock (behaviour after Windows sleep checked manually in phase 2); a running
  countdown is not restored after an app restart.
- Amendment (phase 2): "Restart automatically" applies after an automatic stop only (owner
  confirmation); the quit question says that a countdown in progress is lost (ADR-038).

## ADR-012 — Business copy and technical copy

- Status: accepted.
- Decision: `copy_business` = duplicate with new id, new timestamps, history restarted with a
  `COPIED_FROM` event, stored. `copy_technical` = exact clone (same id, timestamps, history), never
  inserted in the store; used for export, backup and as an undo or `is_dirty` baseline. With
  immutable entities, a technical copy is cheap.

## ADR-013 — Focus queue items always reference tasks

- Status: superseded by ADR-046 (the focus queue is removed, 2026-11-25); accepted at phase 7.
- Decision: the quick TODO list holds references to tasks; quick-add creates a real task in the
  quick-add list (Inbox by default). One completion path, one history, recurring tasks handled.

## ADR-014 — Links detected in task text, clickable, never checked

- Status: accepted, owner decision (2026-11-06).
- Decision: URLs (schemes from `links.url_schemes`) and Windows paths on any drive (`C:`, `D:`,
  `E:` ...) or UNC are detected in the text (whole-line rule for paths with spaces), normalized with
  `/` when the task is saved, and rendered as hyperlinks. A click hands the target straight to
  `QDesktopServices.openUrl`, like a double-click in Explorer. No existence, reachability or
  file-type check, no confirmation: if the target does not exist or fails, the user is responsible.
- Only Qt's refusal is reported (`LINK_OPEN_FAILED`, WARNING in the log, no dialog), to respect the
  "no silent failure" rule. Logs never contain the link.
- Accepted consequences: a link to an executable runs it; an unreachable network path can make the
  opening slow.
- Alternative kept for the phase 6 review: a dedicated "Links" field in the editor.
- Amendment (phase 6 plan review, owner decision 2026-11-11, ADR-042): no dedicated field. A link is a
  whole line of the text (an optional `- ` bullet and the surrounding spaces aside) that starts with
  `http://` or `https://`, a drive letter followed by `:\` or `:/`, or `\\` or `//` (UNC). Links in the
  middle of a sentence, quoted paths, `file:///` and `ftp` are plain text.

## ADR-015 — Packaging with PyInstaller onedir

- Status: accepted.
- Decision: `--onedir --windowed --noupx`; assets bundled; `concentrator.ini` copied next to the exe
  to stay editable; a self-check run (`CONCENTRATOR_SELF_CHECK=1`) validates the bundle; the
  AppUserModelID is set at startup so the taskbar and notifications show Concentrator.
- Alternatives: `--onefile` (slower start, more antivirus false positives), Nuitka /
  `pyside6-deploy` (compiled, faster start, much longer builds) — possible later.

## ADR-016 — CLAUDE.md imports AGENTS.md

- Status: accepted.
- Context: Claude Code reads `CLAUDE.md`, not `AGENTS.md`.
- Decision: `AGENTS.md` is the single source of truth; `CLAUDE.md` starts with `@AGENTS.md` and only
  adds Claude Code specifics.

## ADR-017 — Tooling adjustments to the initial pyproject

- Status: accepted.
- Changes: project name `concentrato` -> `concentrator` (the build backend looks for a module named
  after the project); `requires-python = ">=3.14,<3.15"` (PySide6 wheels declare `<3.15`); `LICENSE`
  file added (`license-files` requires it); invalid `TODO :: TODO` classifier replaced; ruff also
  lints `tests/` and `scripts/`; rule families added: `ARG`, `DOC`, `DTZ`, `INP`, `PGH`, `PT`,
  `SLF`, `T20`; absolute imports only; basedpyright `pythonPlatform = "Windows"`,
  `reportImplicitOverride`, ignore-comment hygiene; pytest `filterwarnings = ["error"]`;
  `[project.gui-scripts]` entry point without console.
- Amendment (phase 0, owner decision 2026-11-06): ruff 0.17 (preview) adds `rule-codes-in-selectors`,
  which rejects rule codes in `per-file-ignores`, and `noqa-comments`, which replaces `# noqa` with
  `# ruff: ignore[...]`. `pyproject.toml` is removed from ruff's `include` (the codes stay as
  written); `AGENTS.md` rule 14 now names `# ruff: ignore[...]`.
- Amendment (phase 0): `.gitattributes` forces LF on checkout (`* text=auto eol=lf`, binary assets
  excluded), because Git for Windows defaults to `core.autocrlf=true` and ruff formats with LF.

## ADR-018 — Localization details

- Status: accepted.
- Decisions: plain JSON catalogs with dotted keys; dialog buttons use catalog texts so Qt's compiled
  `.qm` translations are not needed; French plural rule (0 and 1 singular); date formats in the
  catalogs, no `locale` module; log messages stay English.

## ADR-019 — Sorting and filtering in presenters

- Status: accepted.
- Decision: presenters filter and sort the in-memory collections and send ready rows to a generic
  `SnapshotTableModel`; no `QSortFilterProxyModel`. Testable without Qt, fast enough for thousands
  of rows.

## ADR-020 — Main window without QMainWindow

- Status: accepted.
- Context: the module bar must span the full height, while the status bar sits under the content.
  `QMainWindow`'s status bar always spans the full width.
- Decision: a top-level `QWidget` with `QHBoxLayout[module bar, QVBoxLayout[pages, status bar]]`.

## ADR-021 — EventBus isolates failing handlers

- Status: accepted (phase 0), owner decision (2026-11-06).
- Context: the phase 0 spec requires that a failing event handler does not stop the other
  handlers, while `AGENTS.md` rule 4 allowed `except Exception` only in the global exception hooks.
- Decision: `EventBus` dispatch catches `Exception` around each handler call, logs it with
  `logger.exception` (ERROR with traceback) and forwards it to `ErrorReporterPort`, the same
  reporter the global hooks use, so the user sees the error dialog. Rule 4 lists exactly two
  places allowed to catch `Exception`: the global exception hooks and `EventBus` dispatch.
- Consequences: a buggy subscriber cannot break unrelated features and its failure is never
  silent. `BaseException` subclasses (`KeyboardInterrupt`, `SystemExit`) still propagate.

## ADR-022 — Layout state through LayoutStateKeeper

- Status: accepted (phase 0), owner decision (2026-11-06).
- Context: Qt layout blobs (window geometry, splitter and header states) must be persisted in
  `ui-state.ini`, but `ui` may not import `application.ports.ViewPreferencesPort`, and the layout is
  not the business of `ShellPresenter`.
- Decision: a reusable presentation component, `presentation/common/layout_state_keeper.py`
  (`load(key) -> str | None`, `save(key, value)`), backed by `ViewPreferencesPort`. Keys are `Final`
  constants in `presentation/common/layout_keys.py`, all prefixed `layout/`; phase 4 "Reset layout"
  removes `layout/*` only, and other UI state (`storage/data_file_path`) never uses that prefix. Qt
  blobs cross the presentation layer as opaque base64 strings: the window encodes them, exports them
  on close (not on every resize) and restores them once before `show()`. A base64 decoding failure or
  a `restoreGeometry` / `restoreState` returning `False` falls back to the ini defaults and logs a
  WARNING. `ui-state.ini` is accessed only through `ViewPreferencesPort` (`AGENTS.md` §7.3, §8.5).
- Consequences: one layout mechanism for every window, page and table (phase 5 header state uses
  it); layout reset is a prefix removal.

## ADR-023 — Action-scoped rendering and action label keys

- Status: accepted (phase 0), owner decision (2026-11-06).
- Context: snapshot equality skips the render, not the build. Rebuilding every section on each
  busy/release transition would rebuild, from phase 5 on, a 2,000-row table snapshot (up to 100 ms)
  twice on every click anywhere. Separately, the phase 0 spec listed `shell.module.*` keys for the
  module buttons, which would duplicate the action labels.
- Decision: `ActionGate` requests only the sections bound to the action, from an explicit mapping in
  `presentation/common/action_sections.py`; a test checks that every `ActionIdEnum` member is mapped.
  `RenderCoordinator.request_all()` is reserved for language changes and data file switches. The key
  `action.<name_lowercase>` (optional `.tooltip`) is the single source of labels for controls bound to
  an action; the module buttons therefore use `action.shell_show_*` instead of `shell.module.*`.
  State-specific texts that are not action labels keep their own keys. `TranslatorPort.has(key)`
  supports the optional tooltip.
- Consequences: a new action must be added to the mapping (enforced by test); the catalog test checks
  one label per action.

## ADR-024 — Startup failure modes and self-check

- Status: accepted (phase 0).
- Decisions:
  - A broken `concentrator.ini` is reported before logging and catalogs exist, in a plain English
    `QMessageBox` naming the file, the error codes and the keys; exit code 1. Its texts are `Final`
    constants in `bootstrap/startup_errors.py` and are the only literal UI texts of the application.
  - The global hooks are installed at step 3 with a `ForwardingErrorReporter`; it forwards to the
    error dialog presenter once the window exists (errors before that are only logged).
  - Single instance: another instance running gives exit code 0 before any window; a lock that cannot
    be created is logged at ERROR and the application runs unguarded (open item for phase 1: two
    instances could then write the same data file).
  - Catalogs that cannot be loaded are logged at ERROR; every text then falls back to its key.
  - `CONCENTRATOR_SELF_CHECK=1` runs steps 1-3 and 5, checks the required assets (ini, catalogs,
    application and module icons), the Qt SVG image plugin and the rendering of the module icons,
    logs the outcome and exits 0 or 1 without a window. With a broken ini it exits 1 without dialog
    (logging is not configured yet).
- Consequences: `scripts/build.py` validates the frozen bundle with the exit code only; the details
  are in the log.
- Amendment (phase 1): the open item of unguarded mode is closed by ADR-031 (visible warning) and
  ADR-033 (external modification check).

## ADR-025 — Phase 0 naming and tooling details

- Status: accepted (phase 0).
- Decisions:
  - Panels render with `render_snapshot(snapshot)`: `QWidget.render(target, ...)` already exists for
    painting, and overriding it with another signature breaks type checking and Liskov substitution.
  - Pages live in `ui/windows/*_page.py` (window tier); `*_page.py` is added to the ui naming list.
  - The ui cannot import `AppConfig`: the window receives `presentation.shell.ShellLayout`, built by
    bootstrap from the `[ui]` section.
  - `scripts/build.py` runs `python -m PyInstaller` in a subprocess instead of calling
    `PyInstaller.__main__.run`: PyInstaller ships no type information, and strict type checking would
    need suppressions.
  - The catalog test checks every plain string literal of `presentation/` and `ui/` that looks like a
    key of a catalog family; keys built from enums (`error.<code>`, `action.<action>`) are checked
    member by member.
  - `ValidationResult` carries a `baseline` (`SUCCESS` or `SKIPPED`) so that `skipped()` needs no
    issue and merging follows the worst-severity rule.

## ADR-026 — Two-stage logging startup

- Status: accepted (phase 0), owner decision (2026-11-06).
- Context: the spec configured logging (step 3) before the single-instance decision (step 4), so a
  second launch opened the same rotating log file as the running instance. Rotation renames the file;
  on Windows that fails while another process holds it open, and with `sys.stderr = None` in the
  frozen exe the failure would be lost.
- Decision: logging starts in two stages. `configure_logging` installs the root level, the journal
  ring buffer, the optional stream handler, `captureWarnings` and a `logging.handlers.MemoryHandler`
  without target; it creates no folder and opens no file. Once this process holds the lock,
  `LoggingRuntime.attach_log_file()` creates the `RotatingFileHandler`, flushes the buffered startup
  records into it (oldest first), attaches it and opens the `faulthandler` file. A second launch that
  hands over to the running instance exits without ever opening the log file; its few records live
  only in its memory (and on the console when there is one). In unguarded mode (the lock cannot be
  created) the file is attached as before; phase 1 adds a visible warning for that case. The
  self-check attaches the file right after step 3.
- Consequences: the running instance is the only writer of the log file, so rotation works; the
  diagnostics of a second launch are not kept.

## ADR-027 — Data file startup resolution and recovery

- Status: accepted (phase 1), owner decisions (2026-11-06).
- Context: the phase 1 spec names the startup steps (`READY`, `NEEDS_LOCATION`, `NEEDS_RECOVERY`,
  `FATAL`) without the full matrix. Three cases had no fitting action: a valid main file with a newer
  `.tmp` ("start empty" would be wrong), a remembered file that is missing (a removable or network
  drive may not be connected yet), and a file that is locked or written by a newer version (it must
  never be quarantined).
- Decision:
  - The storage startup runs after the catalogs (phase 0 step 5), not right after step 4, because
    its dialogs are translated. Until the data file is loaded they use the language hint
    `shell/language_hint` of `ui-state.ini` (an ISO code written at every language change, outside
    the `layout/` prefix), else `i18n.default_language`. Once loaded, the data file is the source of
    truth and the hint follows it.
  - `resolve_startup` inspects the main file, `<file>.tmp` and `<file>.bak`:

    | Situation | Step | Actions |
    |---|---|---|
    | no remembered path | `NEEDS_LOCATION` | use the file found at the default location (only if it exists), create at the default location, create elsewhere, open existing, quit |
    | remembered file absent, no valid `.tmp`/`.bak` | `NEEDS_LOCATION` + "file not found" notice | the same, plus Retry; the file is never recreated silently |
    | main valid, valid `.tmp` with a newer `saved_at` | `NEEDS_RECOVERY` | restore the `.tmp`, keep the current file, quit |
    | main valid, otherwise | `READY` | — |
    | main damaged (encoding, syntax, structure or rule errors), or absent with a valid `.tmp`/`.bak` | `NEEDS_RECOVERY` | restore a candidate (newest `saved_at` first, `.tmp` first on a tie), choose another file, start with an empty file, quit; Retry too when the main file is absent |
    | main unreadable (2002) | `FATAL` | Retry, choose another file, quit |
    | main written by a newer version (2009) | `FATAL` | choose another file, quit |

  - Restore quarantines a damaged main first (`<file>.corrupt-YYYYMMDD-HHMMSS`), then writes the
    candidate as the new main through the atomic writer, so the `.bak` being restored is never
    overwritten by the damaged file. Restoring a newer `.tmp` over a valid main is a normal save
    (the main file goes to `.bak`).
  - "Keep the current file" renames the stale `.tmp` to `<file>.tmp.discarded-YYYYMMDD-HHMMSS`;
    otherwise the same question would come back at every start.
  - "Retry" runs the resolution again (a lock released, a drive connected, a file put back).
    Amendment (phase 1 review, 2026-11-07): Retry is also offered when the main file is absent
    but a `.tmp` or `.bak` remains (a file renamed, moved or being restored by a sync client);
    the manual test found it missing. Creating a data file puts aside a leftover `.tmp`/`.bak`, and
    restore refuses a main file that became `FATAL` (ADR-037).
  - Renamed files carry the local date and time. A `FATAL` file is never renamed or written.
  - The remembered path `storage/data_file_path` is written only after a successful open or create.
- Consequences: phase 4 "Use another file" reuses the same inspection for any path.

## ADR-028 — Every user-data write on the writer thread

- Status: accepted (phase 1).
- Context: rule 11 puts every user-data disk write on the single writer thread, and startup writes
  (create, restore, quarantine, discard the `.tmp`) happen before the event loop runs.
- Decision: every write, including the startup ones, is a job of the single writer thread
  (`ThreadPoolExecutor(max_workers=1, thread_name_prefix="writer")`). Debounced saves return through
  `MainThreadDispatcherPort`. Synchronous writes (startup, shutdown flush) block the main thread for at
  most `storage.blocking_write_timeout_ms` (new key) or `storage.shutdown_flush_timeout_ms`, then
  report `STORAGE_FLUSH_TIMEOUT`. A job that raises unexpectedly is read from `future.exception()`
  (no `except Exception`), logged CRITICAL with its traceback, forwarded to `ErrorReporterPort` and
  converted to `STORAGE_WRITE_FAILED`. Reads (load, probe) run on the main thread.
- Consequences: two writes never race on the same file, at startup as well. Amendment (ADR-037):
  shutting the writer down waits for its jobs, so the instance lock is released after the last write.

## ADR-029 — Save debounce with a maximum delay

- Status: accepted (phase 1), owner decision (2026-11-06).
- Decision: each change restarts a `storage.save_debounce_ms` timer; a second timer, started by the
  first unsaved change and never restarted, forces the save after `storage.save_max_delay_ms` even if
  changes keep coming. The configuration rejects `save_max_delay_ms < save_debounce_ms`
  (`CONFIG_VALUE_INVALID`). One save is in flight at a time; if the revision changed meanwhile,
  another save follows. A failed save keeps the data in memory, sets `FAILED` and retries every
  `storage.failed_save_retry_ms`, except for `STORAGE_FILE_CHANGED_EXTERNALLY` (ADR-033).
- Alternatives: a fixed window (one write per period: more writes for a burst of changes); a pure
  trailing debounce (no bound on the delay under continuous changes).
- Consequences: a burst of 20 toggles gives one to three writes; at most `save_max_delay_ms` of
  changes are lost on a hard crash (ADR-006 amendment).

## ADR-030 — Whole-second wall-clock timestamps

- Status: accepted (phase 1), owner decision (2026-11-06).
- Context: the file stores `YYYY-MM-DDTHH:MM:SSZ`. With microseconds in memory, a save and reload
  would change every entity, and an `is_dirty` comparison against reloaded data would always fail.
- Decision: `SystemClock.now_utc()` and `now_local()` drop the microseconds; `monotonic()` keeps full
  precision (timer engine, action gate). `ClockPort.to_local(moment)` converts a UTC instant to local
  time, so presenters format "Saved at" through the port and stay deterministic in tests. The writer
  always writes whole seconds; the reader accepts any ISO 8601 instant and the rules require UTC.
- Consequences: timestamps created in the same second are equal; ordering ties fall back to ids
  (UUIDv7 ids are time-ordered).

## ADR-031 — Visible warning when single-instance protection is off

- Status: accepted (phase 1), owner decision (2026-11-06). Closes the ADR-024 open item.
- Decision: when the instance lock cannot be created (unguarded mode), the user sees a modal warning
  right after the catalogs load, before any data file is opened, and a status bar indicator with an
  explanatory tooltip for the whole session. Nothing is shown when only the local server fails: the
  lock still protects, and that case stays a WARNING in the log. The external modification check
  (ADR-033) also detects the saves of a second instance.

## ADR-032 — Flushing pending changes on close, quit and session end

- Status: accepted (phase 1), owner decisions (2026-11-06).
- Context: the spec asks for "Quit without saving?" / "Retry" when the shutdown flush fails, but
  `aboutToQuit` cannot cancel the quit. On Windows logoff or shutdown, `aboutToQuit` can arrive too
  late, and Qt 6 has no fallback session management that would close the windows first.
- Decision: `MainWindow.closeEvent` asks the shutdown presenter, which flushes synchronously
  (`storage.shutdown_flush_timeout_ms`); on failure it asks "Quit without saving" / "Retry", and
  Retry keeps the window open. `QGuiApplication.commitDataRequest` (session end) and `aboutToQuit`
  (fallback) run the same synchronous flush without dialog when changes are still pending.
- Consequences: a failed save on the normal quit path is never silent; on session end the result
  is only logged. Amendment (ADR-037): the session end flush keeps saving on, in case the session
  end is cancelled.

## ADR-033 — External modification of the data file

- Status: accepted (phase 1), owner decision (2026-11-06).
- Context: JSON5 was chosen so that users read and edit the file (ADR-002; TOML since ADR-035, same
  reason). A hand edit while the
  application runs is therefore an expected case, in guarded mode too; so is the save of a second,
  unguarded instance. A blind save would erase it silently.
- Decision:
  - The file adapter keeps a fingerprint of the main file (size, `mtime_ns`, SHA-256) after each load
    and each save.
  - On the writer thread, right before the `.bak` copy and the replace, it compares the fingerprint
    with the file on disk. Another size is a change. With the same size the SHA-256 decides:
    `mtime_ns` is never trusted to prove the file unchanged, because an edit made within the timestamp
    granularity of the previous save can keep the same value (found by a flaky test during phase 1).
    A sync client or antivirus touching the file without changing it is therefore not a conflict (the
    fingerprint is refreshed). The cost is one read and hash of the file per save, on the writer
    thread.
  - If the content changed, nothing is written (the verified `.tmp` is deleted) and the save fails
    with `STORAGE_FILE_CHANGED_EXTERNALLY` (2021). The save state is `FAILED` without automatic retry;
    later changes in Concentrator stay in memory and no save is attempted until the user decides.
  - A dialog asks: "Reload the file (changes made in Concentrator since the last save are lost)" or
    "Keep Concentrator's version (overwrite the file)". Reload runs the read pipeline; a damaged file
    shows the field-level errors and asks again. Keep saves once without the check; that save copies
    the externally changed file to `.bak` (step 3) before replacing it. Escape keeps Concentrator's
    version.
  - A main file deleted while the application runs is not a conflict: the next save recreates it and
    logs a WARNING.
- Accepted limit: a change made between the check and `os.replace` (milliseconds) is not detected.
- Amendment (ADR-037): "Keep Concentrator's version" holds until a save succeeds, and the close
  flush does not trigger this dialog on top of the shutdown question.

## ADR-034 — Phase 1 persistence details

- Status: accepted (phase 1).
- Decisions:
  - Duplicate keys are rejected (`json5.loads(allow_duplicate_keys=False)`) with
    `STORAGE_DUPLICATE_KEY` (2020, parameter `key`): by default `json5` keeps the last value silently.
    Codes 2018 and 2019 stay reserved for phase 4. Superseded by ADR-035: TOML forbids duplicate keys,
    they are syntax errors (2004) and 2020 is retired.
  - The reader accepts a leading UTF-8 BOM (some editors add one); the writer never writes one.
  - `schema_version` is checked before pydantic runs, so a file written by a newer version reports
    `STORAGE_SCHEMA_VERSION_UNSUPPORTED` rather than a list of unexpected fields.
  - `domain/common/entity_collection.py` provides `EntityCollection[E]` (tuple plus id index and the
    shared operations); every `*Collection` subclasses it. Entities that support `copy_business`
    implement the `BusinessCopyable` protocol (`business_copy(new_id, now)`).
  - `DialogPort.warn(title, message, button_text)` shows a warning message.
  - The self-check also round-trips an in-memory `UserData` through codec, schemas and mappers (no
    file written), so a bundle missing `json5` or `pydantic` pieces fails the build (`tomllib` since
    ADR-035).
  - Daily backups are named `<stem>-YYYY-MM-DD.json5` (`.toml` since ADR-035; local date of the save). Retention deletes only
    files of the backup folder whose name matches that pattern exactly for the current file's stem;
    any other file is left alone.
  - New `[storage]` keys beyond the spec: `save_max_delay_ms` (ADR-029) and
    `blocking_write_timeout_ms` (ADR-028).
- Decided during the build (approved at the phase 1 review, 2026-11-07):
  - `UserDataFilePort.load`, `create` and `restore` return `StoredUserData` (the data and the file's
    `saved_at`) instead of a bare `UserData`, so the status bar shows when the file was last saved.
    The port also has a blocking `save(...)` (the shutdown flush needs the outcome while the main
    thread waits, ADR-032) and `discard_temporary(path)` (ADR-027).
  - The generic store is `StoreCollectionReader[E]` / `StoreCollectionWriter[E]` (one type parameter,
    as `AGENTS.md` section 6.2 writes it), working on `EntityCollection[E]` through a
    `CollectionSlot[E]`. The spec's `[E, C]` cannot be typed: a type parameter bound cannot refer to
    another one ("TypeVar bound type cannot be generic"). `EntityCollection` operations return
    `Self`, so the concrete collection survives, and an aggregate port may narrow `all_items()`.
  - The status bar has its own `StatusBarPresenter`; `ShellPresenter` keeps the module bar and title.
    `LanguageSwitcher` is the single place that changes the UI language (settings, translator,
    startup hint, full re-render).
  - The shutdown questions use a dialog service without parent: the shutdown presenter is built
    before the main window it guards. Superseded by ADR-036: the presenter receives a dialog service
    parented to the main window once the window exists.
  - The catalog key scan accepts the base of a plural key (`storage.issue.more`) when both
    `<base>.one` and `<base>.other` exist.

## ADR-035 — TOML with literal strings for the user data file

- Status: accepted, owner decisions (2026-11-07), including the quoting fallback and the
  `furryp.json` change. Supersedes ADR-002.
- Context: the phase 1 benchmark measured the `json5` decoder at 0.13 to 0.17 MB/s: 20.7 s to read
  1,000 tasks with 20 history events each (2.68 MB). ADR-002 allowed only a faster JSON5 decoder; the
  owner chose another format. TOML literal strings (`'...'`) have no escape sequences, so paths, URLs,
  backslashes and double quotes in user text are written exactly as typed.
- Decision:
  - The data file is TOML 1.0, UTF-8 without BOM, LF, extension `.toml`; the default is
    `%APPDATA%/Concentrator/concentrator.toml`. Side files keep their patterns: `<file>.tmp`,
    `<file>.bak`, `<file>.corrupt-YYYYMMDD-HHMMSS`, `<file>.tmp.discarded-YYYYMMDD-HHMMSS`, daily copies
    `<stem>-YYYY-MM-DD.toml`.
  - Reading uses the standard library `tomllib` (TOML 1.0). Writing uses our own emitter in
    `toml_codec.py`, the only module that imports `tomllib`. No dependency is added and `json5` is
    removed. `tomli-w` writes only `"..."` strings; `tomlkit` is a style-preserving document model, a
    dependency, and leaves the choice of quotes to the caller.
  - Quoting (TOML 1.0 literal strings cannot contain `'`, a newline or a control character):
    1. `'...'` by default;
    2. `'''...'''` when the value contains `'` (`'''Voir l'arborescence'''`): still one line, still no
       escapes;
    3. `"..."` with escapes only when the value contains `'''` or a control character other than tab.
       Multi-line text is stored as arrays of lines and paths and URLs are single-line, so this case
       is rare.
    The owner asked for single quotes everywhere and approved cases 2 and 3: they are the only ways to
    keep such values intact.
  - Layout written by the emitter: the header comment; the root keys whose values are scalars or empty
    arrays (TOML puts them before any table header); then, in schema order, one `[section]` per object
    and one `[[section]]` per element of a collection. Inside a table, a nested object is an inline
    table `{ key = value }` on one line (its arrays too); other arrays have one element per line and a
    trailing comma. Keys are bare snake_case words. Enums are integers, booleans `true`/`false`,
    timestamps and dates quoted strings (`'2026-11-06T16:44:03Z'`, `'2026-11-10'`).
  - TOML has no `null`: an optional value that is not set is an absent key (the writer omits `None`,
    the schemas give optional fields the default `None`). An empty collection is `key = []`.
  - Read pipeline: text -> leading BOM removed (`tomllib` rejects it) -> `tomllib.loads` -> schema
    version check -> native TOML dates and times, typed by hand (`due_date = 2026-11-10`), turned into
    ISO text -> `json.dumps` -> `model_validate_json` (strict JSON mode, unchanged) -> mapper -> rules.
    The next save writes those values quoted.
  - Errors: `tomllib.TOMLDecodeError` -> `STORAGE_SYNTAX_INVALID` (2004) with `line` and `column`
    (`lineno` and `colno`, Python 3.14). TOML forbids duplicate keys and `tomllib` reports them as
    syntax errors without naming the key, so `STORAGE_DUPLICATE_KEY` (2020) is retired; 2020 is never
    reused.
  - Tests round-trip every quoting case through `tomllib`: apostrophes at either end, `''`, `'''`,
    tab, newline, CR, NUL, DEL, backslashes, double quotes, non-ASCII text, emoji, a BOM inside a value.
  - No migration and `schema_version` stays 1: Concentrator is not released, and no JSON5 data file
    exists outside development.
  - `furryp.json` (change approved by the owner): the six contracts that forbid `json5` forbid
    `tomllib` instead, and `json5-only-in-persistence` becomes
    `tomllib-only-in-persistence`. `tomllib` is in the standard library, so without these contracts
    any layer could import it.
- Measurement (`scripts/bench_storage.py`, 1,000 tasks x 20 history events, 4 lines of text each):
  the TOML file is 1.74 MB; `TomlCodec.decode` takes 0.34 s (5.1 MB/s), the whole read pipeline with
  pydantic 0.39 s, `TomlCodec.encode` 0.13 s and the whole write pipeline 0.15 s. The same data as
  JSON5 (2.68 MB) takes 20.7 s to read with `json5.loads`. The phase 8 startup target (2 s) is within
  reach.
- Benchmark volume (owner decision): 1,000 tasks are enough. `scripts/bench_storage.py --tasks 1000`
  (20 history events per task) replaces the 5 MB document, and the phase 5 and phase 8 checks use
  1,000 tasks.
- Alternatives: a compiled JSON5 decoder (the ADR-002 remedy: one more dependency, quotes and
  escapes unchanged); plain JSON (escaped quotes and backslashes, no comments); SQLite (not readable
  by hand).
- Consequences: no dependency for the file format; hand-written comments are still lost at the next
  save (the header says so); the file is about a third smaller than the JSON5 one; specs, `AGENTS.md`,
  `concentrator.ini`, the catalogs (file dialog filter), `.gitignore` and `USAGE.md` follow the new
  extension.

## ADR-036 — Modal dialogs over the main window

- Status: accepted, owner decisions (2026-11-07). Supersedes the "dialogs without parent" item of
  ADR-034.
- Context: the shutdown questions opened centered on the screen, without parent. The owner set one
  rule for every dialog.
- Decision:
  - Every modal dialog opened while the main window exists (messages, questions, file pickers, the
    unexpected error dialog, the forms of later phases) goes through one `ModalHost` in `ui/support/`:
    1. A dimming layer covers the whole client area of the main window (module bar, pages, status
       bar) while the dialog is open: the palette's shadow color (black) at
       `ui.dialog_overlay_opacity_percent` (new ini key, 0..50, default 10, i.e. 10 % darker). It
       follows the window's resizes.
    2. The dialog opens centered on the main window (Qt centers a dialog on its parent; the host never
       moves a dialog before it is visible, which would cancel that).
    3. The dialog cannot leave the main window's frame. On Windows, every move of the dialog (title
       bar drag, keyboard, another monitor) is clamped before it happens, in `WM_WINDOWPOSCHANGING`,
       seen by a native event filter (`ctypes`, `ui/support/`); Qt does not hand `WM_MOVING` to the
       filters. The rectangles are the native ones (`GetWindowRect`, physical pixels), so mixed
       display scaling stays consistent. When the main window moves or is resized, the dialog is
       moved back inside. Along an axis where the dialog is larger than the window, it stays
       centered. Off Windows (the `offscreen` tests), a dialog is moved back right after its `Move`
       event.
    4. A minimized main window is restored before the dialog opens.
  - The shutdown presenter receives its dialog service after the main window is built (`attach`), as
    the error and external change presenters already do.
  - Limit: the title bar of the main window is drawn by Windows and is not dimmed.
  - Dialogs shown before the main window exists (configuration error, unguarded instance
    warning, first-run and recovery dialogs and their messages and pickers) have no window to dim or
    to stay in; they open centered on the screen.
  - The Windows file picker (native `IFileDialog`) stays. It is its own window: it gets the dimming
    layer, but Windows places it and lets it move freely. Qt's own file dialog (`DontUseNativeDialog`)
    would obey the rule but loses the Explorer navigation pane (Quick access, OneDrive, network
    locations), so it was rejected.
- Consequences: one code path for every dialog; a Windows-specific native event filter with a
  portable fallback; manual checks at each phase review (dimming, centering, dragging to the edges,
  display scaling).

## ADR-037 — Fixes from the phase 1 code review

- Status: accepted (2026-11-07), owner approval of the review recommendations. Amends ADR-027,
  ADR-028, ADR-032 and ADR-033.
- Context: a code review of the accepted phase 1 (`phase-0-accepted..phase-1-accepted`) found 14
  defects, three of them silent losses of changes. Each fix started with a failing test.
- Decisions:
  - Session end (ADR-032): the `commitDataRequest` flush no longer stops saving, because another
    application can cancel the session end and Concentrator then keeps running. `aboutToQuit` still
    flushes and stops saving.
  - Overwrite choice (ADR-033): "Keep Concentrator's version", from the conflict dialog or from the
    shutdown question, clears the conflict and holds until a save succeeds; a transient failure is
    retried with the overwrite, never asked again. A failed save with a change waiting keeps the
    `storage.failed_save_retry_ms` delay.
  - Close flush: the statuses it publishes carry `interactive_shutdown`, and the external
    modification dialog leaves them to the shutdown question (no stacked questions). A conflict found
    by the session end flush is still asked if the session goes on.
  - Creating a data file (first launch, "Start with an empty file"; ADR-027) puts aside a `.tmp` or
    `.bak` left at that path (`<file>.tmp.discarded-YYYYMMDD-HHMMSS`,
    `<file>.bak.discarded-YYYYMMDD-HHMMSS`); if one cannot be renamed, nothing is written.
  - Restore never renames a main file that became unreadable or newer-version after the probe
    (ADR-027: a `FATAL` file is never renamed or written).
  - A valid `.tmp` with the same `saved_at` as the main file (whole seconds, ADR-030) is offered when
    its data differs.
  - Startup reads the `.bak` only when the main file is not valid (`FileStateEnum.NOT_INSPECTED`, new
    value 4), so a normal start parses the data once.
  - TOML keys (ADR-035) are bare, `'...'` or `"..."`; never `'''...'''`, which TOML forbids for keys.
  - `WriterThread.shutdown` waits for the queued jobs, so the instance lock is released after the
    last write (ADR-028); the interpreter waited for the thread at exit anyway.
  - A second launch while a startup dialog is open brings that dialog to the front.
  - The save picker no longer asks whether to replace an existing file; creating the data file
    refuses an existing path with its own message.
  - The minimum width and the spacing of the first-run and recovery dialogs come from
    `ui.startup_dialog_min_width_px` (560) and `ui.dialog_spacing_px` (10).
- Not changed: errors raised during the startup dialogs are still only logged (ADR-024).

## ADR-038 — Phase 2 timer decisions

- Status: accepted, owner decisions at the phase 2 plan review (2026-11-07); the items "decided during
  the build" are to be approved at the phase 2 review.
- Context: the phase 2 spec left the sound assets, the notification rule, the close behaviour and the
  double-click protection open, and parts of it conflict with the `furryp` layer contracts.
- Owner decisions (2026-11-07):
  1. **Built-in sounds.** The owner provided five MP3 files named `alarm-<author>-<title>.mp3` (one by
     lesiakower, four by Universfield) and confirmed that their license allows their use in this
     personal project without commercial use. They keep their names (the spec's `alarm-classic` and
     `alarm-soft` are not used); `timer.default_sound` is `alarm-lesiakower-reverby-notification-sound`.
     `assets/sounds/SOURCES.md` names the authors; `AGENTS.md` section 3 no longer requires CC0.
  2. **Notification rule.** The Windows notification and the flashing taskbar button come only when no
     Concentrator window is active (`QGuiApplication.applicationState()`, so an open dialog of
     Concentrator counts as active). With the Journal page shown and the window active, the alarm
     plays, the digits blink and the Focus button is highlighted, without notification. The phase 2
     acceptance criterion and manual step 1 are amended accordingly.
  3. **Alarm while the edit dialog is open:** no special handling; the user closes the dialog to stop
     the alarm, and the automatic stop still applies.
  4. **Closing quits, after a question.** The close button, Alt+F4 and "Quit" in the notification
     area menu ask "Do you want to quit Concentrator?" (with "The countdown in progress will be lost."
     when the timer is not idle); Escape keeps Concentrator open. Then the pending changes are flushed
     as before (ADR-032). The notification area icon does not keep Concentrator running. Once Windows
     announced the end of the session (`commitDataRequest`), nothing is asked: Qt 6 closes the windows
     itself after `WM_ENDSESSION`, and the changes were flushed already.
  5. **Cooldown per button.** A click on an enabled button always counts; the second click of a double
     click is not swallowed. The cooldown (`ui.action_cooldown_ms`) belongs to the clicked button: the
     actions of the three timer buttons form one group in `ActionGate`
     (`presentation/common/action_groups.py`), so after Start the same button, now Pause, stays
     disabled for the cooldown. The spec test "a double click on Start performs one start" is read as
     two clicks within the cooldown.
  6. **Files without `[timer]`** (written in phase 1) are completed from the `concentrator.ini` defaults
     when they are opened or reloaded, and saved (`UserDataDefaults`, `UserDataSessionPort.apply`).
  7. **`timer.min_auto_stop_seconds`** (new ini key, 5) replaces the "5" written in the spec.
  8. **Sound fallback chain.** `SoundPlayerPort.play` takes a `SoundPlayback` (candidate files, volume,
     loops) instead of `(sound, volume, loops)`. `AlarmCoordinator` resolves the chosen sound, then
     `timer.default_sound`, through `SoundCatalogPort` (WARNING for a missing file, without its path);
     `QtSoundPlayer` tries the next file when Qt reports an error while playing, then beeps.
- Decided during the build (please approve):
  1. **The notification area icon belongs to the ui.** The spec puts it in `QtAttention`, which would
     have to render the shell snapshot, but `infrastructure` may not import `presentation`.
     `ui/panels/tray_panel.py` owns the `QSystemTrayIcon` and its Show/Quit menu (`TRAY` section,
     `TrayPresenter`); bootstrap hands the icon to `QtAttention` for the messages. A click on the icon
     or on a notification shows the window.
  2. **`AttentionPort.is_application_active()`** carries the notification rule into the application
     layer, so it is tested with a fake.
  3. **Integer monotonic milliseconds** in `TimerSession`: a one-hour run with 100 ms ticks ends exactly
     on time. The wall-clock end ("Ends at 17:52") is computed once when the countdown starts running,
     so the caption never flickers between two minutes.
  4. **`TimerSettings`** is the editable part of `TimerConfig` (duration, sound, volume, plays,
     automatic stop and restart) and the draft of the edit form; the file keeps the flat layout of the
     spec.
  5. **Limits from the ini apply when a file is read** (`UserDataLimits` given to `UserDataCodec`): a
     stored value outside them makes the file invalid, as any rule failure does.
  6. **Edit form sound check.** A stored sound that is missing is a warning under the field (the other
     settings can be saved, the alarm falls back); a newly chosen sound that is missing or cannot be
     decoded blocks Save. The check reads the disk once per sound. "Choose an MP3 file..." is a button
     next to the list; the files chosen while the dialog is open stay in the list.
  7. **Duration limits in error messages** are `HH:MM:SS` texts (`Duration.as_clock_text`).
  8. **Translated literals of every layer are checked**: `AlarmCoordinator` translates the notification
     texts in the application layer, so the catalog test now reads the literal keys passed to `tr()`
     in every layer.
  9. **Wrappers for ports implemented by Qt widgets** (`MainWindowHandle`, `TimerEditWindow`): a
     `QWidget` cannot subclass a `Protocol` (metaclass conflict). `MainWindow` takes its presenters as one
     `MainWindowPresenters` value (argument limit).
  10. **Details:** the engine publishes nothing on its first tick (the startup render shows the idle
      timer); `placeholder.focus.zone2` and its snapshot field are removed (phase 0 review); the edit
      dialog takes the size of its layout (no ini key); the default audio output device is taken at each
      play, so a headset plugged in later is used; the edit dialog snapshot is built by `TimerEditView`
      (file size limits).
- Consequences: the bundle grows from 124 MB to 146 MB (FFmpeg multimedia plugin); every later dialog
  with a button whose action changes should join a group; phase 3 reuses the sound player, the
  catalog, the duration input and the completion of missing sections.
- Amendment (phase 2 review, owner decisions 2026-11-09): the items "decided during the build" are
  approved, and the open questions of the first review report take their defaults (the ini limits stay
  strict when a file is read; `SOURCES.md` keeps the authors only), except:
  1. **Nothing in the notification area.** No notification area icon (the `TrayPanel`, `TrayPresenter`,
     the Show/Quit menu, `TRAY_SHOW`, `TRAY_QUIT` and the `TRAY` section are removed) and no Windows
     notification: Qt shows those only through a notification area icon. When the timer rings unseen,
     the sound plays and the taskbar button flashes. `AttentionPort.notify`,
     `NOTIFICATION_UNAVAILABLE` (7204, retired, never reused) and `timer.notification_duration_ms` are
     removed; `ActionIdEnum` values 27 and 28 and `RenderSectionEnum` value 7 are never reused. Owner
     decision 2 and build item 1 above are superseded; the quit question remains on the close button.
  2. **Cancel closes the edit dialog without asking**, and the changes are discarded. Escape and the
     close button of the dialog behave the same way (agent's reading of the decision, to confirm).
     `AGENTS.md` section 8.4 notes the exception.
  3. One commit for the review changes, across layers.
  The owner also added `assets/sounds/alarm-notification-alert.mp3` (labelled "Notification alert" /
  "Alerte de notification"; no author in its name).

## ADR-039 — Phase 3 favorites and hourly chime decisions

- Status: accepted, owner decisions at the phase 3 plan review (2026-11-09: "Suit tes
  recommandations"); the items "decided during the build" are to be approved at the phase 3 review.
- Context: the phase 3 spec leaves the chime sound, the close behaviour of the new dialogs, the draft
  of a new favorite and the chime during an alarm open, and writes the label limit as a literal.
- Owner decisions (2026-11-09):
  1. **Renamed built-in sounds.** The owner replaced the phase 2 files with `alarm.mp3`, `beep.mp3`,
     `chime.mp3`, `notification.mp3` and `soft.mp3` (same license, ADR-038). `timer.default_sound` is
     `alarm` and `chime.default_sound` is `chime`; the catalogs label the new names. One list of
     built-in sounds serves the alarm and the chime. A data file that still names an old built-in sound
     plays the default sound (fallback chain of ADR-038) and the dialog shows "The sound file was not
     found." under Sound.
  2. **The favorite and chime dialogs close without asking**, like the timer dialog (Cancel, Escape and
     the close button). This answers the open questions 1 and 2 of the phase 2 review; `AGENTS.md`
     section 8.4 now names the three edit dialogs.
  3. **"Add..." opens a draft** with an empty label and the duration of the timer; Save is enabled as
     soon as the draft is valid, without a change. An existing favorite needs a change, as other forms.
  4. **The context menu of a favorite** (Edit, Move earlier, Move later, Delete) is available in every
     timer state; only the one-click start is disabled outside `IDLE`.
  5. **An hour that starts while the timer rings is skipped** (INFO in the log), even if the alarm stops
     within the trigger window; a chime already playing is not cut when the alarm starts.
  6. **One click on a favorite sets the duration and starts** (spec review question 1), and the default
     chime hours stay 08:00 to 20:00 (spec review question 2).
  7. **`timer.max_preset_label_length`** (new ini key, 40) replaces the "40" written in the spec, and
     the chime dialog has its own "Choose an MP3 file..." action (`CHIME_SOUND_CHOOSE_FILE`, 42).
- Decided during the build (please approve):
  1. **Favorite positions.** `TimerPresetsCollection.ordered()` gives the display order; the stored order
     of the items is not used. `moved(preset_id, offset, now)` takes the change instant (the moved
     favorites get a new `updated_at`) and renumbers the positions `0, 1, 2...`, so gaps left by deleted
     favorites disappear at the next move. A move at an end is skipped. The file lists the favorites
     in position order.
  2. **Seeding.** A file without the `timer_presets` key gets the favorites of
     `timer.default_presets_minutes`; `timer_presets = []` (every favorite deleted) stays empty.
  3. **Strict limits on read**, as in phase 2: a file with more than `timer.max_presets` favorites, a
     label longer than `timer.max_preset_label_length`, two favorites with the same duration or two
     with the same id is invalid. Lowering a limit in the ini can therefore make a file invalid.
  4. **`TimerLimits` carries the favorite limits** (`max_presets`, `max_preset_label_length`) next to the
     duration range they share, instead of a separate limits class.
  5. **`apply_and_start` goes through `TimerCommands.start_with_duration`**, which checks `IDLE` before
     storing the duration, so a refused click leaves the configuration unchanged.
  6. **`TimerPresetReaderPort` is typed with `TimerPresetsCollection`**: `DataResult` is invariant, so
     the port cannot narrow `EntityReaderPort`; the store adapter composes the generic
     `StoreCollectionReader`. The writer is the generic `StoreCollectionWriter`.
  7. **`HourlyChime` holds `enabled` and `ChimeSettings`** (sound, volume, hours), like `TimerConfig` and
     `TimerSettings`; the file keeps the flat layout of the spec. `ChimeQueries` falls back to the ini
     defaults if the chime cannot be read; `ChimeDefaults` reads `[chime]`.
  8. **Chime window.** The chime of `H` plays while the local time is at most
     `chime.trigger_window_seconds` after `H:00:00`, once per local (date, hour); only the last handled
     hour is remembered. When the clocks go back, the repeated hour has the same (date, hour) and does
     not chime twice; when they go forward, the next existing hour chimes. Switching the chime on during
     the window still chimes that hour. The service runs after the timer engine on the ticker, so a
     countdown that ends at `H:00:00` rings before the chime is checked.
  9. **Shared code.** The chosen-then-default sound chain (`sound_candidates`), the sound list
     (`SoundChoices`), the sound check of a form (`SoundCheck`) and the file picker
     (`pick_sound_file`) serve the alarm and the chime; `EditorDialogPort` replaces
     `TimerEditDialogPort` for the three edit dialogs. The chime dialog shares the preview player.
  10. **Context menu on a disabled favorite.** A disabled Qt button neither handles nor forwards its
      context menu event, but its event filters see it: the favorites panel filters the events of its
      buttons.
  11. **Automatic labels** come from `duration.label.*` catalog keys: whole minutes read `15 min`,
      `2 h` or `1 h 30`; a duration with seconds lists its parts (`1 min 30 s`).
  12. **Details:** the favorite buttons re-render on timer transitions only, not every second; the
      "Add..." button shows the limit message as tooltip when the favorites are full; the delete
      question names the favorite; the special options show the active hours next to the check box;
      `[chime]` is validated at startup (hours 0-23, start before end, window 1-3599 s), and
      `default_presets_minutes` must be unique, within the duration range and at most `max_presets`.
- Consequences: the self-check also requires the default chime sound and round-trips every section;
  later phases add sections the same way (`UserDataDefaults.complete`). The settings page of phase 4
  reuses `ChimeSettingsForm`.
- Amendment (phase 3 review, owner decision 2026-11-09: "Suit tes recommandations pour les
  arbitrages"): the items "decided during the build" are approved and the open questions of the
  review report take their defaults: no automatic translation of the phase 2 sound names (the user
  chooses the sound once; the fallback plays `alarm` meanwhile), the automatic label "1 h 5 s" is kept,
  and the ini limits of the favorites stay strict when a file is read.
- Amendment 2 (phase 3 review, owner decisions 2026-11-09, after testing the build): these supersede
  owner decisions 3 and 4 and build items 1 to 3 above where they differ.
  1. **Favorites stay enabled.** A click on a favorite while a countdown runs, is paused or rings stops
     it (reset, or OK for an alarm) and starts the favorite's duration
     (`TimerCommands.start_with_duration`). The tooltip says the countdown will be replaced.
  2. **The countdown did not move** in the running application: PySide6 does not keep alive the owner
     of a bound method connected to a signal, so the `AppTicker` referenced only by the timer's
     `timeout` connection was collected when `build_shell` returned. The timer never ticked (nor rang,
     nor the chime played) since phase 2. The shell now keeps the ticker and its Qt timer together
     (`Heartbeat`); a test checks that the tick timer still reaches the ticker after garbage collection.
  3. **"Add..." opens empty:** no label and 00:00:00. The inline errors of a new favorite show after the
     first change; Save is enabled once the draft is valid.
  4. **Blocked label characters:** `<`, `>`, `!`, `/` and `\` are refused by `TimerPresetRules`
     (`PRESET_LABEL_CHARACTER_INVALID`, 4104) and by the label field of the favorite dialog.
  5. **No moving favorites:** Move earlier and Move later are removed; a new favorite goes last.
     `ActionIdEnum` values 33 and 34 are retired and never reused.
  6. **Lenient reading of the favorites:** a favorite never makes the data file unusable. A favorite
     whose structure is broken is left out before validation; then a label that breaks a rule is
     cleared, and a favorite with a bad identity or duration, a repeated id or duration, or beyond
     `timer.max_presets` is left out (the first by position win). Labels are cleaned when read. Every
     ignored value is logged at WARNING without the user's text. The other sections stay strict.
  7. A save refused for a reason the favorite form does not check is still only logged (no change).
  8. The duration field, the field message lookup and the action buttons are shared by the dialogs;
     the favorites panel reads the favorites once per render.

## ADR-040 — Phase 4 journal and settings decisions

- Status: accepted, owner decisions at the phase 4 plan review (2026-11-10: "Suit tes
  recommandations"); the items "decided during the build" are to be approved at the phase 4 review.
- Context: the phase 4 spec adds the journal (Menu B) and the settings page (Menu C). It names a
  `notify_when_inactive` setting although ADR-038 removed every Windows notification, writes one
  `save_settings(draft)` use case over two aggregates, and leaves open how the journal badge, the
  filters, the data file actions and a close with unsaved settings behave.
- Owner decisions (2026-11-10):
  1. **`notify_when_inactive`** keeps its name and becomes "Flash the taskbar button when the timer
     rings while Concentrator is in the background" (default on, `settings.default_notify_when_inactive`).
     Off, a ringing timer only plays its sound. No notification is added (ADR-038 stands).
  2. **Closing with unsaved settings** asks one question instead of "Do you want to quit?": Save and
     quit, Quit without saving, or Cancel (Escape).
  3. **Journal filters:** the level toggles and Follow are layout keys (`layout/journal_page/*`), so
     "Reset layout" restores them; the search, Pause and "Clear view" last for the session only.
  4. **Journal detail level** applies when the settings are saved, and when a data file is opened or
     reloaded; `logging.level` of the ini applies until then. No restart.
  5. **The journal badge** shows the number of new ERROR and CRITICAL records, `99+` above 99.
  6. **Move file** does not first write the pending changes to the old file: the old file keeps its
     last saved content, and moving is possible even when the old file was changed outside.
  7. **Spec review questions:** the journal shows the current session only (plus "Open log folder"),
     and About does not list the ini constants.
- Decided during the build (please approve):
  1. **Two writes for one Save.** `SettingsCommands.save_general` stores language, log level and the
     taskbar alert; `ChimeCommands.save(enabled, settings)` stores the chime; each writes once, only
     when its part changed. The presenter calls both (AGENTS.md 6.3: a feature never calls the writer
     of another feature), instead of the single `save_settings(draft)` of the spec. A new language goes
     through `LanguageSwitcher.follow`; the log level through `UserSettingsChangedEvent` and
     `LogLevelApplier`.
  2. **The settings form follows stored values changed elsewhere** (status bar language, chime dialog,
     check box of the special options, another data file): `FormState.rebase` keeps the fields the user
     changed and takes the stored value for the others.
  3. **`UserDataReplacedEvent`** is published when a data file is opened (startup, "Use another file")
     or reloaded after an external change; the log level and the settings form follow it.
  4. **Settings of older files:** `log_level` and `notify_when_inactive` are optional in the schema; a
     file without them takes the `[settings]` defaults (`UserDataLimits.settings`) and gets the keys at
     the next save. New settings are built by `UserDataDefaults.new_settings`.
  5. **"Use another file..."** first resolves unsaved settings (Save / Discard / Cancel), then asks
     Open a file / Create a file / Cancel. It refuses the open file (`STORAGE_TARGET_IS_CURRENT_FILE`,
     2018, paths compared as Windows does) and saves the pending changes synchronously; a failure keeps
     the current file. A file that is not ready runs the recovery dialog of ADR-027 over the main window,
     where Quit becomes **Cancel** (`STARTUP_CANCEL`, 58) and keeps the current file; a missing file
     without side files is reported as not found. A running countdown goes on with the new file.
  6. **"Move file..."** writes the in-memory data with the atomic writer to a path that must not exist
     (`STORAGE_FILE_ALREADY_EXISTS`), reloads it and compares it with the data
     (`STORAGE_MOVE_FAILED`, 2019, on any difference; the written file is left in place), then saves
     there and remembers it. A message names both files.
  7. **`SaveCoordinator` generations:** each `attach` starts a generation and a save result of the
     previous file is ignored. Moving does not reset the session, so a late failure of the old file
     could otherwise stop the saves of the new one (fixed with a failing test first).
  8. **Reset layout** asks first, removes `layout/*` (`ViewPreferencesPort.remove_group`), then the
     window applies its default geometry, splitters and journal columns at once and the journal shows
     every level and follows again. `journal.default_table_ratio_percent` (70) and
     `journal.default_column_widths_px` (time, level, source, thread) are new ini keys for these
     defaults.
  9. **Journal reading:** `JournalPresenter` reads `LogFeedPort.entries_since` on each tick only while
     the page is shown; while hidden it reads `LogFeedPort.error_count()` (a counter of the ring buffer,
     evicted records included) for the badge. The badge counts errors since the journal was last shown,
     or since the start, so startup errors are signalled. Nothing on the tick and render path logs: at
     DEBUG level the journal would feed on itself (tested).
  10. **Journal table:** `SnapshotTableModel` inserts appended rows and, once the buffer is full,
      removes the rows dropped at its head before inserting (the spec only names the append path);
      any other change resets the model and the panel selects the rows of the snapshot again. Rows are
      built once per entry and language and reused, so an unchanged table compares fast. WARNING and
      ERROR rows are bold, ERROR rows use the highlight color of the palette, DEBUG rows the
      placeholder color (no hard-coded color).
  11. **Journal search** applies `journal.search_debounce_ms` after the last key press, matches every
      word of the message or source (case and accents ignored, `TextSearch`), and is retried when the
      previous search is still cooling down; the field is never disabled. Copy (and Ctrl+C) writes the
      selected entries in the log file format, the newest `journal.copy_max_rows` at most; the detail
      pane shows the same full text. Counts next to the level toggles cover the entries of the view
      (after "Clear view", matching the search) whatever their level.
  12. **Ports added:** `LoggingControlPort`, `LinkOpenerPort.open_folder(path, create_missing=...)` (a
      refusal is a logged `LINK_OPEN_FAILED` warning, 7003), `ClipboardPort` (a presentation port,
      implemented by `ui.support.QtClipboard`, since presenters use it), `LogFeedPort.error_count`,
      `ViewPreferencesPort.remove_group`, `UserDataFilePort.is_same_file` and `DialogPort.choose` (a
      question with several answers).
  13. **Shared chime fields:** `ChimeFields` (presentation) and `ChimeFieldsPanel` (a panel composed by
      the chime dialog panel and by the settings form panel) replace the copy the settings page would
      need; the settings page has its own preview and file actions (`SETTINGS_CHIME_PREVIEW`,
      `SETTINGS_CHIME_SOUND_CHOOSE_FILE`, 57).
  14. **Settings page layout:** the five sections are group boxes in a scroll area; Save, Revert and
      "Unsaved changes" stay visible below it. The data file actions, folders and Reset layout act at
      once and are not part of the form. "Open folder" creates a missing log, backup or UI state
      folder first.
- Consequences: the module bar buttons can carry a badge; `MainWindow` saves, restores and resets its
  layout pieces from one table; the startup dialogs are reused over the main window. Phase 6 reuses
  `TextSearch` for the TODO search and extends `LinkOpenerPort` for links.
- Amendment (phase 4 review, owner tests 2026-11-10): these supersede ADR-038 where they differ.
  1. **A sound that cannot be found is logged at ERROR** (it was WARNING): a chosen MP3 moved or
     deleted is a broken setting, and the Journal button now shows it when the timer or the chime
     falls back to its default sound. The badge still counts ERROR and CRITICAL only.
  2. **Saving a new duration in the timer dialog replaces a running or paused countdown**
     (`TimerCommands.apply_config`): the countdown starts again at once with the new duration, as a
     click on a favorite does. A change of sound, volume, plays or automatic stop leaves the countdown
     alone and applies at the next ringing. `update_config` still only stores (favorites).

## ADR-041 — Phase 5 TODO lists and tasks decisions

- Status: accepted, owner decisions at the phase 5 plan review (2026-11-10: "Suit tes
  recommandations"); the items "decided during the build" are to be approved at the phase 5 review.
- Context: the phase 5 spec adds the TODO manager of zone 1. It leaves open the task priority, what
  deleting a non-empty list does, the close behaviour of the two new dialogs, the reading of an
  invalid task, the default sort and the delete confirmation; the owner's draft notes ask for a
  history of 10 events where the spec writes 50.
- Owner decisions (2026-11-10):
  1. **History of 10 events**: `todo.max_history_events = 10` (the creation, or the `COPIED_FROM` event of
     a duplicate, is always kept with the newest ones).
  2. **No task priority** (spec review question 1): only lists have one.
  3. **Deleting a non-empty list deletes its tasks** after a confirmation that gives their number (spec
     review question 2); they are not moved.
  4. **The task and list dialogs ask before discarding changes** (`AGENTS.md` section 8.4, unlike the
     timer, favorite and chime dialogs): Cancel, Escape and the close button ask "Discard the changes?";
     an unchanged dialog closes at once.
  5. **Strict reading**: a task whose list does not exist (`TASK_LIST_NOT_FOUND`), an empty or too long
     text, a duplicate list name or any other rule failure makes the data file invalid, as for the other
     strict sections (the favorites stay lenient, ADR-039).
  6. **Default sort**: creation date, newest first (`todo.default_sort = CREATED`,
     `todo.default_sort_descending = true`), so a task added with quick add shows at the top, under the
     field.
  7. **Deleting tasks always asks**, even for one task ("Delete 1 task?").
- Decided during the build (please approve):
  1. **Bulk writes.** `TaskWriterPort` and `TaskListWriterPort` add `update_many` and `delete_many` to the
     nine operations of `AGENTS.md` section 6.2: a bulk command writes once, all or nothing.
     `EntityCollection.with_replaced_all` and `without_all` implement them. Deleting a list with its
     tasks is two writes (tasks, then list) after every rule was checked.
  2. **One event per changed task** for state changes (`TaskStateChangedEvent(task_id, old, new)`, as the
     spec writes it); the other events carry the ids of every task concerned.
  3. **Histories longer than the cap are shortened when a file is read** (INFO in the log), not refused:
     lowering `max_history_events` must not make a file unusable. Event details hold only ids, states and
     ISO dates (`from`, `to`, `source`), never the text of a task. Unknown event kinds of a newer version
     are kept as `UNKNOWN`.
  4. **The Inbox** is created when a file has no list (`task_lists` absent or empty), named in the current
     UI language (`todo.default_list_name`), with `todo.default_list_priority`; a phase 4 file gets it at
     its next opening and is saved (`UserDataDefaults.complete`, translator given to `UserDataDefaults`).
  5. **List order**: positions are numbered across every list; tabs sort by priority (URGENT first), then
     position. Move earlier and Move later swap with the neighbour of the same priority (disabled at the
     edge of the group) and renumber the positions `0, 1, 2...`; a list whose priority changes goes last
     of its new priority.
  6. **Sorting**: ties are broken by id (UUIDv7, so creation order); tasks without a due date stay last in
     both orders; a due date without time sorts as the end of that day; texts compare case-folded.
  7. **Marks**: an open task is overdue when its date is past or it is due today and its time has passed
     (ERROR tone: bold, highlight colour), due today otherwise (WARNING tone: bold); done and archived
     tasks are never marked (MUTED tone). The table re-renders when the local minute changes
     (`TaskTablePresenter.on_tick` on the heartbeat).
  8. **Selection actions**: a state button acts on the selected tasks it fits (Reopen in a mixed
     selection reopens the done ones); Space completes the open selected tasks, or reopens the done ones
     when none is open; the check box of an archived task is disabled. Created, quick-added and
     duplicated tasks are selected; a duplicate is open, in the same list, with the same text and due
     date. Quick add trims the text and keeps the lines of a pasted text.
  9. **View preferences are layout keys** (ADR-040): `layout/todo/list`, `layout/todo/sort`,
     `layout/todo/sort_descending`, `layout/todo/show_done` (default on), `layout/todo/show_archived`
     (default off); the table header is `layout/focus_page/todo_header` (widths and order) and the table
     / details splitter `layout/focus_page/todo_splitter`. The spec's "details pane visible" preference is
     the collapsed state of that splitter (drag the bar down). "Reset layout" restores the `[todo]`
     defaults at once.
  10. **New ini keys** beyond the spec: `todo.default_sort`, `todo.default_sort_descending`,
      `todo.default_table_ratio_percent` (75) and `todo.default_column_widths_px` (state, due, created,
      updated: 60, 140, 140, 140), with ranges for every `[todo]` key.
  11. **Numbers**: `ActionIdEnum` 59 to 82 as listed in the spec; `RenderSectionEnum` 14 to 19, plus
      `QUICK_ADD` (20) for the quick add field. Toolbar actions request `TODO_TOOLBAR` only (the context
      menu of the table is rebuilt with the table), so a click does not rebuild a 1,000-row snapshot twice.
  12. **File format**: due times are written `'HH:MM'` (seconds dropped); native TOML dates and times
      typed by hand are accepted. Lists are written in tab order, tasks in stored order.
  13. **Shared table model**: `TableRowSnapshot.key` is `int | str`; rows may carry a check box
      (`checked`, `check_enabled`, `TableSnapshot.check_column`; a click emits `check_toggled(key)` and the
      next snapshot shows the stored state); `TableSnapshot` carries the sort indicator. Changed cells of
      the same rows are updated in place (`dataChanged`), so ticking row 500 keeps the scroll position; the
      panel restores the scroll position after any other reset. The journal model test now expects that.
  14. **Dialogs and keys**: the dialogs override `reject` (Escape, close button) to send the Cancel action;
      table keys (Space, Enter, Del, Ctrl+N) are read by an event filter on the table, not `QShortcut`,
      so Space does not also toggle the check box natively. The quick add field is never disabled (it
      keeps the focus between two tasks); its snapshot counts the tasks added so the field always empties.
  15. **Details**: `DateTimeFormatter` gains `calendar_date`, `clock_time` and `date_time_minutes`; the tab
      badge has no mark for NORMAL; the date field format comes from the catalog
      (`todo.task_edit.date_format`); a new due time starts at 09:00; `bench_storage.py --seed-tasks N
      --into FILE` adds tasks to the first list of an existing file (seven open out of ten, two done, one
      archived); the zone 1 placeholder (`placeholder.focus.zone1`, `PlaceholderWidget`) is removed; the
      heartbeat moves to `bootstrap/heartbeat.py` (file size limit of `bootstrap/shell.py`).
- Consequences: phase 6 adds recurrence, history display, filters, search and links on top of `Task`,
  `TaskHistory` and the task table; phase 7 reuses `TaskCommands` for the focus queue and
  `TaskStateChangedEvent` to remove completed items.
- Amendment (phase 5 review, owner decision 2026-11-10: "Suit tes recommandations"): the items "decided
  during the build" are approved and the open questions of the review report take their defaults.
  1. **Ctrl+N works anywhere in zone 1** (tabs, toolbar, quick add, table, details): a
     `QShortcut` with the `WidgetWithChildrenShortcut` context on zone 1, owned by `FocusPage`, sends
     `TASK_NEW` to the toolbar presenter. The table no longer reads Ctrl+N itself (build item 14).
  2. The tab priority marks (`‼`, `↑`, none, `↓`), the 09:00 proposed due time, the palette highlight
     colour for overdue tasks (until the themes phase) and the open copy of a duplicated done task stay
     as built.
- Amendment 2 (phase 5 code review, owner decision 2026-11-11: "Suit tes recommandations"); details in
  `docs/reviews/phase-5-code-review.md`.
  1. **The view follows the data once per read, not once per event** (`TodoView.mark_stale`): a bulk
     change of 1,000 tasks went from 142 ms to 9 ms.
  2. **Widgets that change their own state on a click** (tab bar, sort indicator) show the rendered state
     again at once and only send the intent; the next snapshot moves them. A click ignored during a
     cooldown changes no snapshot, so it must not change the widget either. `AGENTS.md` section 8.2 says so.
  3. **User text shown by Qt as typed**: `&` is doubled in tab labels and menu items (`without_mnemonic`),
     and tab tooltips are escaped (`plain_tooltip`, `ui/support/plain_text.py`).
  4. **No discard question after the Windows session end**: `ShutdownPresenter.is_session_ending()` is given
     to the task and list dialogs (ADR-038).
- Amendment 3 (owner bug report, 2026-11-11): **the mouse wheel always scrolls the Settings page.** Over a
  list, a spin box or a slider it changed the value and the page stopped scrolling. `WheelScrollRedirect`
  (`ui/support/wheel_scroll_redirect.py`) filters the wheel events of the value controls of the page and
  sends them to the viewport of its scroll area; those controls get the `StrongFocus` policy, so the wheel
  no longer gives them the focus. The keyboard and the mouse buttons still change the values. The dialogs
  do not scroll and keep the default wheel behavior.

## ADR-042 — Phase 6 recurrence, history, filters, search and links decisions

- Status: accepted, owner decisions at the phase 6 plan review (2026-11-11: answers to questions 1, 2, 4,
  6, 7 and 8, then "Suit tes recommandations" for the others and for the two follow-up questions); the
  items "decided during the build" are to be approved at the phase 6 review.
- Context: the phase 6 spec adds recurring tasks, the History tab, due date filters, search, bulk due
  dates and clickable links. It leaves open what completing a late occurrence does, how links are found,
  how many dates the preview shows (three in the text, four in the acceptance criterion), and how the
  bulk actions treat recurring tasks.
- Owner decisions (2026-11-11):
  1. **A late occurrence jumps to the future** (spec review question 1; supersedes step 3 of "Completing a
     recurring task"). The next due date is the first date of the series after the current one that is
     today or later; a date that falls today stays to do today. The dates passed over are counted in the
     `OCCURRENCE_COMPLETED` event (`skipped`), not in `occurrences_done`: "after N times" counts the
     completions. An `ON_DATE` series ends when that date is after the end date.
  2. **Links are whole lines** (spec review question 2; amends ADR-014): see the ADR-014 amendment. Any
     drive letter, UNC paths in both spellings and an optional `- ` bullet are accepted;
     `links.url_schemes = http, https`. No dedicated Links field.
  3. **The preview shows the next `todo.recurrence_preview_count` dates** after the due date (new ini key,
     4: "30 Nov, 31 Dec, 31 Jan, 28 Feb" for a due date on 31 October, as the acceptance criterion lists).
  4. **The anchor follows a due date changed by hand** (task dialog, Set due date); completing an
     occurrence never moves it. The due time is kept from one occurrence to the next.
  5. **Clear due date is disabled when a selected task repeats**; its tooltip gives the reason. The use
     case refuses it too (`RECURRENCE_REQUIRES_DUE_DATE`).
  6. **Set due date asks one date**; each task keeps its due time; the dialog closes without question.
  7. **Scope "All lists" applies to the whole table**, not only to a search, and shows a List column;
     quick add still adds to the list of the current tab. The counter reads "shown of all the tasks of
     the scope", whatever their state.
  8. **Due filters:** This week is Monday to Sunday of the current week, past days included; Next 7 days
     is today to today + 6; Overdue keeps the open tasks only, with the rule of the table marks (ADR-041).
  9. **The search text is restored at start** (as the acceptance criterion asks; a layout key, so "Reset
     layout" clears it), unlike the journal search.
- Decided during the build (please approve):
  1. **`TaskScheduleCommands`** holds `set_due_date` and `clear_due_date`: `TaskCommands` already has ten
     use cases (`AGENTS.md` section 6.3). There is no `set_recurrence`: the recurrence is part of
     `TaskDraft` and is stored by `update`, one write and one event per changed part.
     `RECURRENCE_CHANGED` is added when the rule changes, not when only the anchor follows the due date.
  2. **`RECURRENCE_END_DATE_MISSING` (5208)** reports an "on a date" series without end date (a hand-edited
     file); the spec lists 5201 to 5207 only.
  3. **`completed_at` stays unset while a series goes on**, so Unarchive returns such a task to open.
  4. **`TaskOccurrenceCompletedEvent`** is published for every completed occurrence (phase 7 removes the
     queued item with it); `TaskStateChangedEvent` only when the state changes.
  5. **The overdue rule moves to `domain/todo/due_marks.py`**, shared by the table marks and the Overdue
     filter.
  6. **`Recurrence.create` drops the values that do not apply** (weekdays of a series that is not weekly,
     the end value of another end kind), also when a file is read; the next save drops them from the file.
  7. **File:** `recurrence` is an inline table and `occurrences_done` is written only for a recurring task
     or a non-zero count, so phase 5 files read and write unchanged; `schema_version` stays 1. A negative
     count is `STORAGE_FIELD_INVALID_VALUE`.
  8. **Table:** columns List (hidden in "This list"), Repeat, Times and Links around Task and Due; these four
     do not sort. `TableSnapshot.hidden_columns` and `TableRowSnapshot.links` (`CellLinkSnapshot`) are new.
     The header blob moves to `layout/focus_page/todo_header_v2`, since the stored one has five columns;
     `todo.default_column_widths_px` now has eight values.
  9. **Filters:** `TaskFilter` (due date filter, Recurring only) and `TaskScopeEnum` are part of `TaskQuery`
     in the application layer; the search runs in `TodoView` (presentation, `TextSearch` of phase 4) with
     the folded text kept per task text. A filter that depends on the clock is computed again when the
     local minute changes. Show done and Show archived stay in the toolbar; the filter bar holds the due
     date filter, Recurring only, the search, the scope and the counter.
  10. **Bulk date dialog:** `DialogPort.ask_date(DatePrompt)` implemented by `QtDialogService` with
      `ui/support/date_prompt_dialog.py`, run by `ModalHost`, instead of `ui/windows/bulk_due_date_dialog.py`
      with its own presenter and section: `ui.support` may not import `ui.windows`, and one date needs no
      form. No Save/Cancel actions are added.
  11. **History tab:** the details pane becomes Details / History tabs (`QTabWidget` built by `FocusPage`,
      section `TODO_HISTORY`); a moved task names its lists, "a deleted list" when one is gone; an event
      of a newer version reads "Event not recognized".
  12. **Links:** links are numbered in reading order over the whole text. The details pane is a
      `QTextBrowser` fed with escaped text and `link:<n>` anchors, never followed by Qt. The task column
      uses `LinkTextDelegate`: links of the first line are underlined in the palette link colour with a
      pointing hand; a click on a link opens it (the row is selected too), elsewhere only selects. "Open
      link" is a submenu of the table context menu, not a toolbar button. Logs name the kind of a link,
      never the link. The row formatter keeps the links per task text (the table of 1,000 tasks builds in
      22 ms).
  13. **Text normalization** runs in `TaskCommands` (create, update, quick add) through the domain
      `LinkDetector`; a text read from the file is shown as stored until it is edited.
  14. **Numbers and keys:** `ActionIdEnum` 83 to 89, `RenderSectionEnum` 21 and 22; ini keys
      `todo.max_recurrence_interval` (999), `todo.max_recurrence_count` (9999), `todo.search_debounce_ms`
      (150), `todo.recurrence_preview_count` (4), `[links] url_schemes` and `max_links_in_menu` (10), each
      with a range. Field labels `field.tasks.recurrence.*` name the recurrence fields in the recovery
      dialog.
  15. **Self-check:** the round trip also holds a weekly task with one occurrence completed.
- Consequences: phase 7 completes queued tasks through `TaskCommands.complete` (occurrences included) and
  removes items on `TaskOccurrenceCompletedEvent`; the History tab will need a text for the
  `source: "focus"` detail.
- Amendment (phase 6 review, owner decision 2026-11-11: "Suit tes recommandations"): the items "decided
  during the build" are approved and the open questions of the review report take their defaults (the
  "Times" header, a click on a link also selects the row, a reopened series keeps its count). Two owner
  requests change the task table:
  1. **Rows keep their places.** Ticking a task, or completing an occurrence, no longer moves its row when
     its sort value changes. After a change of the data, the tasks already shown keep their order; a new
     task takes the place the sort gives it (quick add stays at the top with the default sort). A new
     list, sort, filter, scope or search, another data file and "Reset layout" sort every task again
     (`TodoView`).
  2. **The task column shows every line**, joined by `  ·  ` (`todo.table.line_separator`). A text wider
     than `todo.text_width_percent` of the column (new ini key, 80) is cut there and followed by
     `... (N lines)`, N being every line of the task (`TableRowSnapshot.overflow`,
     `TableSnapshot.overflow_column`, drawn by `LinkTextDelegate`). The links of every line are now
     underlined in the table (this supersedes open question 3, "first line only"); a link cut away cannot
     be clicked. The `todo.table.more_lines` texts are removed.
- Amendment (owner request, 2026-11-22): **ticking Repeat fills a missing due date.** In the task dialog,
  ticking Repeat while Due date is unticked ticks it and sets it to the first date of the series that is
  today or later (`RecurrenceCalculator.first_on_or_after`): today for a new series, which starts on the
  weekday of today; the next date of the task's own series when it is ticked again. The owner chose today
  over the first date of the preview (which would skip today's occurrence). The due time stays unset. A
  due date already set is kept; unticking Repeat keeps it. The `RECURRENCE_REQUIRES_DUE_DATE` inline error
  now shows only when Due date is unticked afterwards. Follow-up owner request (same day): **in a weekly
  series, ticking or unticking a weekday moves the due date** to the first date of the series from today
  on (today included), even over a due date chosen by hand, and ticks Due date; nothing moves when no day
  stays ticked. A new series starts on its due date, so its interval does not push that first date to a
  later week; a stored series keeps the weeks of its anchor. The other changes of the series (interval,
  unit, end) do not move the due date (`TaskEditForm.set_weekday`).
- Amendment (owner request, 2026-11-22): **Show done and Show archived move under the task table**, which
  supersedes "stay in the toolbar" of item 9. They sit on the right of a bar attached to the bottom of the
  table (`TodoTogglesPanel`), in the upper pane of the table / details splitter, so the bar follows the table
  when the splitter moves; the stored splitter state keeps its two panes. The toolbar buttons now share its
  whole width (same stretch for each, no spacer). The section stays `TODO_TOOLBAR` with the same snapshot:
  `FocusPage` renders it in both panels, and the Tab order goes table, Show done, Show archived, then the
  Details / History tabs.
- Amendment (owner request, 2026-11-22): **Set due date... and Clear due date leave the toolbar** and stay in
  the context menu of the table. `TodoToolbarPresenter` drops `CONTEXT_MENU_ONLY_ACTIONS` from the buttons
  of its snapshot; the context menu still lists every action of `TASK_MENU_ACTIONS`. Both actions are now
  bound to `TODO_TABLE` (the section of the context menu) instead of `TODO_TOOLBAR`.

## ADR-043 — Phase 7 focus queue decisions

- Status: superseded by ADR-046 (the focus queue is removed, 2026-11-25). Accepted, owner decisions at the
  phase 7 plan review (2026-11-11: "Suit tes recommandations").
- Context: the phase 7 spec adds the focus queue of zone 2 (ADR-013). It leaves open whether a completion
  made from the queue also records a removal (the history keeps 10 events, ADR-041), whether completed items
  stay visible, how the user chooses the quick-add list, what "Show in list" does when filters hide the
  task, and how "Add to focus" treats a mixed selection.
- Owner decisions (2026-11-11):
  1. **No extra removal event after a completion made from the queue**: its `COMPLETED` or
     `OCCURRENCE_COMPLETED` event already says `source = "focus"`. Removing by hand, archiving, and
     completing from zone 1 record `REMOVED_FROM_FOCUS` with the reason; deleting records nothing.
  2. **Completed items leave the queue at once** (spec review question 2): no "Clear completed" button, no
     `clear_done()` use case, no `FOCUS_CLEAR_DONE` action.
  3. **The quick-add list is chosen from the tab menu**: "Use for focus quick add" (`FOCUS_SET_QUICK_ADD_LIST`),
     checked on the chosen list; the hint of the quick-add field names the list. The choice is the view
     preference `focus/quick_add_list_id` (not a layout key, so "Reset layout" keeps it); unset or gone, the
     first list named like the translated "Inbox" is used (case ignored), else an Inbox is created.
  4. **"Show in list"** shows the list of the task, clears the due date filter, "Recurring only" and the
     search, selects the task and scrolls to it. The scope (This list / All lists) is kept.
  5. **"Add to focus" on a selection** skips the tasks already queued or not open; if the others do not all
     fit, none is added and the queue shows "The focus queue is full".
  6. **No timer start from a focus item** (spec review question 1).
  7. **A row shows the first line of the task**; the tooltip shows every line and the list.
- Decided during the build (please approve):
  1. **Positions:** a removal leaves a gap; a move renumbers the queue `0, 1, 2...`; reading a file
     renumbers it too. `FocusItemWriterPort` has `update_many` and `delete_many` like the tasks (ADR-041).
  2. **Lenient reading** (like the favorites, ADR-039): besides an item whose task is missing
     (`FOCUS_TASK_MISSING`, as the spec says), an item of a task that is not open, a repeated item and the
     items beyond `focus.max_items` are left out with a WARNING in the log; the file never becomes invalid
     because of the queue. A phase 6 file gets `focus_queue = []` at its next opening and is saved once.
  3. **`TaskFocusHistory`** (`application/todo/task_focus_history.py`) writes `ADDED_TO_FOCUS` and
     `REMOVED_FROM_FOCUS`: the focus feature never calls the task writer (`AGENTS.md` section 6.3). Those
     events change `updated_at`. The reason is stored as the `reason` detail (`FocusRemovalReasonEnum`
     value: 1 by hand, 2 completed, 3 occurrence completed, 4 archived).
  4. **Completion source:** `TaskCommands.complete(task_ids, source=...)`; when the last occurrence of a
     series is completed from the queue, both its `OCCURRENCE_COMPLETED` and `COMPLETED` events carry
     `source = "focus"`. The reactions recognize a completion made from the queue by the last event of the
     task. A series that ends from zone 1 leaves the queue with the reason "occurrence completed" (that
     event comes first). The History tab reads "Completed, from the focus queue".
  5. **Picker search in the presenter** (deviation from the spec, which puts it in `focus_queries`): the
     queries give the open tasks not queued; the presenter filters them with `TextSearch` (phase 4, as the
     table search of phase 6, ADR-042 item 9), tasks due first, then by creation, at most
     `focus.picker_max_results`. Nothing is proposed while the field is empty.
  6. **Quick add order:** an empty text is refused first (no message), then a full queue (no task created),
     then the list is resolved (the Inbox may be created) and the task is created and queued.
  7. **Focus column** right after the check box: `TASK_COLUMN` becomes 2, the header blob moves to
     `layout/focus_page/todo_header_v3` and `todo.default_column_widths_px` has nine values (Focus: 40 px).
     The star is a catalog text (`todo.table.focus_on` ★, `todo.table.focus_off` ☆), empty for a closed task;
     the column does not sort. `TableSnapshot.toggle_column` and `TableRowSnapshot.toggle_enabled` are new;
     a click on that cell sends `focus_toggled(task_id)`; a double click there does not open the task.
  8. **One inline message** under the fields of the queue for every focus action (zone 1 and zone 2,
     `FocusFeedback`); it disappears at the next action or key press.
  9. **The task table scrolls to a selection made elsewhere** (Show in list, quick add, duplicate).
  10. **Picker widget:** the `QCompleter` is attached with `setWidget`, not `QLineEdit.setCompleter`, so
      choosing an entry never writes its text in the field; Enter without a highlighted entry picks the
      first one.
  11. **Numbers and keys:** `ActionIdEnum` 90 to 100, `RenderSectionEnum.FOCUS_QUEUE` 23; ini `[focus]`
      `max_items` and `picker_max_results`, both 1 to 100. Field labels `field.focus_queue.*` name the
      queue fields in the recovery dialog.
  12. **Self-check:** the round trip also holds one queued task.
- Consequences: phase 8 measures the queue with a full queue and a large task list; the "Clear completed"
  behaviour can come back only with a new decision.
- Amendment (phase 7 review, owner decision 2026-11-11: "Suit tes recommandations"): the items "decided
  during the build" are approved and the open questions of the review report take their defaults: the
  history keeps 10 events, the search field proposes nothing until something is typed, "Show in list" keeps
  the scope, the star column stays right after the check box, and the due badge of a row uses the format of
  the table.
- Amendment 2 (phase 7 code review, 2026-11-11); details in `docs/reviews/phase-7-code-review.md`.
  1. **`domain.focus` imports only `TaskId` from `domain.todo`** (`AGENTS.md` section 4.2): `FocusRules` takes a
     task id and whether it is open; `usable` takes the open state of every task by id. An architecture test
     enforces it.
  2. **A history that cannot be written does not fail a queue change**: the queue changed and the event was
     published, so the use case succeeds and the failure is logged (WARNING). Otherwise a quick add
     reported as failed but already queued would be typed again and created twice.
  3. **Quick add checks the text with `TaskRules.validate_text` first**, so a refused text (empty, too long)
     never creates an Inbox (`FocusTodo.limits`).
  4. **The Inbox is recognized in every UI language** (`TranslatorPort.translations`): a file created in
     French keeps using its "Boîte de réception" after a switch to English; a new Inbox takes the current
     language.
  5. **Enter on a highlighted entry of the search drop-down queues only that entry**: the completer forwards
     Enter to the field before it activates the entry, so the field ignores Enter while the drop-down has a
     highlighted entry.
  6. **The task table keeps its scroll position after a model reset** and scrolls only to a selection of
     other tasks (`ui/support/table_selection.py`).
  7. **The row tooltip of the queue is escaped** (`plain_tooltip`, `AGENTS.md` section 8.5).

## ADR-044 — Phase 8 hardening and release decisions

- Status: accepted, owner decisions at the phase 8 plan review (2026-11-12: "Suit tes recommandations");
  the items "decided during the build" are to be approved at the phase 8 review.
- Context: the phase 8 spec turns the feature-complete application into release 1.0.0: measured
  performance, keyboard and display robustness, reviewed messages, a frozen file schema with a migration
  path, a reproducible Windows build and the user documentation.
- Owner decisions (2026-11-12):
  1. **Coverage thresholds:** `scripts/coverage_gate.py` and `pytest-cov` apply the thresholds of
     `AGENTS.md` section 12 as the owner set them (80 / 75 / 70 / 70 %).
  2. **"No path in the logs"** means the paths and URLs written in tasks: the data file path and the
     application paths stay in the logs (needed to support a user, `AGENTS.md` section 10).
  3. **Version resource:** company `skire666`, product `Concentrator`, copyright "Public domain
     (Unlicense)".
  4. **Screenshots:** the README links `docs/images/focus-page.png`, `journal-page.png` and
     `settings-page.png`; the owner captures them (the GUI cannot be inspected by the agent).
  5. **Mnemonics** on the field captions of every dialog and of the Settings page, on the dialog buttons
     and on the module bar; not on the table toolbars.
  6. **Bundle trimmed** when the gain passes 10 MB (it is 51 MB).
  7. **Spec wording:** the smoke test checks the taskbar flash, not a Windows notification (ADR-038,
     ADR-040).
  8. **Version 1.0.0** is set by the last commit of the phase; the owner tags `phase-8-accepted` and
     `v1.0.0` after the review.
- Decided during the build (please approve):
  1. **Schema version 1 is frozen.** `tests/data/schema-v1.toml` holds every section (favorites with a label,
     the hourly chime, two lists, a repeating task with history, a done and an archived task with quotes,
     the focus queue) and must read without any issue and write back byte for byte. A breaking change
     bumps `CURRENT_SCHEMA_VERSION` and appends a `SchemaMigration` to the `MigrationChain` of
     `infrastructure/persistence/migrations/`: dict-to-dict steps, one per version, run after the
     newer-version check and before pydantic. The chain refuses steps that do not lead, without gap, to the
     target version (a programming error). A migrated file is written at the new version at its next save;
     its `.bak` keeps the old one. No new error code: a step passes unknown structures through and the
     validation reports them.
  2. **Measurements.** The log line `Startup took <ms> ms` measures from the creation of the process
     (`GetProcessTimes`, so the interpreter and the imports count) to the first event-loop turn after the
     window is shown; each save logs its duration at DEBUG. `scripts/bench_app.py` measures the save, the
     read, the task table snapshot and the search on the shipped ini and catalogs, in a temporary
     `%APPDATA%` and `%LOCALAPPDATA%`, and `--startup [--exe]` launches the application offscreen and
     reads the startup line (the process tree is stopped with `taskkill /T`: the `python.exe` of a venv
     is a launcher with a child). The tasks hold 10 history events, the cap of `todo.max_history_events`
     (ADR-043), not the 20 of the spec table.
  3. **Message boxes show plain text** (`QMessageBox.setTextFormat(PlainText)`): a list named
     `<b>Work</b>` was rendered bold in the delete confirmation. A UI test seeds markup in lists, tasks and
     the focus queue and checks every label shown as rich text, tooltip, model tooltip and menu tooltip
     of the window.
  4. **Log privacy test:** a sentinel string in tasks, list names, links and focus items, run through every
     task, list, focus and link use case and through a damaged file read, never appears in a record at
     INFO or above.
  5. **Only the storage adapters and the log setup write files** (architecture test): the atomic writer,
     the daily backup, the TOML data file adapter (renames) and the `faulthandler` file.
  6. **Every error code appears in a test** (architecture test).
  7. **Mnemonics in the catalogs.** A caption or button text marks its Alt letter with `&` (one per text,
     an ASCII letter). The texts shown together form a window in `tests/architecture/test_mnemonics.py`,
     which checks in English and French that every text of a window has a letter and that no two share
     one (Qt ignores case); a text outside these windows carries none. `ui.support.mnemonics`:
     `bind_caption` makes a caption the label of its field, `set_caption` names the field (or its focus
     proxy) for screen readers, `mnemonic_free` strips the markers. Composite fields (duration, sound,
     volume) forward the focus to their first input.
  8. **Accessible names from the snapshots:** buttons and check boxes take their text without `&`, or
     their tooltip when they show only an icon; inputs take their caption, placeholder or tooltip; a
     focus queue row takes the task text; the journal detail pane takes the new key `journal.detail.name`.
     Tabs, tables and scroll areas are named by Qt from their content.
  9. **Tab order follows the reading order.** Widgets created by a render (toolbar buttons, favorites,
     journal level buttons, focus queue rows) join the end of the focus chain; `ui.support.focus_order.
     insert_before` moves them before the widget that follows them on screen. With Qt 6,
     `setTabOrder(first, second)` puts `second` after every descendant of `first` and does nothing when
     either takes no focus, so the helper starts from the last focusable widget before the anchor that is
     not one of its containers. The list dialog reaches Priority before Description. UI tests walk the
     focus chain of every dialog and page and fail on a step that goes up or to the left.
  10. **Tab leaves the multi-line fields** (task text, list description: `setTabChangesFocus`), so the
      keyboard is never trapped; a tab character can no longer be typed there.
  11. **Error messages:** 42 English and French messages now add what to do, or say that Concentrator
      retries by itself; `docs/reviews/phase-8-messages.md` lists every message for the owner's reading.
      Form messages state the rule the value breaks; the four `storage_field_*` lines live in the recovery
      dialog, whose intro and buttons say what to do.
  12. **Packaging:** the version comes from `pyproject.toml`; `build/version_info.txt` is generated at every
      build (`--version-file`); `--release` writes `dist/Concentrator-<version>-win64.zip` whose entries
      start with `Concentrator/`. The Qt parts that no kept part imports (checked with the PE import
      tables) are removed after PyInstaller: Quick, QML, PDF, virtual keyboard, software OpenGL, Qt's own
      translations, the TLS, network information and touch plugins, the direct2d and minimal platforms and
      every image format but ICO and SVG. The bundle goes from 153 MB to 102 MB (46 MB zipped); the
      self-check still decodes MP3 and renders the SVG icons.
  13. **Not part of 1.0.0:** code signing and an installer (spec review question 1). Windows SmartScreen
      warns about the unsigned executable; `USAGE.md` explains "More info > Run anyway".
- Alternatives considered: a custom per-window mnemonic letter chosen by the UI at run time (rejected: the
  letter would change with the texts around it); `QWidget.setTabOrder` with a list (Qt 6.6+), rejected for
  the same container issue; `--exclude-module` and PyInstaller hook options for the trimming (the PySide6
  hooks collect plugins by module, so files are removed after the build instead).
- Consequences: a new dialog or page adds its captions to the mnemonic windows and is covered by the
  keyboard UI tests; a widget created by a render uses `insert_before`; a new Qt module may need its DLLs
  taken out of `TRIMMED_QT_PARTS`; the next breaking file change adds the first real migration step.
- Amendment (phase 8 review, owner decision 2026-11-12: "Suit tes recommandations"): the items "decided
  during the build" are approved and the open questions of the review report take their defaults: no code
  signing and no installer for 1.0.0, no feature scheduled for 1.1 yet, Tab leaves the multi-line fields,
  the benchmark keeps 10 history events per task, the mnemonic letters stay as chosen, and the CHANGELOG
  date follows the day of the `v1.0.0` tag.
- Amendment 2 (phase 8 code review, 2026-11-12); details in `docs/reviews/phase-8-code-review.md`.
  1. **A favorite label is user text**: its button shows it through `without_mnemonic`, so a `&` never makes
     an Alt letter.
  2. **A schema version older than every migration step is refused** (`MigrationChain.accepts`) with
     `STORAGE_FIELD_INVALID_VALUE` on `schema_version`, instead of being read as the current layout.
  3. **The startup time is logged only for a startup without dialog**; otherwise the line says that the
     startup dialogs are included (`StartupFlowPresenter.asked_the_user`, unguarded-instance warning).
  4. **Scroll areas take no focus** (focus queue, Settings page): no empty Tab stop. The focus queue rows
     follow the quick-add field (`focus_order.insert_after`).
  5. **Only captions and button texts lose their mnemonic markers** in accessible names; placeholders,
     tooltips and labels are used as they are.
  6. **The save DEBUG line says whether the save was written or failed**, with the error codes.
  7. `bench_app.py` stops when a measured save fails.
- Amendment 3 (size analysis after the review, owner decision 2026-11-12: "Appliquer A").
  1. **OpenSSL and unused Python extensions are removed** from the bundle (`TRIMMED_PYTHON_PARTS` in
     `scripts/build.py`): `libcrypto`, `libssl`, `_ssl`, `_hashlib`, `_asyncio`, `_overlapped`,
     `_multiprocessing`, `pyexpat`, `select`, `_wmi`. None is loaded at run time; without `_hashlib`,
     `hashlib` uses its built-in SHA-256, which the self-check now verifies (`hash_failures`).
  2. **`Qt6OpenGL`, `Qt6MultimediaWidgets` and `QtMultimediaWidgets.pyd` join `TRIMMED_QT_PARTS`**: no kept
     part imports them.
  3. Result: 92.5 MB (42.5 MB zipped) instead of 102 MB (46 MB), same startup time.
  4. Not taken: the Windows Media Foundation audio backend instead of FFmpeg (a looped MP3 hung once in
     three runs), a `.7z` archive, `--optimize 2` (about 0.5 MB), UPX, a one-file build.

## ADR-045 — MP3 playback with miniaudio instead of Qt Multimedia

- Status: accepted, owner request (2026-11-12): "Le multimédia de QT et FFMpeg sont lourds, alors que je ne
  lis qu'un simple mp3. Remplace-les par miniaudio 1.73." Supersedes ADR-004. Branch `audio-miniaudio`.
- Context: Concentrator only plays short MP3 files (alarm, preview, hourly chime). Qt Multimedia brought
  its FFmpeg backend: 22.7 MB of the 92.5 MB bundle (`avcodec`, `avformat`, `avutil`, `swscale`,
  `swresample`, `Qt6Multimedia`, two plugins). The Windows Media Foundation backend of Qt was rejected
  at the phase 8 size analysis (a looped MP3 hung once in three runs).
- Decision:
  1. **Dependency `miniaudio==1.73`** (pyminiaudio, MIT; miniaudio C library, public domain or MIT-0). Its
     Windows wheel for CPython 3.14 is prebuilt; it brings `cffi` (and `pycparser`, used only to build
     cffi modules). It decodes MP3, WAV, FLAC and Vorbis and plays through WASAPI.
  2. **`infrastructure/audio/miniaudio_sound_player.py`**: `MiniaudioSoundPlayer` implements
     `SoundPlayerPort`. `play` checks each candidate file (`get_file_info`), opens the default output
     (16-bit stereo, 44.1 kHz), sets the device master volume from the perceived volume with Qt's former
     logarithmic curve (`-ln(1 - v) / ln(100)`, 1 above 99 %), and starts a generator that streams the
     file N times or until stopped. `stop` closes the stream. A sound that ends by itself closes its stream
     on the main thread (`MainThreadDispatcherPort`, guarded by a play generation). The beep stays
     `QApplication.beep`.
  3. **Thread** (`AGENTS.md` section 6.4): miniaudio calls the generator from its own native audio thread.
     The generator only decodes, never raises (a decoding error or a vanished file ends the sound with a
     WARNING) and calls back through the dispatcher.
  4. **Errors**: a missing file `AUDIO_FILE_NOT_FOUND`, an undecodable one `AUDIO_FORMAT_UNSUPPORTED` (both
     logged, the next file is tried, then the beep); no output device or a device that cannot open
     `AUDIO_DEVICE_UNAVAILABLE`; a device that opens but refuses to start `AUDIO_PLAYBACK_FAILED`.
     miniaudio raises `FileNotFoundError`, not `MiniaudioError`, for a missing file.
  5. **New ini key `[timer] audio_buffer_ms = 20`** [10..200]: closing a miniaudio stream waits about 2.5
     periods (200 ms period: 0.5 s frozen window on OK, a favorite or closing a preview; 20 ms: 55 ms).
     A larger value only helps if the sound crackles on a very busy computer.
  6. **Typing**: miniaudio ships no `py.typed`; `typings/miniaudio.pyi` (basedpyright's default stub path)
     declares the part used, with 16-bit sample arrays. No type-checker setting changes, no ignore.
  7. **Build**: `--exclude-module PySide6.QtMultimedia` and `PySide6.QtMultimediaWidgets`, and
     `--hidden-import _cffi_backend` (imported by the native `_miniaudio` extension, invisible to
     PyInstaller: without it the frozen app stopped before logging). The self-check decodes the default
     alarm and chime sounds with miniaudio.
  8. **Guards**: architecture tests: no module imports `PySide6.QtMultimedia`; only the audio adapter
     imports `miniaudio`.
- Results (same PC, 1,000 tasks): bundle 92.5 MB → 70.7 MB, zip 42.5 MB → 32.6 MB, startup 1.35 to
  1.57 s → 1.26 to 1.31 s (FFmpeg is no longer loaded at startup); `play()` 26 ms, `stop()` 56 ms. 25 of 25
  looped plays of the 5 built-in sounds ended on time on the real device, and 4 plays under a saturated
  main thread took 5.16 s for 5.12 s of sound.
- Alternatives: keep Qt Multimedia with FFmpeg (heavy); Qt with the Windows backend (hung once in three);
  `just_playback` (miniaudio too, less control); `winsound` (WAV only, no volume); pygame (SDL, heavier).
- Consequences: one runtime dependency more (pure wheels for Windows x64 only matter here); the audio
  buffer is a tunable; listening checks (alarm, chime, preview, volume curve, crackles) are manual.

## ADR-046 — The focus queue is removed

- Status: accepted, owner request (2026-11-25): "Dans le module Focus, supprimer la notion de focus dans le
  minuteur ainsi que dans le tableau des actions. Il faut aussi retirer la logique dans l'historique." Plan
  approved the same day ("Suit tes recommandations"), with one change by the owner: "Pas de fichier toml
  existant à reprendre. La v2 n'a pas besoin de migrer une v1." Supersedes ADR-013 and ADR-043. Branch
  `remove-focus-queue`.
- Context: the focus queue of phase 7 (under the timer, the star column of the task table, "Add to focus" and
  "Remove from focus", "Use for focus quick add" in the tab menu, and the focus events of the task history)
  is no longer wanted. The Focus page, its module button and the timer stay: the timer itself had no focus
  logic.
- Decision:
  1. **Every layer loses the queue**: `domain.focus`, `application.focus`, the focus ports and stores,
     `TaskFocusHistory`, `presentation.focus`, the queue panel, its row and picker widgets and their style,
     `bootstrap/focus.py`. Zone 2 shows the timer, the favorites and the special options at the top; the
     free height stays below them.
  2. **Task table**: the Focus column goes, so the task column is column 1 again and the List column 2. The
     header blob moves to `layout/focus_page/todo_header_v4`; `todo.default_column_widths_px` has eight
     values (60, 120, 140, 130, 50, 50, 140, 140). `TableSnapshot.toggle_column` and
     `TableRowSnapshot.toggle_enabled` existed only for the star and are removed.
  3. **History**: completions no longer carry a `source` detail (`Task.completed`, `TaskCommands.complete`);
     the History tab has no focus texts. `Task.with_event`, used only by the queue, is removed.
  4. **Data file, schema version 2 without migration**: `[[focus_queue]]` leaves the schema (pydantic
     `extra="forbid"` would refuse it), so `CURRENT_SCHEMA_VERSION` becomes 2. The owner has no file to carry
     over, so the `MigrationChain` gets no step: a version 1 file is refused like any older version without a
     step (`STORAGE_FIELD_INVALID_VALUE` on `schema_version`, the recovery dialog offers another file or a new
     one) and is never written. `tests/data/schema-v2.toml` replaces `schema-v1.toml` as the frozen
     reference (read without any issue, written back byte for byte).
  5. **`concentrator.ini`**: the `[focus]` section is removed. An ini of release 1.0.0 kept next to the new
     executable stops the start with the usual message (unknown section, nine column widths); the release
     zip ships the new ini.
  6. **Retired numbers, never reused**: `ActionIdEnum` 90 to 100, `RenderSectionEnum` 23,
     `TaskEventKindEnum` 12 and 13, `ErrorCodeEnum` 6001 to 6004 and `ErrorCategoryEnum` 6 (the `6xxx`
     range). Their catalog keys (`action.focus_*`, `focus.*`, `error.focus_*`, `field.focus_queue.*`,
     `todo.column.focus`, `todo.table.focus_*`, `todo.history.*focus*`) are removed.
  7. **Code left without caller is removed**: `TranslatorPort.translations` (it recognized the Inbox in either
     language), `TaskActions.register`, `TodoViewState.reveal` ("Show in list").
  8. **`ui-state.ini`**: `focus/quick_add_list_id` and `layout/focus_page/todo_header_v3` are no longer read;
     they stay in the file, like the earlier header keys.
  9. **`furryp.json`** no longer names `concentrator.domain.focus` (owner approval).
  10. **Version**: the change is listed under "Unreleased" in the changelog; the next release is 2.0.0 (a
      feature removed and a data file that 1.0.0 cannot read).
- Alternatives: keep `focus_queue` accepted and ignored in schema version 1 (a dead field forever); a
  migration step from version 1 dropping the queue and the focus events (not needed: no file to carry
  over).
- Consequences: no way back to 1.0.0 with a data file written by this version; the README screenshot of the
  Focus page must be taken again.

## ADR-047 — The timer moves to its own Clock page

- Status: accepted, owner request (2026-12-09): "Déplace tout le panneau avec le réveil dans un nouveau
  module [...] sous le module Focus. L'ancien espace dans le module Focus est utilisé pour faire tenir en
  largeur toute la liste des tâches." Plan approved the same day ("Suit tes recommandations"). Amends ADR-038
  item 2 (the highlighted module button), ADR-041 item 1 (scope of Ctrl+N) and ADR-046 item 1 (zone 2).
  Branch `clock-page`.
- Context: the Focus page split its width between the TODO manager (zone 1, 70 %) and zone 2 (timer,
  favorites, special options) with a splitter. The owner wants the whole width for the tasks and a module
  dedicated to the timer.
- Decision:
  1. **A fourth page, Clock**, second in the module bar (Focus, Clock, Journal, Settings). It shows the timer,
     the favorites and the special options from top to bottom, in a column centered on the page; the free
     height stays below. `ClockPage` (`ui/windows/clock_page.py`) wires the three panels to their
     presenters, as `JournalPage` does.
  2. **The Focus page is the TODO manager alone**, on the whole width: no horizontal splitter, no zone 2.
     Ctrl+N works anywhere on the page.
  3. **Width of the column**: `ui.clock_page_width_px` (480 by default, 320 to 10,000), carried by
     `TimerLayout.page_width_px`. The column prefers that width, never takes more, narrows with the page,
     and never gets narrower than its content needs (code review: a larger `timer_font_size_px` or a smaller
     width would otherwise cut the digits and the lower rows of favorites). At full page width the three
     timer buttons would stretch over about 1,300 pixels.
  4. **Ringing**: the Clock button, no longer the Focus button, is highlighted while the timer rings and
     another page is shown (Focus included). Concentrator does not switch to the Clock page by itself: a
     switch could interrupt typing, and the Settings page may refuse to be left (ADR-040).
  5. **Names and keys**: "Cloc&k" in English, "Réve&il" in French, with the tooltips "Timer, favorites and
     hourly chime" / "Minuteur, favoris et carillon horaire"; the Focus tooltip becomes "TODO lists" / "Listes
     de tâches". K and I are the only letters of these words still free on the module bar and the Settings
     page (`tests/architecture/test_mnemonics.py`). New icon `assets/icons/module-clock.svg` (an alarm
     clock, in the style of the three others), rendered by the build self-check like them.
  6. **Numbers**: `ShellPageEnum.CLOCK = 4` and `ActionIdEnum.SHELL_SHOW_CLOCK = 101` (89 is the last action
     in use, 90 to 100 are retired by ADR-046). The module bar, the stacked pages and the snapshot index
     all follow `PAGE_ACTIONS` of the shell presenter, not the values.
  7. **Removed**: `ui.zone1_ratio_percent` (an ini that still has it stops the start, like any unknown key;
     an ini of release 1.0.0 is already refused since ADR-046) and the layout key `layout/focus_page/splitter`,
     which stays unread in `ui-state.ini` until "Reset layout" removes `layout/*`.
  8. **Minimum window width 800 pixels** (owner decision, 2026-12-09), instead of 1,000: the pages get at
     least 700 pixels, and each one fits (measured with the Windows fonts and both catalogs: Focus 282,
     Clock 324, Journal 466, Settings 216).
- Alternatives: keep zone 2 collapsible inside the Focus page (the owner asked for a separate module); a
  full-width Clock page (stretched buttons); switch to the Clock page when the timer rings (see item 4);
  the names "Timer" / "Minuteur", already used by the dialogs (the owner kept Clock / Réveil).
- Consequences: on the Focus page the countdown is not visible; the sound, the highlighted Clock button and
  the flashing taskbar button (when Concentrator is in the background) tell that the timer rings. The README
  screenshots of the Focus and Clock pages must be taken.

## ADR-048 — The Lock page blocks sites through the hosts file

- Status: accepted, owner request (2026-12-09): "Créer un nouveau module, qui se nomme Lock (ou Verrou en FRA).
  Le mettre en-dessous du module Focus. Objectif : bloquer l'accès à des URLs en utilisant le fichier hosts sur
  windows 11." Plan approved the same day with one choice of the owner: "je veux option A) : Demander l'UAC à
  chaque action. Pour le reste, suit tes recommandations." Branch `lock-page`.
- Context: the owner wants to block distracting sites from Concentrator: a list of sites written into the
  Windows hosts file, an unlock guarded by a small sum to type, 30 minutes of free time per sliding 3 hours,
  and the 10 sites most visited in Chrome over the last 24 hours. Writing the hosts file needs administrator
  rights; Concentrator must not run elevated for that (an elevated Concentrator would open the links of the
  tasks in an elevated browser, and its `%APPDATA%` would follow the account used to elevate).
- Decision:
  1. **A fifth page, Lock**, second in the module bar (Focus, Lock, Clock, Journal, Settings): "&Lock" /
     "Verr&ou", padlock icon `module-lock.svg`. `ShellPageEnum.LOCK = 5`, `ActionIdEnum` 102 to 109,
     `RenderSectionEnum` 24 to 28 (23 stays retired). L, O, C and K were all taken on the Settings page, so the
     English "Last chime at" moves its Alt letter to H ("Last c&hime at").
  2. **One UAC request per change** (option A): Lock, Unlock, the start and the end of the free time each
     start the **hosts helper** with `ShellExecuteExW` and the `runas` verb. The helper is a separate small
     program, `hosts-helper/ConcentratorHostsHelper.exe` next to `Concentrator.exe` (standard library only,
     built by `scripts/build.py`; `pythonw -m concentrator.hosts_helper` in development). It takes one argument,
     the path of a JSON request written in `paths.lock_exchange_dir`, applies it, empties the DNS cache and
     writes its answer next to the request; the application keeps accepting no command-line option. A declined
     request changes nothing (`LOCK_ELEVATION_CANCELLED`). At the end of the free time, a declined request is
     asked again `lock.relock_retry_seconds` later (60 s).
  3. **The helper trusts nothing in the request**: the action, every name (same `SiteLockRules` as the list),
     the retry values and the size are checked again; names can only be written with `0.0.0.0` and `::`;
     the hosts path comes from the registry (`DataBasePath` of the TCP/IP parameters), never from the
     request; it refuses a redirected exchange folder (junction or link) and never overwrites an existing
     answer.
  4. **Hosts file format**: a block between two comment lines (`# >>> Concentrator: blocked sites (do not edit
     this block) >>>` and `# <<< Concentrator: end of blocked sites <<<`) at the end of the file, one line per
     name and address: each site with and without `www.`, for IPv4 (`0.0.0.0`) and IPv6 (`::`). The rest of the
     file is handled as bytes and never rewritten; a name already mapped by the user's lines is not repeated.
     Unlocking removes the block only, which gives back the original bytes when the file ended with a line
     break (a missing final line break is added). A missing or repeated marker (`LOCK_HOSTS_BLOCK_DAMAGED`) or
     a UTF-16 file (`LOCK_HOSTS_ENCODING_UNSUPPORTED`) is never written.
  5. **Safe writing**: before each lock, the file without the block is copied to `hosts.concentrator.bak`
     next to it (a failed copy stops the lock); the new content goes to `hosts.concentrator.tmp`, is checked,
     then replaces the file with `os.replace`, retried with the `[storage]` retry values.
  6. **State**: the hosts file tells whether the sites are blocked; it is read at start and each time the
     page is shown. Only the free time lives in memory: Concentrator does not resume after a crash (owner
     request), the hosts file is then left as it is.
  7. **Free time**: its length is fixed when it starts, the time left of the allowance (`lock.free_minutes`
     within `lock.free_window_minutes`, at least `lock.min_free_seconds` to start). "End free time" blocks the
     sites again and keeps the rest. Periods are stored in `[site_lock]` (planned end at start, real end when
     the block is back, late included), so restarting does not reset the allowance. Quitting Concentrator,
     or opening another data file, during the free time blocks the sites again first (one UAC request); at the
     end of the Windows session no request can be shown, so nothing is done then (deviation from the plan).
  8. **List**: stored in `[site_lock]` when the user clicks Lock (no separate save); read-only while the sites
     are blocked or free. Names are normalized (scheme, path, port, user and final dot removed, lower case);
     wildcards and IP addresses are refused; an accented name must be typed in its `xn--` form (the plan
     converted it to punycode; the domain would have had to catch the exceptions of the `idna` codec).
  9. **Unlock question**: `lock.challenge_terms` numbers between `lock.challenge_min_term` and
     `lock.challenge_max_term` (3 numbers from 1 to 9) drawn with `secrets`; a wrong answer draws new numbers.
     Also asked to unlock during the free time; not asked for the free time.
  10. **Most visited sites**: `paths.chrome_history_file` (Default profile) and its journal are copied to a
      temporary folder and read with `sqlite3` (visits since `lock.history_hours`, frames inside pages left
      out), grouped by host without `www.`, `lock.top_sites_count` shown. Nothing is stored or logged.
  11. **Threads**: every hosts change, the UAC request it waits for and the history reading run on the
      existing writer thread, through the new `BackgroundWorkerPort` that `WriterThread` implements; no new
      thread. A UAC request left open delays a save of the data file until it is answered.
  12. **Data file**: an optional `[site_lock]` section (`sites`, `free_periods`); schema version 2 is kept
      (additive section; a file without it gets it at the next save). New ini section `[lock]` and keys
      `paths.lock_exchange_dir` and `paths.chrome_history_file`.
  13. **Errors**: category `LOCK = 8`, codes `8xxx` (sites, free time and question `80xx`, hosts file `81xx`,
      administrator request and helper `82xx`, browser history `83xx`).
  14. **Guards**: furryp isolates `domain.site_lock` from the other features and keeps `concentrator.hosts_helper`
      free of Qt, pydantic, the application and the presentation (owner approval through "suit tes
      recommandations"); architecture tests: only the Chrome reader imports `sqlite3`, only the hosts path
      reads the registry, only the elevation adapter uses `runas`; the file writers list names the new
      adapters.
- Alternatives: run Concentrator elevated (links opened elevated, another `%APPDATA%`); give the user write
  access to the hosts file (any program could then redirect a bank site); a scheduled task with the highest
  rights or a Windows service (one UAC request only, but more to install, update and remove: the owner chose
  option A); restoring `hosts.bak` to unlock (would lose the lines other programs, such as Docker, added in the
  meantime).
- Consequences: each change shows the Windows UAC request (from a background window it may only flash in the
  taskbar); declining it at the end of the free time keeps the sites open until accepted. A connection already
  open in a browser (a video playing) may go on until the page is reloaded; Chrome watches the hosts file
  itself. Sub-domains (`m.youtube.com`) must be listed one by one. Changing the Windows clock can bypass the
  free time allowance. The bundle grows by the helper (12.3 MB once trimmed) and SQLite (1.9 MB).
- Amendment (owner request, 2026-12-09, after the review report): `lock.relock_retry_seconds` 30 instead of 60,
  and each row of the most visited sites has a **Copy** button that puts its site in the clipboard
  (`ActionIdEnum.LOCK_COPY_SITE = 110`, through the `ClipboardPort` of the
  journal; the site is not logged). The buttons sit in a fourth column of the table (index widgets), after the
  table and before "Read Chrome history" in the Tab order.
- Amendment 2 (owner decision, 2026-12-10: "Je veux le 2"): **the free time counts per fixed cycle**, not in a
  sliding window (supersedes item 7 there). The first free period starts a cycle of `lock.free_window_minutes`;
  every period started during it uses its `lock.free_minutes`; when the cycle is over the whole allowance is
  back at once, and the next free period starts a new cycle. A period belongs to the cycle it started in, even
  if it ends after it. The owner found the sliding window misleading: on 2026-12-10 a free time taken 3 hours
  after the previous one got 18 minutes, because the previous one still counted until 3 hours after its end.
  The data file keeps the same `free_periods` (no schema change): only the periods of the running cycle are
  kept. The Lock page shows when the whole allowance is back ("all 30 min back at 20:16").
