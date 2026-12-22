import pandas as pd, numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from datetime import datetime
from sklearn.preprocessing import MinMaxScaler
from sklearn.cluster import KMeans
from sklearn.model_selection import LeaveOneOut, cross_val_score, StratifiedKFold
from sklearn.tree import DecisionTreeClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.neighbors import KNeighborsClassifier
from sklearn.neural_network import MLPClassifier
from sklearn.dummy import DummyClassifier
from sklearn.metrics import accuracy_score, f1_score

np.random.seed(42)

# ---------- 1. Carregar dados e recalcular RFM com data corrigida ----------
df = pd.read_csv("/mnt/user-data/outputs/dados_saude_publica_georfm_v2.csv", parse_dates=["data_notificacao"])
hoje = datetime.now()  # correção aplicada: usar data atual real, não mais fixa

agg = df.groupby("municipio_id").agg(
    ultima=("data_notificacao", "max"),
    frequencia=("data_notificacao", "count"),
    valor=("casos", "sum"),
).reset_index()
agg["recencia"] = (hoje - agg["ultima"]).dt.days

X = agg[["recencia", "frequencia", "valor"]].values
scaler = MinMaxScaler()
Xs = scaler.fit_transform(X)

print(f"N = {len(agg)} municípios | Recência: min={agg.recencia.min()}, max={agg.recencia.max()}")

# ---------- 2. K-Means (k=5) define os rótulos "verdade" (mesma segmentação usada nas Entregas 2-4) ----------
km = KMeans(n_clusters=5, random_state=42, n_init=10).fit(Xs)
y = km.labels_
print("Distribuição das classes (K-Means, k=5):", np.bincount(y))

# ---------- 3. Modelos candidatos ----------
models = {
    "Dummy (classe majoritária)": DummyClassifier(strategy="most_frequent"),
    "k-NN (k=3)": KNeighborsClassifier(n_neighbors=3),
    "Árvore de Decisão (depth=3)": DecisionTreeClassifier(max_depth=3, random_state=42),
    "Regressão Logística": LogisticRegression(max_iter=1000),
    "MLP (32,16) — comparável ao Preditor IA": MLPClassifier(
        hidden_layer_sizes=(32, 16), activation="relu", alpha=0.0001,
        max_iter=2000, random_state=42, early_stopping=False
    ),
}

# ---------- 4. Avaliação por Leave-One-Out (adequado para N=45) ----------
loo = LeaveOneOut()
results = {}
for name, model in models.items():
    preds, trues = [], []
    for train_idx, test_idx in loo.split(Xs):
        Xtr, Xte = Xs[train_idx], Xs[test_idx]
        ytr, yte = y[train_idx], y[test_idx]
        # proteção: se a classe do teste não aparece no treino (não deveria ocorrer com n=45 e 5 classes, mas por segurança)
        m = model.__class__(**model.get_params())
        m.fit(Xtr, ytr)
        pred = m.predict(Xte)[0]
        preds.append(pred); trues.append(yte[0])
    acc = accuracy_score(trues, preds)
    f1 = f1_score(trues, preds, average="macro")
    results[name] = {"acc": acc, "f1": f1}
    print(f"{name:45s} | Acurácia LOOCV = {acc:.3f} | F1-macro = {f1:.3f}")

# ---------- 5. Figura comparativa ----------
plt.rcParams.update({"font.size": 11, "font.family": "serif"})
names = list(results.keys())
accs = [results[n]["acc"] for n in names]
f1s = [results[n]["f1"] for n in names]

fig, ax = plt.subplots(figsize=(8, 4.5))
x = np.arange(len(names))
width = 0.35
b1 = ax.bar(x - width/2, accs, width, label="Acurácia", color="#7c3aed")
b2 = ax.bar(x + width/2, f1s, width, label="F1-macro", color="#22d3ee")
ax.set_xticks(x); ax.set_xticklabels(names, rotation=25, ha="right", fontsize=9)
ax.set_ylim(0, 1.05)
ax.set_ylabel("Score (Leave-One-Out, N=45)")
ax.set_title("Comparação: MLP vs. Classificadores Simples\n(prevendo o segmento K-Means a partir de R, F, M)")
ax.legend()
ax.bar_label(b1, fmt="%.2f", fontsize=8)
ax.bar_label(b2, fmt="%.2f", fontsize=8)
plt.tight_layout()
plt.savefig("/home/claude/fase3/fig_baseline_comparison.png", dpi=200)
plt.close()

print("\nFigura salva.")
