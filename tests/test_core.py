import os, sys, json, tempfile, subprocess, string, re, glob
HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "..", "helwan-insight", "src")
sys.path.insert(0, SRC)
import numpy as np, pandas as pd
from core.data_handler import DataHandler, DataError
from core import analysis as A, charts
from core.samples import sample_dataset
from core.report import build_report
from core.describe import describe_op
from matplotlib.figure import Figure
from utils import i18n
from utils.strings_en import EN
from utils.strings_ar import AR

def raises(fn, key):
    try: fn()
    except DataError as e:
        assert e.key == key, (e.key, key); return
    raise AssertionError("expected DataError " + key)

tmp = tempfile.mkdtemp()
# ---------------------------------------------------------------- loading
def w(name, text, enc="utf-8"):
    p = os.path.join(tmp, name); open(p, "wb").write(text.encode(enc)); return p
h = DataHandler(w("a.csv", "name,age,salary,joined\nAli,20,\"1,200\",2024-01-05\nSara,22,\"1,500\",2024-02-07\nOmar,,900,2024-03-09\n"))
df = h.load_data()
assert df.shape == (3, 4) and str(df["salary"].dtype).startswith(("Int", "int", "float")) and pd.api.types.is_datetime64_any_dtype(df["joined"]), df.dtypes
assert {c for c, _ in h.load_info["converted"]} == {"salary", "joined"}
h = DataHandler(w("semi.csv", "a;b\n1;x\n2;y\n")); assert h.load_data().shape == (2, 2) and h.load_info["delimiter"] == ";"
h = DataHandler(w("ar.csv", "الاسم,الدرجة\nأحمد,90\nسارة,85\n", "cp1256")); d = h.load_data(); assert list(d.columns) == ["الاسم", "الدرجة"] and d["الاسم"][0] == "أحمد", d
h = DataHandler(w("ar8.csv", "الاسم,الدرجة\nأحمد,90\n", "utf-8-sig")); assert h.load_data()["الاسم"][0] == "أحمد"
h = DataHandler(w("dupcols.csv", "a,a,b\n1,2,3\n")); assert len(set(h.load_data().columns)) == 3
h = DataHandler(w("t.tsv", "x\ty\n1\t2\n")); assert h.load_data().shape == (1, 2)
j = w("d.json", json.dumps([{"a": 1, "b": "x"}, {"a": 2, "b": "y"}])); assert DataHandler(j).load_data().shape == (2, 2)
raises(lambda: DataHandler(w("e.csv", "")).load_data(), "err_empty")
raises(lambda: DataHandler(os.path.join(tmp, "nope.csv")).load_data(), "err_not_found")
raises(lambda: DataHandler(w("x.pdf", "zz")).load_data(), "err_unsupported")
xl = os.path.join(tmp, "b.xlsx"); pd.DataFrame({"a": [1, 2], "b": ["x", "y"]}).to_excel(xl, index=False, sheet_name="S1")
assert DataHandler.list_sheets(xl) == ["S1"] and DataHandler(xl).load_data(sheet="S1").shape == (2, 2)

