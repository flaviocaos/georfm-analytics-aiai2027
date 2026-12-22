# GeoRFM: tarefa "surto no trimestre seguinte" com 10 anos do InfoDengue (2016-2025, 40 municípios).
# Trimestres de calendário (pela data de início da semana epidemiológica).
# Protocolo A: mesmo teste do relatório (alvos abr-dez/2025), treino com 2016-2024.
# Protocolo B: origem móvel anual: para cada ano-alvo 2019..2025, treina com alvos anteriores,
#              escolhe hiperparâmetros no ano anterior e testa no ano-alvo; métricas no conjunto agregado.
# Uso: python experimentos_10anos.py <csv_2016_2022> <pasta_csvs_2023_2025> <saida>
import sys, glob, json
import numpy as np, pandas as pd
from sklearn.preprocessing import MinMaxScaler
from sklearn.metrics import accuracy_score, f1_score, recall_score, precision_score, roc_auc_score
from sklearn.linear_model import LogisticRegression
from sklearn.tree import DecisionTreeClassifier
from sklearn.ensemble import RandomForestClassifier, HistGradientBoostingClassifier
from sklearn.neural_network import MLPClassifier

OLD, NEWDIR, OUT = sys.argv[1:4]
ALERTA, FMIN = 3, 4
CLIMA = ["tempmed", "umidmed", "tempmin"]

# ---------- carga e junção ----------
a = pd.read_csv(OLD, dtype={"id": str}); a["ibge"] = a["id"].str[:7]
fr = []
for f in sorted(glob.glob(f"{NEWDIR}/*.csv")):
    d = pd.read_csv(f, dtype={"id": str}); d["ibge"] = d["id"].str[:7]; fr.append(d)
b = pd.concat(fr, ignore_index=True)
cols = ["data_iniSE", "SE", "casos", "nivel", "pop", "ibge", "municipio_nome"] + CLIMA
D = pd.concat([a[cols], b[cols]], ignore_index=True)
D["data"] = pd.to_datetime(D.data_iniSE)
D = D.drop_duplicates(["ibge", "SE"]).sort_values(["ibge", "data"]).reset_index(drop=True)
D["inc"] = D.casos / D["pop"] * 1e5
D["ano"] = D.data.dt.year; D["tri"] = (D.data.dt.month - 1) // 3 + 1
D["qid"] = D.ano * 4 + D.tri - 1
INFO = {"semanas_por_municipio": D.groupby("ibge").size().describe().to_dict(),
        "periodo": [str(D.data.min().date()), str(D.data.max().date())], "municipios": int(D.ibge.nunique())}

# ---------- unidades município x trimestre ----------
rows = []
for (ib, qid), x in D.groupby(["ibge", "qid"]):
    qend = x.data.max() + pd.Timedelta(days=6); al = x[x.nivel >= ALERTA]
    r = dict(ibge=ib, qid=qid, ano=int(x.ano.iloc[0]), tri=int(x.tri.iloc[0]), nsem=len(x), F=len(al), V=x.inc.sum(),
             R=(qend - al.data.max()).days if len(al) else 7 * len(x))
    for c in CLIMA: r[c] = x[c].mean()
    rows.append(r)
U = pd.DataFrame(rows).sort_values(["ibge", "qid"]).reset_index(drop=True)
for c in CLIMA:
    U[c] = U.groupby(["ibge", "tri"])[c].transform(lambda s: s.fillna(s.mean()))
    U[c] = U[c].fillna(U[c].mean())

rec = []
for ib, x in U.groupby("ibge"):
    x = x.set_index("qid")
    for q in x.index:
        if q + 1 not in x.index: continue
        t = x.loc[q + 1]
        r = dict(ibge=ib, qid=q, ano_alvo=int(t.ano), tri_alvo=int(t.tri), R=x.loc[q, "R"], F=x.loc[q, "F"], V=x.loc[q, "V"],
                 y=int(t.F >= FMIN), persist=int(x.loc[q, "F"] >= FMIN),
                 sazonal=int(x.loc[q - 3, "F"] >= FMIN) if q - 3 in x.index else -1)
        for k in (2, 3, 4): r[f"s{k}"] = int(t.tri == k)
        for c in CLIMA: r[c] = x.loc[q, c]
        rec.append(r)
