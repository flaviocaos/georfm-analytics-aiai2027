import pandas as pd, numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from sklearn.cluster import KMeans
from sklearn.preprocessing import MinMaxScaler
from sklearn.metrics import silhouette_score, davies_bouldin_score, silhouette_samples
from sklearn.decomposition import PCA
from datetime import datetime

plt.rcParams.update({"font.size": 11, "font.family": "serif"})

df = pd.read_csv("/mnt/user-data/outputs/dados_saude_publica_georfm_v2.csv", parse_dates=["data_notificacao"])
hoje = df["data_notificacao"].max()

agg = df.groupby("municipio_id").agg(
    ultima=("data_notificacao","max"),
    frequencia=("data_notificacao","count"),
    valor=("casos","sum"),
    lat=("latitude","first"),
    lon=("longitude","first"),
).reset_index()
agg["recencia"] = (hoje - agg["ultima"]).dt.days

X = agg[["recencia","frequencia","valor"]].copy()
scaler = MinMaxScaler()
Xs = scaler.fit_transform(X)

# Elbow + Silhouette por k
inertias, sils, dbs = [], [], []
ks = range(2, 9)
for k in ks:
    km = KMeans(n_clusters=k, random_state=42, n_init=10).fit(Xs)
    inertias.append(km.inertia_)
    sils.append(silhouette_score(Xs, km.labels_))
    dbs.append(davies_bouldin_score(Xs, km.labels_))

best_k = 5
km5 = KMeans(n_clusters=best_k, random_state=42, n_init=10).fit(Xs)
agg["cluster"] = km5.labels_
sil_samples = silhouette_samples(Xs, km5.labels_)
agg["silhueta"] = sil_samples

print("=== Métricas por k ===")
for k, i, s, d in zip(ks, inertias, sils, dbs):
    print(f"k={k}: inertia={i:.2f}  silhouette={s:.3f}  davies-bouldin={d:.3f}")

print("\n=== k=5 (adotado) ===")
print(f"Silhouette médio: {silhouette_score(Xs, km5.labels_):.3f}")
print(f"Davies-Bouldin: {davies_bouldin_score(Xs, km5.labels_):.3f}")
print(agg.groupby("cluster").agg(n=("municipio_id","count"), valor_medio=("valor","mean"), silhueta_media=("silhueta","mean")))

# ---------- Figura 1: Elbow + Silhouette lado a lado ----------
fig, axes = plt.subplots(1, 2, figsize=(9, 3.6))
axes[0].plot(list(ks), inertias, "o-", color="#7c3aed")
axes[0].axvline(5, color="orange", linestyle="--", linewidth=1, label="k=5 (escolhido)")
axes[0].set_xlabel("k (número de clusters)"); axes[0].set_ylabel("Inércia (WCSS)")
axes[0].set_title("Método do Cotovelo"); axes[0].legend(fontsize=8)

axes[1].plot(list(ks), sils, "o-", color="#22d3ee")
axes[1].axvline(5, color="orange", linestyle="--", linewidth=1)
axes[1].set_xlabel("k (número de clusters)"); axes[1].set_ylabel("Coeficiente de Silhueta")
axes[1].set_title("Validação por Silhueta")
plt.tight_layout()
plt.savefig("/home/claude/entrega3/fig_elbow_silhouette.png", dpi=200)
plt.close()

# ---------- Figura 2: Silhueta por amostra (silhouette plot) ----------
fig, ax = plt.subplots(figsize=(6, 4.2))
y_lower = 10
colors = plt.cm.tab10(np.linspace(0,1,best_k))
for i in range(best_k):
    vals = np.sort(sil_samples[km5.labels_==i])
    y_upper = y_lower + len(vals)
    ax.fill_betweenx(np.arange(y_lower,y_upper), 0, vals, facecolor=colors[i], edgecolor=colors[i], alpha=0.8)
    ax.text(-0.05, y_lower + 0.5*len(vals), str(i))
    y_lower = y_upper + 10
ax.axvline(silhouette_score(Xs, km5.labels_), color="red", linestyle="--", label=f"média = {silhouette_score(Xs, km5.labels_):.3f}")
ax.set_xlabel("Coeficiente de silhueta"); ax.set_ylabel("Amostras por cluster")
ax.set_title("Silhouette Plot (k=5)"); ax.legend(fontsize=8)
plt.tight_layout()
plt.savefig("/home/claude/entrega3/fig_silhouette_plot.png", dpi=200)
plt.close()

# ---------- Figura 3: PCA 2D dos clusters ----------
pca = PCA(n_components=2)
Xp = pca.fit_transform(Xs)
fig, ax = plt.subplots(figsize=(5.5,4.5))
scat = ax.scatter(Xp[:,0], Xp[:,1], c=km5.labels_, cmap="tab10", s=60, edgecolor="k", linewidth=0.4)
centers_p = pca.transform(km5.cluster_centers_)
ax.scatter(centers_p[:,0], centers_p[:,1], marker="X", s=180, c="black", label="Centróides")
ax.set_xlabel(f"PC1 ({pca.explained_variance_ratio_[0]*100:.1f}% var.)")
ax.set_ylabel(f"PC2 ({pca.explained_variance_ratio_[1]*100:.1f}% var.)")
ax.set_title("Projeção PCA dos Clusters RFM (k=5)")
ax.legend(fontsize=8)
plt.tight_layout()
plt.savefig("/home/claude/entrega3/fig_pca_clusters.png", dpi=200)
plt.close()

# ---------- Figura 4: Boxplot RFM por cluster ----------
fig, axes = plt.subplots(1,3, figsize=(10,3.6))
for ax, col, label in zip(axes, ["recencia","frequencia","valor"], ["Recência (dias)","Frequência (nº not.)","Valor (casos)"]):
    data = [agg[agg.cluster==c][col] for c in range(best_k)]
    ax.boxplot(data, labels=[f"C{c}" for c in range(best_k)])
    ax.set_title(label, fontsize=10)
plt.suptitle("Distribuição RFM por Cluster (k=5)")
plt.tight_layout()
plt.savefig("/home/claude/entrega3/fig_boxplot_rfm.png", dpi=200)
plt.close()

agg.to_csv("/home/claude/entrega3/agg_resultado.csv", index=False)
print("\nFiguras e CSV salvos em /home/claude/entrega3/")
