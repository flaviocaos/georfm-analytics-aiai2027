# Experimentos extras do GeoRFM para o artigo (AIAI 2027).
# Reproduz a tarefa C de analise_dados_reais.py (surto no trimestre seguinte, split temporal)
# e acrescenta: Random Forest, gradient boosting, clima do trimestre como variável,
# e as métricas AUC, recall e F1 da classe surto, com bootstrap em blocos de município.
# Uso: python experimentos_extras.py <pasta_com_csvs_infodengue> <saida>
import sys, glob, json
import numpy as np, pandas as pd
from sklearn.preprocessing import MinMaxScaler
from sklearn.metrics import accuracy_score, f1_score, recall_score, precision_score, roc_auc_score
from sklearn.linear_model import LogisticRegression
from sklearn.tree import DecisionTreeClassifier
from sklearn.ensemble import RandomForestClassifier, HistGradientBoostingClassifier
from sklearn.neural_network import MLPClassifier

SRC, OUT = sys.argv[1:3]
ALERTA, FMIN = 3, 4
CLIMA = ["tempmed", "umidmed", "tempmin"]

fr = []
for f in sorted(glob.glob(f"{SRC}/*.csv")):
    d = pd.read_csv(f, dtype={"id": str}); d["ibge"] = d["id"].str[:7]; fr.append(d)
D = pd.concat(fr, ignore_index=True); D["data"] = pd.to_datetime(D.data_iniSE); D["inc"] = D.casos / D["pop"] * 1e5
D = D.sort_values(["ibge", "data"]).reset_index(drop=True)
D["idx"] = D.groupby("ibge").cumcount(); D = D[D.idx < 156].copy(); D["q"] = D.idx // 13 + 1

rows = []
for (ib, q), x in D.groupby(["ibge", "q"]):
    qend = x.data.max() + pd.Timedelta(days=6); al = x[x.nivel >= ALERTA]
    r = dict(ibge=ib, q=q, F=len(al), V=x.inc.sum(), R=(qend - al.data.max()).days if len(al) else 91)
    for c in CLIMA: r[c] = x[c].mean()
    rows.append(r)
U = pd.DataFrame(rows).sort_values(["ibge", "q"]).reset_index(drop=True)
# clima ausente (raro): preenche com a média do município
for c in CLIMA: U[c] = U.groupby("ibge")[c].transform(lambda s: s.fillna(s.mean()))

rec = []
for ib, x in U.groupby("ibge"):
    x = x.set_index("q")
    for q in range(1, 12):
        r = dict(ibge=ib, q=q, R=x.loc[q, "R"], F=x.loc[q, "F"], V=x.loc[q, "V"], y=int(x.loc[q + 1, "F"] >= FMIN),
                 persist=int(x.loc[q, "F"] >= FMIN), s1=int(q % 4 == 0), s2=int(q % 4 == 1), s3=int(q % 4 == 2))
        for c in CLIMA: r[c] = x.loc[q, c]
        rec.append(r)
T = pd.DataFrame(rec)
S = {"tr": T[T.q <= 6], "va": T[T.q.isin([7, 8])], "te": T[T.q >= 9]}
Y = {k: v.y.values for k, v in S.items()}

FEATS = {"RFV": ["R", "F", "V"], "RFV+est": ["R", "F", "V", "s1", "s2", "s3"],
         "RFV+clima": ["R", "F", "V"] + CLIMA, "RFV+est+clima": ["R", "F", "V", "s1", "s2", "s3"] + CLIMA}
scalers = {k: MinMaxScaler().fit(S["tr"][f]) for k, f in FEATS.items()}
X = lambda k, part: scalers[k].transform(S[part][FEATS[k]])

def metr(y, p, prob=None):
    out = dict(acc=round(float(accuracy_score(y, p)), 3), f1=round(float(f1_score(y, p, zero_division=0)), 3),
               recall=round(float(recall_score(y, p, zero_division=0)), 3),
               prec=round(float(precision_score(y, p, zero_division=0)), 3))
    out["auc"] = round(float(roc_auc_score(y, prob)), 3) if prob is not None else None
    return out

RES, PRED, PROB = {}, {}, {}
def add(name, pt, prob=None, extra=None):
    PRED[name] = np.asarray(pt).astype(int)
    if prob is not None: PROB[name] = np.asarray(prob)
    RES[name] = metr(Y["te"], PRED[name], prob)
    if extra: RES[name].update(extra)

maj = int(Y["tr"].mean() >= .5)
add("Classe majoritária", np.full(len(Y["te"]), maj))
add("Persistência", S["te"].persist.values)

def fit_select(make, grid, fk, seeds):
    """Escolhe hiperparâmetros na validação (média sobre sementes) e avalia no teste com 10 sementes."""
    best = None
    for g in grid:
        va = np.mean([accuracy_score(Y["va"], make(g, s).fit(X(fk, "tr"), Y["tr"]).predict(X(fk, "va"))) for s in seeds[:5]])
        if best is None or va > best[0]: best = (va, g)
    probs, accs = [], []
    for s in seeds:
        m = make(best[1], s).fit(X(fk, "tr"), Y["tr"]); pr = m.predict_proba(X(fk, "te"))[:, 1]
        probs.append(pr); accs.append(accuracy_score(Y["te"], (pr >= .5).astype(int)))
    prob = np.mean(probs, axis=0)
    return prob, best, float(np.std(accs)), float(np.mean(accs))

