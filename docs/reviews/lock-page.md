# Lock page: report

Branch `lock-page`, from `main` (`9952bd6`); not pushed. Owner request (2026-12-09): a new module "Lock" /
"Verrou" under Focus that blocks sites through the Windows hosts file, with an unlock question, 30 minutes of
free time per sliding 3 hours and the 10 sites most visited in Chrome over the last 24 hours. Plan approved
the same day: "je veux option A) : Demander l'UAC à chaque action. Pour le reste, suit tes recommandations."
Decisions in ADR-048.

## Summary

| Commit | Content |
|---|---|
| `aef58de` `feat(lock)` | Domain `site_lock` (host names, list, free time ledger, rules, unlock question, ranking), error codes `8xxx`; `[site_lock]` section (schema version 2 kept) and `[lock]` ini section; hosts file block (bytes), safe rewriting and `.bak`; request and answer files of the hosts helper; `ShellExecuteExW` `runas` launcher; DNS flush; registry path of the hosts file; Chrome history reader (`sqlite3` on a copy); `SiteLockEngine` and the most visited sites on the writer thread; furryp contracts. |
| `29220d7` `feat(ui)` | Lock page (2x2 grid), unlock dialog, module bar button and icon, catalogs EN/FR, mnemonics, `ShutdownPresenter.run_before_close` (blocks the sites again when quitting during the free time), bootstrap wiring, build of `ConcentratorHostsHelper.exe`, self-check of SQLite and of the helper. |
| `6743ac7` `docs` | ADR-048, `AGENTS.md`, `USAGE.md`, `README.md`, `CHANGELOG.md`, this report. |
| `c120d3a` `build` | The helper bundle trimmed like the application: 21.9 MB to 12.3 MB. |

## Decisions approved with the plan

1. One UAC request per change (option A of the owner): Concentrator never runs elevated; the hosts helper does,
   once per change.
2. Each site blocked with and without `www.`, for IPv4 `0.0.0.0` and IPv6 `::`.
3. Unlock removes the block only; `hosts.concentrator.bak` (the file without the block) is written before each
   lock; no "restore" button.
4. A site already mapped by the user's own lines is not repeated in the block.
5. The list is stored when locking, and read-only while the sites are blocked or free.
6. Free time: its length is the time left of the allowance when it starts; "End free time" keeps the rest; at
   least 1 minute to start; periods stored in the data file.
7. Quitting or opening another data file during the free time blocks the sites first; a crash leaves the hosts
   file as it is.
8. The unlock question is also asked during the free time, never for the free time; a wrong answer draws new
   numbers.
9. Chrome Default profile only, `http`/`https` visits grouped by host without `www.`; no "add to the list"
   button.
10. Every blocking job on the existing writer thread; no new thread.
11. `[site_lock]` is an optional section; schema version 2 is kept.
12. "&Lock" / "Verr&ou"; the English "Last chime at" moves to Alt+H.
13. `furryp.json`: `domain.site_lock` isolated, `hosts_helper` kept small (contracts added, none weakened).

## Deviations from the plan

1. **The hosts helper is a separate small executable** (`hosts-helper/ConcentratorHostsHelper.exe`, 12.3 MB
   after trimming) rather than Concentrator itself: Windows does not pass environment variables to an elevated
   process, and the application keeps accepting no command-line option. The helper takes one argument, the
   path of its request.
2. **Accented site names** must be typed in their `xn--` form: converting them in the domain would have meant
   catching the exceptions of the `idna` codec there (no logging in the domain).
3. **End of the Windows session during the free time**: no UAC request can be shown then, so the sites are not
   blocked again (they are when Concentrator quits normally or another data file opens).
4. **Hosts file path**: read from the registry (`DataBasePath` of the TCP/IP parameters) rather than an ini key,
   so that the helper never takes a path from its request.
5. **A declined request at the end of the free time** is asked again every `lock.relock_retry_seconds` (30 s)
   until accepted; the real end of the free time (late included) is what counts in the allowance.
6. **Layout**: a 2x2 grid (state | hosts file, then list | most visited sites) instead of two columns, and
   "Read Chrome history" under the table, so that Tab follows the reading order.
7. **`bootstrap/window_dialogs.py`**: the dialogs attached over the window moved out of `bootstrap/shell.py`,
   which went over the Halstead volume of a file.

## Gates

`uv run python scripts/check.py`:

```
ruff format    passed
ruff check     passed
basedpyright   passed
furryp         passed
pytest         passed (3,413 tests)
coverage gate  passed
```