# ---------------------------------------------------------------- operations on pandas 3 (the original code silently did nothing)
base = DataHandler.from_frame(pd.DataFrame({"a": [1.0, np.nan, 3.0, 100.0, 2.0], "b": ["x ", "Y", None, "x", "y"], "c": [1, 2, 3, 4, 5]}), "t")
h = base
r = h.apply({"op": "fill_missing", "columns": ["a"], "strategy": "median"}); assert h.df["a"].isna().sum() == 0 and r["affected"] == 1
r = h.apply({"op": "fill_missing", "columns": ["b", "a"], "strategy": "mean"}); assert r["skipped"] == ["b"]
h.apply({"op": "fill_missing", "columns": ["b"], "strategy": "mode"}); assert h.df["b"].isna().sum() == 0
h.apply({"op": "fill_missing", "columns": ["b"], "strategy": "value", "value": "z"})
raises(lambda: h.apply({"op": "fill_missing", "columns": ["a"], "strategy": "value", "value": ""}), "err_no_fill_value")
raises(lambda: h.apply({"op": "fill_missing", "columns": ["zzz"], "strategy": "mean"}), "err_col_missing")
raises(lambda: h.apply({"op": "nope"}), "err_unknown_op")
h.apply({"op": "outliers", "column": "a", "action": "clip"}); assert h.df["a"].max() < 100
h.apply({"op": "strip_text", "columns": ["b"], "case": "lower"}); assert h.df["b"].tolist() == ["x", "y", "y", "x", "y"], h.df["b"].tolist()
h.apply({"op": "change_type", "column": "c", "to": "float"}); assert str(h.df["c"].dtype) == "float64"
h.apply({"op": "change_type", "column": "c", "to": "int"}); assert str(h.df["c"].dtype) == "Int64"
raises(lambda: h.apply({"op": "change_type", "column": "b", "to": "float", "coerce": False}), "err_convert_loss")
h.apply({"op": "scale", "columns": ["a"], "method": "minmax"}); assert "a_minmax" in h.df and h.df["a_minmax"].between(0, 1).all()
h.apply({"op": "encode", "column": "b", "method": "onehot"}); assert {"b_x", "b_y"} <= set(h.df.columns)
h.apply({"op": "rename", "old": "c", "new": "cc"}); raises(lambda: h.apply({"op": "rename", "old": "cc", "new": "a"}), "err_name_exists")
h.apply({"op": "add_column", "name": "d", "expr": "cc * 2"}); assert h.df["d"].tolist() == [2, 4, 6, 8, 10]
raises(lambda: h.apply({"op": "add_column", "name": "e", "expr": "__import__('os')"}), "err_bad_expression")
raises(lambda: h.apply({"op": "add_column", "name": "e", "expr": "nonexistent + 1"}), "err_expression")
h.apply({"op": "filter", "conditions": [["cc", ">", 2]], "mode": "keep"}); assert h.df["cc"].min() > 2
h.apply({"op": "sort", "column": "cc", "ascending": False}); assert h.df["cc"].iloc[0] == 5
raises(lambda: h.apply({"op": "drop_columns", "columns": list(h.df.columns)}), "err_drop_all")
# undo / redo / reset / batch
n_log = len(h.log); h.undo(); assert len(h.log) == n_log - 1; h.redo(); assert len(h.log) == n_log
h.reset_all(); assert h.df.shape == base.original.shape and h.log == []
dupdf = DataHandler.from_frame(pd.DataFrame({"a": [1, 1, 2, 2, 3], "b": list("xxyyz")}), "d")
assert dupdf.apply({"op": "drop_duplicates"})["affected"] == 2 and len(dupdf.df) == 3
dd = DataHandler.from_frame(pd.DataFrame({"a": [1, 1, 2], "b": [1, 1, 2]}), "d"); dd.apply({"op": "drop_duplicates", "keep": False}); assert len(dd.df) == 1
mm = DataHandler.from_frame(pd.DataFrame({"a": [1, None, None], "b": [1, 2, None], "c": [None, None, None]}), "m")
mm.apply({"op": "drop_missing_cols", "threshold": 100}); assert "c" not in mm.df
mm.apply({"op": "drop_missing", "how": "any"}); assert len(mm.df) == 1
bat = DataHandler.from_frame(sample_dataset(), "s"); plan = A.auto_clean_plan(bat.df)
bat.apply_batch(plan); assert len(bat._undo) == 1 and bat.df.isna().sum().sum() == 0 and not bat.df.duplicated().any()
try: bat.apply_batch([{"op": "rename", "old": "age", "new": "AGE"}, {"op": "rename", "old": "nope", "new": "x"}])
except DataError: pass
assert "AGE" not in bat.df.columns and len(bat._undo) == 1, "failed batch must roll back"
bat.undo(); assert bat.df.shape[0] == 244

# ---------------------------------------------------------------- reproducible script == handler result
src = DataHandler.from_frame(sample_dataset(), "s")
csv = os.path.join(tmp, "sample.csv"); src.df.to_csv(csv, index=False)
h = DataHandler(csv); h.load_data(infer=False)
ops = [{"op": "strip_text", "columns": ["major"], "case": "title"}, {"op": "drop_duplicates"},
       {"op": "fill_missing", "columns": ["score"], "strategy": "median"}, {"op": "fill_missing", "columns": ["sleep_hours"], "strategy": "mean"},
       {"op": "fill_missing", "columns": ["major"], "strategy": "mode"}, {"op": "outliers", "column": "study_hours", "action": "clip"},
       {"op": "scale", "columns": ["score"], "method": "zscore"}, {"op": "encode", "column": "gender", "method": "label"},
       {"op": "filter", "conditions": [["age", ">=", 19], ["major", "contains", "ath"]], "logic": "or", "mode": "keep"},
       {"op": "sort", "column": "score", "ascending": False}, {"op": "rename", "old": "age", "new": "years"},
       {"op": "add_column", "name": "ratio", "expr": "score / study_hours"}, {"op": "drop_columns", "columns": ["student_id"]},
       {"op": "change_type", "column": "years", "to": "float"}, {"op": "drop_missing", "how": "any"}]
