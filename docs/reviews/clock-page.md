# Clock page: report

Branch `clock-page`, from `main` (`4bc9a09`); not pushed. Owner request (2026-12-09): move the timer panel of
the Focus page to a new module under Focus, give the whole width of the Focus page to the task list, and
translate the new module in French and English. Plan approved the same day ("Suit tes recommandations").
Decisions in ADR-047.

## Summary

| Commit | Content |
|---|---|
| `db24318` `feat(ui)!` | `ClockPage` (timer, favorites, special options in a centered column); `FocusPage` without zone 2 and its horizontal splitter; Clock button second in the module bar, highlighted while the timer rings on another page; `ShellPageEnum.CLOCK = 4`, `ActionIdEnum.SHELL_SHOW_CLOCK = 101`; `module-clock.svg`; "Cloc&k" / "Réve&il" and tooltips; `ui.clock_page_width_px` replaces `ui.zone1_ratio_percent`; `layout/focus_page/splitter` no longer used. |
| `1a3529d` `fix(ui)` | Code review fixes: the Clock column never narrower than its content, page order from `PAGE_ACTIONS`, minimum window width 800 pixels (owner). See `clock-page-code-review.md`. |
| docs commits | ADR-047, `AGENTS.md` (diagram, glossary), `USAGE.md`, `README.md`, `CHANGELOG.md` (Unreleased), this report. |

## Decisions approved with the plan

1. Names: "Clock" / "Réveil", Alt+K / Alt+I (the only free letters of these words on the module bar and the
   Settings page).
2. The Clock page shows a column centered on the page, 480 pixels wide by default (`ui.clock_page_width_px`),
   narrower when the page is; the timer digits keep their size.
3. No automatic switch to the Clock page when the timer rings: the Clock button is highlighted, as the Focus
   button was.
4. `ui.zone1_ratio_percent` is removed from `concentrator.ini`.
5. The owner takes the README screenshots.

## Deviations from the plan

1. **Wiring of the timer panels**: `MainWindow` no longer connects the timer, favorites and special options
   itself; `ClockPage.connect_presenters` does it, as `JournalPage` and `FocusPage` do for their panels.
2. **More docstrings than listed**: every "zone 1" and "zone 2" of the domain, presentation and ui
   docstrings now names the Focus page or the Clock page (no "zone" left in the code).

## Gates

`uv run python scripts/check.py`:

```
ruff format    passed
ruff check     passed
basedpyright   passed
furryp         passed
pytest         passed (3,049 tests, after the code review)
coverage gate  passed
```

| Scope | Coverage | Minimum |
|---|---|---|
| domain | 99.79 % | 80 % |
| application | 99.43 % | 75 % |
| presentation | 99.09 % | 70 % |
| overall | 98.43 % | 70 % |

`uv run python scripts/build.py`: build complete, 70.6 MB, self-check passed (it renders every module icon,
the new clock icon included).

New or changed tests: order of the four module buttons, Clock page shown second, Clock button highlighted
while ringing on the Focus, Journal or Settings page and not on the Clock page, Focus page with only the
vertical table / details splitter, Clock column 480 pixels wide and centered, French label and tooltip of
the Clock button after a language switch, keyboard order of the Focus and Clock pages, Alt letters of the
module bar, `clock_page_width_px` in the ini loader.

## Manual checks for the owner (the GUI cannot be inspected by the agent)

1. Module bar: Focus, Clock (alarm clock icon), Journal, Settings, top to bottom. Alt+K (English) and Alt+I
   (French) open the Clock page; the tooltips read "Timer, favorites and hourly chime" / "Minuteur, favoris
   et carillon horaire", and Focus reads "TODO lists" / "Listes de tâches".
2. Focus page: the task list uses the whole width; no splitter on the right; Ctrl+N still opens the task
   dialog. With a layout saved by an earlier build, the task columns keep their saved widths: if the task
   column does not take the new width, **Reset layout** (Settings) gives the default widths.
3. Clock page: timer, favorites and special options at the top, in a centered column; resize the window
   down to its minimum width (800 pixels), the column stays whole and centered. With 12 favorites (or a
   larger `timer_font_size_px` in `concentrator.ini`), every favorite and every digit stays visible.
4. Start a 10-second timer, go to the Focus page: when it rings, the Clock button is highlighted; open
   the Clock page, **OK** stops the alarm and the highlight goes. Same from the Journal page.
5. Switch the language with the status bar button on each page: the Clock button text and tooltip change at
   once.
6. Narrow the window to 800 pixels on the Focus, Journal and Settings pages: nothing is cut.
7. Run `dist/Concentrator/Concentrator.exe` with the shipped `concentrator.ini`.

## Open questions (default in parentheses)

1. The README links to `docs/images/focus-page.png` and `docs/images/clock-page.png` (and the Journal and
   Settings screenshots), but `docs/images/` does not exist yet. (The owner takes the four screenshots.)
2. On the Focus page the remaining time is not visible. (Leave it so; a countdown on the Clock button
   would be a new feature to ask for.)
