# Clock page code review: findings and fixes

Branch `clock-page`; not pushed. The review covered `main..cb2e38d` (the two commits of the Clock page) and the
owner's uncommitted change of the minimum window width (1,000 to 800 pixels). It reported 8 findings and the
agent added 1; 7 are fixed and 2 stay open by choice. Fixes approved by the owner on 2026-12-09 ("Suit tes
recommandations"). Decisions in ADR-047 (items 3, 6 and 8).

Findings 1 and 2 were reproduced with failing UI tests before the fix, and finding 3 with the failing gate.

## Findings and fixes

| # | Severity | Finding | Fix |
|---|---|---|---|
| 1 | important | The Clock column was capped at `ui.clock_page_width_px` (`setMaximumWidth`) without regard to its content. When the timer needs more width (`timer_font_size_px` up to 400, `clock_page_width_px` down to 320), the digits were cut. The old zone 2 sat in a splitter that respects minimum sizes. | The column prefers the ini width, never takes more (horizontal `Maximum` policy on a size hint of `max(ini width, content minimum)`), narrows with the page and never gets narrower than its content. Tests: the column has the ini width when its content is narrower, stays at that width on a 2,500-pixel page, narrows with the page down to its content, and is never narrower than its content. |
| 2 | important | Same cause: with the content wider than the column and a `Maximum` vertical policy, the favorites were laid out for the wrong width and lost their lower rows (12 favorites: 128 of the 398 pixels they need). With the shipped ini and the Windows fonts, the content (324 pixels) fits in 480 and the 12 favorites showed whole: the review's first reading, "lost with the default settings", came from the long catalog keys of the fake translator. | Fixed with 1; the vertical policy is `Preferred` (the page stretch holds the free height). Test: 12 favorites with a timer wider than the ini width keep every row. |
| 3 | important | The minimum window width of 800 pixels made `test_close_exports_the_layout_and_restore_reapplies_it` fail: a restored 1,000-pixel window is shrunk to the 800-pixel offscreen screen, which the 1,000-pixel minimum used to prevent. | The test saves and restores 800 × 640. |
| 4 | nit | The 800-pixel minimum was not recorded. | ADR-047 item 8 (with the measured minimum width of each page), `CHANGELOG.md`. |
| 5 | nit | The order of the pages lived in three places (`MODULE_ICON_FILES`, the page tuple of `MainWindow`, `PAGE_ACTIONS`); the docstring of `ShellPageEnum` and ADR-047 item 6 named only the last one. | The module bar and the stacked pages follow `PAGE_ACTIONS` (`PAGE_ORDER`). Test: each module button shows its own page. |
| 6 | nit | `bootstrap/shell.py` still said the Focus button is highlighted while the timer rings. | Says the Clock button. |
| 7 | nit | `AGENTS.md` §8.5 listed the pages without `ClockPage`. | Added. |
| 8 | nit | `USAGE.md` said the favorites wrap and the column narrows "when the window is narrow"; with a page at least 700 pixels wide, the column keeps 480 pixels. | The favorites wrap when they do not fit on one row; the column is wider if the timer needs it. |
| 9 | nit (agent) | `CHANGELOG.md` listed "Added" after "Removed". | Keep a Changelog order: Added, Changed, Removed. |

Open by choice: the README image links (`docs/images/` does not exist yet; the owner takes the screenshots),
and the owner's edit of the phase 0 spec, whose ini snippet still shows `zone1_ratio_percent` (the specs record
what each phase was asked).

## Measures (Windows fonts, English and French catalogs)

Minimum widths: Focus page 282 pixels, Clock column 324, Journal page 466, Settings page 216. All fit in the 700
pixels a page gets at the 800-pixel minimum window width. With 12 favorites, the Clock column is 480 pixels wide
and the favorites panel gets the 192 pixels it needs.

## Gates

`uv run python scripts/check.py`: ruff format, ruff check, basedpyright, furryp, pytest (3,049 tests) and the
coverage gate passed (domain 99.79 %, application 99.43 %, presentation 99.09 %, overall 98.43 %).