T = pd.DataFrame(rec)
T["t"] = T.ano_alvo * 4 + T.tri_alvo  # índice do trimestre-alvo

FEATS = {"RFV": ["R", "F", "V"], "RFV+est": ["R", "F", "V", "s2", "s3", "s4"],
         "RFV+est+clima": ["R", "F", "V", "s2", "s3", "s4"] + CLIMA}

def models():
    return {
        "Reg. Logística": (lambda g, s: LogisticRegression(max_iter=3000), [None]),
        "Árvore prof.3": (lambda g, s: DecisionTreeClassifier(max_depth=3, random_state=42), [None]),
        "Random Forest": (lambda g, s: RandomForestClassifier(n_estimators=200, max_depth=g[0], min_samples_leaf=g[1], random_state=s, n_jobs=-1),
                          [(d, l) for d in (3, 6, None) for l in (1, 5)]),
        "Gradient Boosting": (lambda g, s: HistGradientBoostingClassifier(max_depth=g[0], learning_rate=g[1], max_iter=200, random_state=s),
                              [(d, lr) for d in (2, 3) for lr in (0.05, 0.1)]),
        "MLP": (lambda g, s: MLPClassifier(g[0], alpha=g[1], max_iter=2000, early_stopping=False, random_state=s),
                [(hs, al) for hs in ((8,), (16,), (32, 16)) for al in (1e-4, 1e-2)]),
    }
SEL_SEEDS, FIT_SEEDS = [0, 1, 2], [0, 1, 2, 3, 4]

def run_split(tr, va, te):
    """Devolve {nome: (prob_teste ou None, pred_teste)} para um split."""
    out = {}
    maj = int(tr.y.mean() >= .5)
    out["Classe majoritária"] = (None, np.full(len(te), maj))
    out["Persistência"] = (None, te.persist.values)
    sz = te.sazonal.values.copy(); sz[sz < 0] = maj
    out["Sazonal ingênuo"] = (None, sz)
    for fk, f in FEATS.items():
        sc = MinMaxScaler().fit(tr[f]); Xtr, Xva, Xte = sc.transform(tr[f]), sc.transform(va[f]), sc.transform(te[f])
        for name, (make, grid) in models().items():
            stoch = name in ("Random Forest", "Gradient Boosting", "MLP")
            best = grid[0]
            if len(grid) > 1:
                sc_ = []
                for g in grid:
                    sc_.append(np.mean([roc_auc_score(va.y, make(g, s).fit(Xtr, tr.y).predict_proba(Xva)[:, 1]) for s in SEL_SEEDS]))
                best = grid[int(np.argmax(sc_))]
            seeds = FIT_SEEDS if stoch else [0]
            pr = np.mean([make(best, s).fit(Xtr, tr.y).predict_proba(Xte)[:, 1] for s in seeds], axis=0)
            out[f"{name} ({fk})"] = (pr, (pr >= .5).astype(int))
    return out

def metr(y, p, prob):
    m = dict(acc=round(float(accuracy_score(y, p)), 3), f1=round(float(f1_score(y, p, zero_division=0)), 3),
             recall=round(float(recall_score(y, p, zero_division=0)), 3), prec=round(float(precision_score(y, p, zero_division=0)), 3))
    m["auc"] = round(float(roc_auc_score(y, prob)), 3) if prob is not None else None
    return m

rng = np.random.default_rng(0)
def boot(y, g, A, B, kind, nb=3000):
    ug = np.unique(g); idx = {k: np.where(g == k)[0] for k in ug}; d = []
    for _ in range(nb):
        ii = np.concatenate([idx[k] for k in rng.choice(ug, len(ug))])
        if kind == "auc":
            if y[ii].min() == y[ii].max(): continue
            d.append(roc_auc_score(y[ii], A[ii]) - roc_auc_score(y[ii], B[ii]))
        else:
            d.append((A[ii] == y[ii]).mean() - (B[ii] == y[ii]).mean())
    d = np.array(d)
    full = roc_auc_score(y, A) - roc_auc_score(y, B) if kind == "auc" else (A == y).mean() - (B == y).mean()
    return {"dif": round(float(full), 3), "ic95": [round(float(np.percentile(d, 2.5)), 3), round(float(np.percentile(d, 97.5)), 3)]}