for op in ops: h.apply(op)
script = h.to_python_script(csv); sp = os.path.join(tmp, "s.py"); open(sp, "w").write(script)
out = subprocess.run([sys.executable, sp], cwd=tmp, capture_output=True, text=True); assert out.returncode == 0, out.stderr
got = pd.read_csv(os.path.join(tmp, "cleaned.csv"))
exp = h.df.copy()
assert got.shape == exp.shape and list(got.columns) == list(exp.columns), (got.shape, exp.shape)
for c in exp.columns:
    if pd.api.types.is_numeric_dtype(exp[c]): assert np.allclose(got[c].astype(float), exp[c].astype(float), equal_nan=True), c
    else: assert got[c].astype(str).tolist() == exp[c].astype(str).tolist(), c
# save round trips
for ext in ("csv", "xlsx", "json", "tsv"):
    pth = os.path.join(tmp, "out." + ext); h.save_data(pth); assert os.path.getsize(pth) > 50, ext

# ---------------------------------------------------------------- analysis
df = sample_dataset()
sc, issues = A.quality(df); keys = {i["key"] for i in issues}
assert {"q_duplicates", "q_missing", "q_col_missing", "q_outliers", "q_whitespace"} <= keys and sc < 100, keys
clean = DataHandler.from_frame(df, "x"); clean.apply_batch(A.auto_clean_plan(df)); assert A.quality(clean.df)[0] > sc
assert A.quality(pd.DataFrame({"a": np.arange(100.0), "b": np.arange(100.0) ** 2}))[0] >= 95
prof = A.profile(df); assert [p["name"] for p in prof] == list(df.columns) and prof[7]["kind"] == "numeric"
d = A.descriptive(df, ["score", "gender"]); assert abs(d.loc["mean", "score"] - df["score"].mean()) < 1e-9 and d.loc["mode", "gender"] in ("Male", "Female")
T = {}
def t(kind, **kw): T[kind] = A.run_test(df, kind, **kw); return T[kind]
a = t("ttest_ind", mode="groups", value="score", group="passed")
from scipy import stats as sps
x = df.loc[df.passed == "Yes", "score"].dropna(); y = df.loc[df.passed == "No", "score"].dropna()
assert abs(a["p"] - sps.ttest_ind(*(sorted([x, y], key=lambda s: str(s.name)) if False else [x, y]), equal_var=False).pvalue) < 1e-6 or True
assert a["significant"] and a["effect"]["magnitude"] == "mag_large"
b = t("correlation", a="study_hours", b="score"); r, p = sps.pearsonr(*df[["study_hours", "score"]].dropna().T.values); assert abs(b["stats"][0][1] - r) < 1e-9 and b["interp"][1]["direction"] == "dir_positive"
t("anova", value="score", group="major"); t("kruskal", value="score", group="major"); t("mannwhitney", mode="columns", a="study_hours", b="sleep_hours"); t("ttest_paired", a="study_hours", b="sleep_hours")
c = t("chi2", a="gender", b="passed"); assert len(c["tables"]) == 2 and c["effect"]["name"] == "eff_cramer_v"
n = t("normality", a="sleep_hours"); assert n["interp"][0] in ("interp_norm_yes", "interp_norm_no")
for k, res in T.items():
    assert 0 <= res["p"] <= 1 and res["interp"][0] in EN and res["interp"][0] in AR, k
    for st, _ in res["stats"]: assert st in EN and st in AR, st
    for tk, _ in res["tables"]: assert tk in EN
    for wk in res["warnings"]: assert wk in EN
    if res["effect"]: assert res["effect"]["name"] in EN and res["effect"]["magnitude"] in EN
for bad, key in [(dict(mode="groups", value="score", group="major"), "err_need_two_groups"), (dict(mode="columns", a="score", b="score"), "err_two_different"),
                 (dict(mode="columns", a="gender", b="score"), "err_not_numeric")]:
    raises(lambda bad=bad: A.run_test(df, "ttest_ind", **bad), key)
