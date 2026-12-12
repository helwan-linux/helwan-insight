import os, sys, types, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, "..", "helwan-insight", "src"))
import qt_stub; qt_stub.install()
# matplotlib's Qt canvas needs a real Qt: replace it with a canvas stub (figure drawing is tested separately in test_core)
fake = types.ModuleType("matplotlib.backends.backend_qt5agg")
class FigureCanvasQTAgg:
    def __init__(self, fig): self.figure = fig
    def draw_idle(self): pass
fake.FigureCanvasQTAgg = FigureCanvasQTAgg; sys.modules["matplotlib.backends.backend_qt5agg"] = fake
import pandas as pd
from PyQt5.QtCore import Qt
from utils import i18n
from utils.i18n import tr
from qt_stub import FileDlg, MsgBox
import ui.common as common
import ui.pages.clean as clean_mod
from ui.main_window import MainWindow, PAGES

class FakeForm:
    queue = {}
    def __init__(self, parent, title, fields, help_text=None, ok_key="btn_apply"):
        self.fields = fields; self.title = title
        for f in fields:  # every label / item the dialog builds must be translatable text
            assert isinstance(f.get("label", ""), str)
    def exec_(self): return 1
    def values(self):
        ov, out = FakeForm.queue.get("next", {}), {}
        for f in self.fields:
            k = f["key"]
            if k in ov: out[k] = ov[k]; continue
            if f["kind"] == "combo": out[k] = f.get("default") if f.get("default") is not None else f["items"][0][1]
            elif f["kind"] == "multi": out[k] = list(f.get("default") or [f["items"][0][1]])
            elif f["kind"] == "check": out[k] = bool(f.get("default"))
            elif f["kind"] == "number": out[k] = f.get("default", 0)
            else: out[k] = "x"
        return out
clean_mod.FormDialog = FakeForm
class FakeFilter:
    def __init__(self, parent, cols): self.cols = cols
    def exec_(self): return 1
    def values(self): return {"logic": "and", "mode": "keep"}
    def conditions(self): return [["age", ">=", 19]]
clean_mod.FilterDialog = FakeFilter

w = MainWindow()
assert len(w.pages) == len(PAGES) == 8
w.load_sample("students"); assert w.df is not None and w.df.shape[0] == 244
for key in list(w.pages):  # every page refreshes without errors, in both languages
    w.go(key)
# ---- overview + auto-clean
ov = w.pages["nav_overview"]; w.go("nav_overview"); assert ov.profile and ov.auto_btn._enabled
n_issues = ov.issues_lay.count() if hasattr(ov.issues_lay, "count") else 0
# ---- cleaning through the page methods (dialog values faked)
cp = w.pages["nav_clean"]; w.go("nav_clean")
before = w.df.shape
FakeForm.queue["next"] = {"strategy": "median", "columns": ["score"]}; cp.fill_missing(); assert w.df["score"].isna().sum() == 0
FakeForm.queue["next"] = {}; cp.duplicates(); assert w.df.shape[0] < before[0]
FakeForm.queue["next"] = {"column": "study_hours", "action": "clip", "rule": "iqr", "k": 1.5}; cp.outliers()
FakeForm.queue["next"] = {"columns": ["major"], "case": "title"}; cp.text_cleanup()
FakeForm.queue["next"] = {"columns": ["score"], "method": "zscore", "inplace": False}; cp.scale(); assert "score_zscore" in w.df
FakeForm.queue["next"] = {"column": "gender", "method": "onehot"}; cp.encode(); assert "gender_Male" in w.df.columns
FakeForm.queue["next"] = {"old": "age", "new": "years"}; cp.rename(); assert "years" in w.df.columns
FakeForm.queue["next"] = {"column": "years", "to": "float", "coerce": True}; cp.change_type()
FakeForm.queue["next"] = {"name": "ratio", "expr": "score / study_hours"}; cp.computed(); assert "ratio" in w.df.columns
FakeForm.queue["next"] = {"column": "score", "ascending": False}; cp.sort()
cp.filter_rows()
FakeForm.queue["next"] = {"target": "rows", "columns": [], "how": "any"}; cp.drop_missing()
FakeForm.queue["next"] = {"columns": ["ratio"]}; cp.drop_columns()
assert len(w.dh.log) >= 10 and cp.history.count() if hasattr(cp.history, "count") else True
# error path: invalid op shows a message instead of crashing
MsgBox.warned.clear(); FakeForm.queue["next"] = {"old": "nope", "new": "z"}; cp.rename(); assert MsgBox.warned, "error dialog expected"
# undo / redo / reset
w.undo(); w.redo(); w.pages["nav_clean"].reset_all(); assert w.df.shape == w.dh.original.shape
# ---- data page filter + sort
dp = w.pages["nav_data"]; dp.search._text = "Math"; dp.apply_filter(); assert dp.model.rowCount() < len(w.df)
dp.toggle_sort(4); dp.toggle_sort(4); assert dp.sort_col == w.df.columns[4] and not dp.sort_asc
# ---- charts: every kind draws without error in both languages
vp = w.pages["nav_charts"]; w.go("nav_charts")
for lang in ("en", "ar"):
    i18n.set_language(lang)
    for i, kind in enumerate(vp.kind._citems):
        vp.kind.setCurrentIndex(i); vp.on_kind(); vp.redraw()
