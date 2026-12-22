# Estrutura da segmentação RFM com 10 anos (2016-2025), unidades município x trimestre de calendário.
# Uso: python estrutura_10anos.py <csv_2016_2022> <pasta_csvs_2023_2025> <saida>
import sys, glob, json
import numpy as np, pandas as pd
from sklearn.cluster import KMeans
from sklearn.decomposition import PCA
from sklearn.preprocessing import MinMaxScaler
from sklearn.metrics import adjusted_rand_score as ARI, silhouette_score, davies_bouldin_score, accuracy_score, f1_score
from sklearn.model_selection import LeaveOneGroupOut
from sklearn.tree import DecisionTreeClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.neighbors import KNeighborsClassifier
from sklearn.neural_network import MLPClassifier
from sklearn.dummy import DummyClassifier
from scipy.stats import spearmanr

OLD, NEWDIR, OUT = sys.argv[1:4]
ALERTA = 3
a = pd.read_csv(OLD, dtype={"id": str}); a["ibge"] = a["id"].str[:7]
b = pd.concat([pd.read_csv(f, dtype={"id": str}) for f in sorted(glob.glob(f"{NEWDIR}/*.csv"))], ignore_index=True); b["ibge"] = b["id"].str[:7]
cols = ["data_iniSE", "SE", "casos", "nivel", "pop", "ibge", "municipio_nome"]
D = pd.concat([a[cols], b[cols]], ignore_index=True).drop_duplicates(["ibge", "SE"])
D["data"] = pd.to_datetime(D.data_iniSE); D["inc"] = D.casos / D["pop"] * 1e5
D["qid"] = D.data.dt.year * 4 + (D.data.dt.month - 1) // 3
R = {"semanas_total": int(len(D)), "semanas_alerta": int((D.nivel >= ALERTA).sum()), "semanas_zero": int((D.casos == 0).sum())}

def mm(v): v = np.asarray(v, float); return np.full(len(v), .5) if v.max() == v.min() else (v - v.min()) / (v.max() - v.min())
sc = lambda v: np.where(v >= .75, 5, np.where(v >= .5, 4, np.where(v >= .35, 3, np.where(v >= .2, 2, 1))))
def regras(rec, freq, val):
    rn = mm(1 - mm(rec)); fn = mm(freq); mn = mm(val)
    s = (sc(rn) + sc(fn) + sc(mn)) / 3
    return np.where(s >= 4.2, 0, np.where(s >= 3.4, 1, np.where(s >= 2.5, 2, np.where(s >= 1.8, 3, 4)))), np.c_[rn, fn, mn]

rows = []
for (ib, q), x in D.groupby(["ibge", "qid"]):
    qend = x.data.max() + pd.Timedelta(days=6); al = x[x.nivel >= ALERTA]
    rows.append(dict(ibge=ib, q=q, F=len(al), V=x.inc.sum(), R=(qend - al.data.max()).days if len(al) else 7 * len(x)))
U = pd.DataFrame(rows)
U["regra"], Xp = regras(U.R, U.F, U.V)
Xs = MinMaxScaler().fit_transform(U[["R", "F", "V"]])
km = KMeans(5, random_state=42, n_init=10).fit(Xs); U["km"] = km.labels_
R["n_unidades"] = len(U); R["regra_counts"] = np.bincount(U.regra, minlength=5).tolist()
R["ARI_regra_km"] = round(ARI(U.regra, U.km), 3)
pca = PCA(3).fit(Xs); R["pca_var"] = pca.explained_variance_ratio_.round(3).tolist(); R["pca_load_pc1_RFV"] = pca.components_[0].round(2).tolist()
R["ARI_km_valor"] = round(ARI(KMeans(5, random_state=42, n_init=10).fit(U[["V"]]).labels_, U.km), 3)
R["spearman_RFV"] = U[["R", "F", "V"]].corr(method="spearman").round(2).values.tolist()
R["spearman_valor_regra"] = round(spearmanr(U.V, -U.regra)[0], 3)
mk = {}
for k in range(2, 9):
    m = KMeans(k, random_state=42, n_init=10).fit(Xs)
    mk[k] = dict(sil=round(silhouette_score(Xs, m.labels_), 3), db=round(davies_bouldin_score(Xs, m.labels_), 3))
R["metricas_k"] = mk
y = U.regra.values; grp = U.ibge.values
mods = {"Dummy": lambda: DummyClassifier(strategy="most_frequent"), "LogReg": lambda: LogisticRegression(max_iter=3000),
        "Tree3": lambda: DecisionTreeClassifier(max_depth=3, random_state=42), "kNN3": lambda: KNeighborsClassifier(3),
        "MLP": lambda: MLPClassifier((32, 16), max_iter=2000, random_state=42)}
lo = {}
for k, m in mods.items():
    p = np.zeros(len(y), int)
    for tr, te in LeaveOneGroupOut().split(Xp, y, grp): p[te] = m().fit(Xp[tr], y[tr]).predict(Xp[te])
    lo[k] = dict(acc=round(accuracy_score(y, p), 3), f1=round(f1_score(y, p, average="macro"), 3))
R["logo_regras"] = lo
json.dump(R, open(f"{OUT}/estrutura_10anos.json", "w"), indent=1, default=str)
print(json.dumps(R, indent=1, default=str))