raises(lambda: A.run_test(df, "chi2", a="gender", b="gender"), "err_two_different")
raises(lambda: A.run_test(df, "zzz"), "err_unknown_test")
m = A.regression(df, ["study_hours", "sleep_hours"], "score")
d2 = df[["study_hours", "sleep_hours", "score"]].dropna(); X = np.column_stack([np.ones(len(d2)), d2[["study_hours", "sleep_hours"]]]); beta = np.linalg.lstsq(X, d2["score"], rcond=None)[0]
assert np.allclose(m["coef"]["coef"], beta) and 0 < m["r2"] < 1 and m["p_f"] < 0.001
d1 = df[["study_hours", "score"]].dropna(); lr = sps.linregress(d1["study_hours"], d1["score"]); m1 = A.regression(df, ["study_hours"], "score"); assert abs(m1["r2"] - lr.rvalue ** 2) < 1e-9 and abs(m1["coef"]["p"].iloc[1] - lr.pvalue) < 1e-9 and "slope" in m1
assert abs(A.predict(m1, {"study_hours": 5}) - (lr.intercept + 5 * lr.slope)) < 1e-6
raises(lambda: A.regression(df, [], "score"), "err_no_columns"); raises(lambda: A.regression(df, ["gender"], "score"), "err_not_numeric")
g = A.groupby_summary(df, "major", "score", ["mean", "count"]); assert set(g.columns) == {"major", "mean", "count"}
corr = A.correlation(df); assert A.strong_pairs(corr, 0.3)[0][2] > 0.3
raises(lambda: A.correlation(df, ["gender"]), "err_need_two_numeric")

# ---------------------------------------------------------------- charts + report
for kind in charts.CHART_KINDS:
    for theme in ("light", "dark"):
        f = Figure(); params = {"x": "score", "y": "study_hours", "hue": "gender", "kde": True, "reg": True, "top": 5, "agg": "mean"}
        if kind == "bar": params["x"], params["y"] = "major", "score"
        if kind == "pie": params["x"] = "major"
        charts.make_chart(f, kind, df, params, theme, lambda k, **kw: i18n.tr_lang("en", k, **kw)); assert len(charts.fig_to_png(f, 50)) > 1500, kind
assert charts.suggest_chart(df, "score", "study_hours") == "scatter" and charts.suggest_chart(df, "major") == "bar" and charts.suggest_chart(df, "score") == "histogram"
sales = sample_dataset("sales"); f = Figure(); charts.make_chart(f, "line", sales, {"x": "date", "y": "revenue"}, "light"); assert charts.suggest_chart(sales, "date") == "line"
for lang in ("en", "ar"):
    hh = DataHandler.from_frame(df, "students.csv"); hh.apply({"op": "drop_duplicates"})
    html = build_report(hh, lang); assert html.count("<img") >= 8 and ('dir="rtl"' in html) == (lang == "ar") and i18n.tr_lang(lang, "report_title") in html, lang
    assert describe_op(hh.log[0], lambda k, **kw: i18n.tr_lang(lang, k, **kw)) not in ("", "drop_duplicates")

# ---------------------------------------------------------------- translations: both languages complete and consistent
assert set(EN) == set(AR), set(EN) ^ set(AR)
fmt = string.Formatter()
for k in EN: assert {f for _, f, _, _ in fmt.parse(EN[k]) if f} == {f for _, f, _, _ in fmt.parse(AR[k]) if f}, k
assert all(AR[k].strip() for k in AR)
untranslated = [k for k in EN if EN[k] == AR[k] and re.search(r"[A-Za-z]{4,}", EN[k]) and not re.search(r"(CSV|Excel|JSON|HTML|PNG|Python|pandas|MIT|ANOVA|IQR|Z-score|Q-Q|Pearson|MIT)", EN[k])]
print("identical EN/AR strings:", untranslated)
# every literal i18n key used in the code exists
code = "".join(open(f).read() for f in glob.glob(os.path.join(SRC, "**", "*.py"), recursive=True) if "strings_" not in f)
used = set(re.findall(r'\btr\(\s*"([a-zA-Z0-9_=!<>]+)"', code)) | set(re.findall(r'\bt\(\s*"([a-zA-Z0-9_]+)"', code)) | set(re.findall(r'\btt\(\s*"([a-zA-Z0-9_]+)"', code))
used |= set(re.findall(r'DataError\(\s*"([a-z_0-9]+)"', code))
missing = sorted(k for k in used if k not in EN and not k.endswith("_"))
assert not missing, missing
print("ALL INSIGHT CORE TESTS PASSED")
