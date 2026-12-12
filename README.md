# 📊 Helwan Insight 2.0

Data analysis for students — load a file, find problems, clean, chart, test. English + Arabic (RTL), light/dark.

```
hel-insight                 # open the app (or drop a file on the window)
hel-insight data.csv        # open a file directly
```

## Features
- **Open anything**: CSV / TSV (encoding + delimiter auto-detected, incl. Arabic cp1256), Excel (sheet chooser), JSON; drag & drop; recent files.
- **Quality check**: score + findings (missing, duplicates, outliers, wrong types, stray spaces…) with one-click fixes and **Auto-clean**.
- **13 cleaning tools** with undo/redo and history: fill / drop missing, duplicates, change type, rename, delete columns, outliers (IQR / Z-score), scaling, encoding, row filter, sort, text cleanup, computed columns.
- **11 charts**: histogram (+KDE), box, violin, bar (counts or aggregates), pie, scatter (+trend line, colour groups), line, correlation heatmap, pair plot, Q-Q plot, missing-values chart. Save PNG/SVG/PDF or copy.
- **Statistics with plain-language results**: descriptive stats, correlation matrix, t-tests (Welch / paired), ANOVA, Mann-Whitney, Kruskal-Wallis, chi-square, correlation tests, normality tests (all with effect sizes), multiple regression with prediction, group summaries.
- **Export**: self-contained HTML report (charts included), cleaned data (CSV/Excel/JSON), a **Python script that reproduces every cleaning step**, column profile CSV.

## What was fixed vs 1.0
| Problem in 1.0 | Fix |
|---|---|
| Language switching never worked (translator type check always failed) and `.mo` files were required | built-in dictionaries, instant switch, **every** string in both languages (tested) |
| Filling missing values used chained `inplace` calls → silently did nothing on modern pandas | rewritten for pandas 2/3, covered by tests |
| Dialogs/crashes (`self.parent` used as a widget, `int` conversion with NaN, dummy fallbacks) | all operations are validated, report errors in a dialog, never crash |
| Excel files failed on a clean install (openpyxl missing) | declared dependency + clear message |
| Table filled cell-by-cell (slow) | virtual table model, handles very large files, highlights missing cells |
| Charts were fixed single-column plots with seaborn dependency | chart builder with X / Y / group, no seaborn needed |

## Layout
`src/core` (data engine, analysis, charts, report — no Qt), `src/ui` (PyQt5), `src/utils` (translations), `tests/`.
Run tests: `python3 tests/test_core.py` and `python3 tests/test_ui_smoke.py`.

Optional for Arabic text inside charts: `python-arabic-reshaper python-bidi`.