def summarize(y, g, res, tag):
    R = {k: metr(y, p, pr) for k, (pr, p) in res.items()}
    tab = pd.DataFrame(R).T[["acc", "f1", "recall", "prec", "auc"]].sort_values("auc", ascending=False, na_position="last")
    tab.to_csv(f"{OUT}/tabela_{tag}.csv")
    auc_rank = [k for k in tab.index if R[k]["auc"] is not None]
    BA, BC = {}, {}
    for k in auc_rank[:5]:
        for ref in ("MLP (RFV)", "Reg. Logística (RFV+est)", "MLP (RFV+est)"):
            if k != ref: BA[f"{k} − {ref}"] = boot(y, g, res[k][0], res[ref][0], "auc")
    acc_rank = tab.sort_values("acc", ascending=False).index[:5]
    for k in acc_rank:
        if k != "Classe majoritária": BC[f"{k} − majoritária"] = boot(y, g, res[k][1], res["Classe majoritária"][1], "acc")
    for k in ("MLP (RFV)", "MLP (RFV+est)"):
        BA.setdefault(f"{k} − Reg. Logística (RFV)", boot(y, g, res[k][0], res["Reg. Logística (RFV)"][0], "auc"))
    print(f"\n===== {tag}: n={len(y)}, surtos={int(y.sum())} ({y.mean():.1%})"); print(tab.to_string())
    return {"n": int(len(y)), "surtos": int(y.sum()), "resultados": R, "boot_auc": BA, "boot_acc": BC}

OUTJ = {"info": INFO, "n_pares": int(len(T)), "prev_por_ano": T.groupby("ano_alvo").y.mean().round(3).to_dict()}

# ---------- Protocolo A: mesmo teste do relatório ----------
t_te0 = 2025 * 4 + 2  # alvo abr-jun/2025 em diante
te = T[T.t >= t_te0]; va = T[(T.t >= t_te0 - 2) & (T.t < t_te0)]; tr = T[T.t < t_te0 - 2]
resA = run_split(tr, va, te)
OUTJ["A_mesmo_teste"] = summarize(te.y.values, te.ibge.values, resA, "A_teste2025")
OUTJ["A_mesmo_teste"]["n_treino"] = int(len(tr))

# ---------- Protocolo B: origem móvel anual 2019..2025 ----------
pool_y, pool_g, pool = [], [], {}
porano = {}
for yr in range(2019, 2026):
    te = T[T.ano_alvo == yr]; va = T[T.ano_alvo == yr - 1]; tr = T[T.ano_alvo < yr - 1]
    r = run_split(tr, va, te)
    porano[yr] = {"n": int(len(te)), "surtos": int(te.y.sum()),
                  "auc": {k: (round(float(roc_auc_score(te.y, pr)), 3) if pr is not None and te.y.nunique() > 1 else None) for k, (pr, p) in r.items()},
                  "acc": {k: round(float(accuracy_score(te.y, p)), 3) for k, (pr, p) in r.items()}}
    pool_y.append(te.y.values); pool_g.append(te.ibge.values)
    for k, v in r.items():
        pool.setdefault(k, ([], []))
        pool[k][0].append(v[0] if v[0] is not None else np.full(len(te), np.nan)); pool[k][1].append(v[1])
    print(f"ano {yr}: n={len(te)} surtos={int(te.y.sum())}", flush=True)
y = np.concatenate(pool_y); g = np.concatenate(pool_g)
resB = {k: (None if np.isnan(np.concatenate(a_)).all() else np.concatenate(a_), np.concatenate(b_)) for k, (a_, b_) in pool.items()}
OUTJ["B_origem_movel"] = summarize(y, g, resB, "B_2019_2025")
OUTJ["B_por_ano"] = porano
json.dump(OUTJ, open(f"{OUT}/resultados_10anos.json", "w"), ensure_ascii=False, indent=1, default=str)
print(json.dumps({k: OUTJ[k] for k in ("n_pares", "prev_por_ano")}, default=str))
for tag in ("A_mesmo_teste", "B_origem_movel"):
    print(tag, json.dumps(OUTJ[tag]["boot_auc"], ensure_ascii=False)); print(tag, json.dumps(OUTJ[tag]["boot_acc"], ensure_ascii=False))