seeds = list(range(10))
for fk in FEATS:
    # regressão logística
    m = LogisticRegression(max_iter=3000).fit(X(fk, "tr"), Y["tr"]); pr = m.predict_proba(X(fk, "te"))[:, 1]
    add(f"Reg. Logística ({fk})", (pr >= .5).astype(int), pr)
    # árvore rasa (como no relatório)
    m = DecisionTreeClassifier(max_depth=3, random_state=42).fit(X(fk, "tr"), Y["tr"]); pr = m.predict_proba(X(fk, "te"))[:, 1]
    add(f"Árvore prof.3 ({fk})", (pr >= .5).astype(int), pr)
    # Random Forest
    pr, best, sd, macc = fit_select(lambda g, s: RandomForestClassifier(n_estimators=300, max_depth=g[0], min_samples_leaf=g[1], random_state=s, n_jobs=-1),
                                    [(d, l) for d in (3, 5, None) for l in (1, 5)], fk, seeds)
    add(f"Random Forest ({fk})", (pr >= .5).astype(int), pr, {"acc_media_sementes": round(macc, 3), "sd": round(sd, 3), "hiper": str(best[1])})
    # gradient boosting
    pr, best, sd, macc = fit_select(lambda g, s: HistGradientBoostingClassifier(max_depth=g[0], learning_rate=g[1], max_iter=200, random_state=s),
                                    [(d, lr) for d in (2, 3) for lr in (0.05, 0.1)], fk, seeds)
    add(f"Gradient Boosting ({fk})", (pr >= .5).astype(int), pr, {"acc_media_sementes": round(macc, 3), "sd": round(sd, 3), "hiper": str(best[1])})
    # MLP (mesma busca do relatório)
    pr, best, sd, macc = fit_select(lambda g, s: MLPClassifier(g[0], alpha=g[1], max_iter=3000, random_state=s),
                                    [(hs, a) for hs in ((8,), (16,), (32, 16)) for a in (1e-4, 1e-2)], fk, seeds)
    add(f"MLP ({fk})", (pr >= .5).astype(int), pr, {"acc_media_sementes": round(macc, 3), "sd": round(sd, 3), "hiper": str(best[1])})

# bootstrap em blocos de município (diferença de acurácia e de AUC)
rng = np.random.default_rng(0); g_te = S["te"].ibge.values; ug = np.unique(g_te); yt = Y["te"]
idx_by = {g: np.where(g_te == g)[0] for g in ug}
def boot(a, b, B=4000):
    ca = (PRED[a] == yt).astype(float); cb = (PRED[b] == yt).astype(float); d = []
    for _ in range(B):
        ii = np.concatenate([idx_by[g] for g in rng.choice(ug, len(ug))]); d.append(ca[ii].mean() - cb[ii].mean())
    d = np.array(d)
    return {"dif": round(float(ca.mean() - cb.mean()), 3), "ic95": [round(float(np.percentile(d, 2.5)), 3), round(float(np.percentile(d, 97.5)), 3)]}

ranked = sorted([k for k in RES if RES[k]["auc"] is not None], key=lambda k: -RES[k]["auc"])
best_acc = sorted(RES, key=lambda k: -RES[k]["acc"])
BOOT = {}
for k in best_acc[:4]:
    if k != "Classe majoritária":
        BOOT[f"{k} − majoritária"] = boot(k, "Classe majoritária")
        BOOT[f"{k} − MLP (RFV)"] = boot(k, "MLP (RFV)")

def boot_auc(a, b, B=4000):
    d = []
    for _ in range(B):
        ii = np.concatenate([idx_by[g] for g in rng.choice(ug, len(ug))])
        if yt[ii].min() == yt[ii].max(): continue
        d.append(roc_auc_score(yt[ii], PROB[a][ii]) - roc_auc_score(yt[ii], PROB[b][ii]))
    d = np.array(d)
    return {"dif": round(float(roc_auc_score(yt, PROB[a]) - roc_auc_score(yt, PROB[b])), 3), "ic95": [round(float(np.percentile(d, 2.5)), 3), round(float(np.percentile(d, 97.5)), 3)]}
BOOT_AUC = {}
for k in ranked[:4]:
    for ref in ("MLP (RFV)", "Reg. Logística (RFV+est)", "MLP (RFV+est)"):
        if k != ref: BOOT_AUC[f"{k} − {ref}"] = boot_auc(k, ref)

out = {"n": {k: len(v) for k, v in S.items()}, "prev": {k: round(float(v.y.mean()), 3) for k, v in S.items()},
       "resultados": RES, "ordem_auc": ranked, "ordem_acc": best_acc, "bootstrap": BOOT, "bootstrap_auc": BOOT_AUC}
json.dump(out, open(f"{OUT}/resultados_extras.json", "w"), ensure_ascii=False, indent=1)
tab = pd.DataFrame(RES).T[["acc", "f1", "recall", "prec", "auc"]].sort_values("auc", ascending=False)
tab.to_csv(f"{OUT}/tabela_extras.csv")
print(out["n"], out["prev"])
print(tab.to_string())
print(json.dumps(BOOT, ensure_ascii=False))
print(json.dumps(BOOT_AUC, ensure_ascii=False, indent=0))
print({k: RES[k].get("acc_media_sementes") for k in RES if k.startswith("MLP")})