| Scope | Coverage | Minimum |
|---|---|---|
| domain | 99.73 % | 80 % |
| application | 99.01 % | 75 % |
| presentation | 99.06 % | 70 % |
| overall | 98.13 % | 70 % |

`uv run python scripts/build.py`: build complete; `Concentrator` 72.5 MB (70.6 MB before: SQLite),
`hosts-helper` 12.3 MB; self-check passed; the helper starts (exit code 2 without argument). The frozen helper
also answered an unlock request on the real hosts file without administrator rights: no block found, nothing
written (same size and date), DNS cache emptied, empty answer.

New tests: host names and their rules, the sliding free time, the rules of the lock, the ranking of visits;
`[site_lock]` round trip and errors with their file path; the hosts block on bytes (CRLF and LF, no final line
break, user lines kept, block replaced, damaged block, UTF-16); the editor on real files (backup, retries,
refused replace, write failures); the whole request and answer exchange with the helper run in-process; the
Chrome history on a synthetic SQLite database; the engine (lock, unlock, free time, automatic end, declined and
retried relock, relock at exit, another data file); the presenters; the page and the unlock dialog with real
widgets; the keyboard order of the page and of the dialog; the mnemonics of both windows; the self-check and
the build commands.

## Manual checks for the owner (the GUI and UAC cannot be inspected by the agent)

1. Module bar: Focus, Lock (padlock), Clock, Journal, Settings. Alt+L (English) and Alt+O (French) open the
   Lock page; on the Settings page, Alt+H reaches "Last chime at".
2. Type `www.youtube.com` and `reddit.com`, click **Lock**: Windows shows its UAC request with
   "ConcentratorHostsHelper"; accept. The state reads "Sites blocked", the list is read-only, the hosts block
   shows "Yes (4 blocked names)" and a modification time of now. Open
   `C:\Windows\System32\drivers\etc\hosts` in Notepad: your lines are unchanged and the block is at the end;
   `hosts.concentrator.bak` is next to it. In Chrome, `youtube.com` and `www.youtube.com` no longer load
   (reload an open tab).
3. Click **Lock** again with the request declined (**No**): "The administrator request was declined: nothing
   was changed."
4. **Unlock...**: type a wrong sum: new numbers and an error; type the right one, accept the UAC request: the
   sites load again and the hosts file is byte for byte as before (compare with `hosts.concentrator.bak`).
5. Lock, then **Free time**: the countdown starts at 30:00; **End free time** blocks again (one request) and the
   free time line shows what is left (30 minutes at most). Start it again and let it end (or set `free_minutes = 1` in
   `concentrator.ini` to wait less): a UAC request appears by itself at the end; decline it once, it comes back a
   30 seconds later.
6. During a free time, quit Concentrator: a UAC request blocks the sites before it closes.
7. **Read Chrome history** with Chrome open: up to 10 sites with their visits; with Chrome never installed, the
   message about the Default profile. **Copy** on a row, then Ctrl+V in the list: the site is pasted; the line
   under the table says it was copied.
8. Language button: every text of the page and of the unlock dialog switches.
9. Narrow the window to 800 pixels on the Lock page: nothing is cut.
10. Run `dist\Concentrator\Concentrator.exe` (with its `hosts-helper` folder) and repeat step 2 once.
11. If an antivirus other than Microsoft Defender is installed, check that it lets the helper change the hosts
    file (otherwise "Windows refused to change the hosts file").

## Changes asked after the report

1. `relock_retry_seconds` 30 instead of 60 (`concentrator.ini`, `[lock]`).
2. A **Copy** button on each row of the most visited sites: the site goes to the clipboard and the line under
   the table says so (the site is not logged). Tab reaches the buttons after the table, before "Read Chrome
   history".
3. Free time per **fixed cycle of 3 hours** started by the first free time, instead of a sliding window (2026-12-10,
   ADR-048 amendment 2): the 30 minutes come back all at once when the cycle ends, and the page shows when.
   Manual check: take 5 minutes of free time, then the line reads "25 min of 30 min; all 30 min back at"
   3 hours after the start; at that time "Free time" gives 30 minutes again.

## Open questions (default in parentheses)

1. The UAC request shows "ConcentratorHostsHelper" from an unknown publisher (the helper is not signed). (Keep it
   so; signing is a release matter.)
2. Starting a lock from a window in the background may make Windows show the UAC request only as a flashing
   taskbar button, which happens at the automatic end of the free time. (Keep it so: the request waits there.)
3. The README screenshots do not show the Lock page yet. (The owner takes `docs/images/lock-page.png` with the
   other screenshots.)