i18n.set_language("en")
vp.set_chart("scatter", x="study_hours", y="score", reg=True); vp.smart(); vp.copy_image if False else None
# ---- statistics page
sp = w.pages["nav_stats"]; w.go("nav_stats")
sp.run_desc(); assert sp.d_table._tr is not None
sp.run_corr(); sp.show_heatmap()
for i, (_, kind) in enumerate(sp.t_kind._citems):
    sp.t_kind.setCurrentIndex(i); sp._update_test_form(); sp.run_test()
    html = sp.t_out._text if hasattr(sp.t_out, "_text") else ""
sp.t_kind.setCurrentIndex(0); sp.t_mode.setCurrentIndex(1); sp._update_test_form(); sp.t_grp.setCurrentIndex(sp.t_grp.findData("gender")); sp.run_test()
res = __import__("core.analysis", fromlist=["x"]).run_test(w.df, "ttest_ind", mode="groups", value="score", group="gender")
for lang in ("en", "ar"):
    i18n.set_language(lang); h = sp.result_html(res); assert "p =" in h and ("<h2>" in h)
i18n.set_language("en")
sp.r_y.setCurrentIndex(sp.r_y.findData("score")); sp.r_x.selectedItems  # selection via items
for it in sp.r_x._it:
    if it.data(Qt.UserRole) in ("study_hours", "sleep_hours"): it.setSelected(True)
sp.run_reg(); assert sp.model and sp.model["r2"] > 0.3; sp.predict(); sp.show_fit()
sp.run_group(); sp.group_chart()
# ---- export
import core.report as rep
ep = w.pages["nav_export"]
FileDlg.path = (os.path.join(tempfile.mkdtemp(), "r.html"), ""); ep.export_report(); assert os.path.getsize(FileDlg.path[0]) > 20000
FileDlg.path = (os.path.join(tempfile.mkdtemp(), "s.py"), ""); w.dh.apply({"op": "drop_duplicates"}); ep.export_script()
FileDlg.path = (os.path.join(tempfile.mkdtemp(), "p.csv"), ""); ep.export_profile(); assert os.path.exists(FileDlg.path[0])
FileDlg.path = (os.path.join(tempfile.mkdtemp(), "d.xlsx"), ""); w.save_dialog(); assert os.path.exists(FileDlg.path[0])
# ---- open a real file, recent files, language + theme rebuilds
p = os.path.join(tempfile.mkdtemp(), "t.csv"); pd.DataFrame({"a": [1, 2, 3], "b": ["x", "y", "z"]}).to_csv(p, index=False)
w.open_file(p); assert w.df.shape == (3, 2)
w.open_file(os.path.join(os.path.dirname(p), "missing.csv")); assert MsgBox.warned
w.set_language_code("ar"); assert i18n.is_rtl() and tr("nav_clean") == "التنظيف"
for key in list(w.pages): w.go(key)
w.set_theme("dark"); w.set_language_code("en")
# ---- no-data state never crashes
w2 = MainWindow()
for key in list(w2.pages): w2.go(key)
for fn in (w2.pages["nav_clean"].fill_missing, w2.pages["nav_clean"].outliers, w2.pages["nav_stats"].run_desc, w2.pages["nav_stats"].run_test, w2.pages["nav_stats"].run_reg,
           w2.pages["nav_export"].export_report, w2.pages["nav_charts"].smart, w2.save_dialog, w2.undo, w2.redo): fn()
print("INSIGHT UI SMOKE TEST PASSED")
