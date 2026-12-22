import pandas as pd, numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from datetime import datetime
from sklearn.preprocessing import MinMaxScaler
from sklearn.cluster import KMeans
from libpysal.weights import KNN
from esda.moran import Moran, Moran_Local

np.random.seed(42)
plt.rcParams.update({"font.size": 11, "font.family": "serif"})

df = pd.read_csv("/mnt/user-data/outputs/dados_saude_publica_georfm_v2.csv", parse_dates=["data_notificacao"])
hoje = datetime.now()

agg = df.groupby("municipio_id").agg(
    ultima=("data_notificacao", "max"),
    frequencia=("data_notificacao", "count"),
    valor=("casos", "sum"),
    lat=("latitude", "first"),
    lon=("longitude", "first"),
).reset_index()
agg["recencia"] = (hoje - agg["ultima"]).dt.days

# clusters (para referência/colorir figuras)
X = agg[["recencia","frequencia","valor"]].values
Xs = MinMaxScaler().fit_transform(X)
km = KMeans(n_clusters=5, random_state=42, n_init=10).fit(Xs)
agg["cluster"] = km.labels_

# ---------- Matriz de pesos espaciais (k=5 vizinhos mais próximos, coordenadas geográficas) ----------
coords = agg[["lon","lat"]].values  # KNN espera (x,y) = (lon,lat)
w = KNN.from_array(coords, k=5)
w.transform = "r"  # row-standardized

# ---------- Moran Global sobre Valor (variável que carrega a estrutura de severidade) ----------
y = agg["valor"].values.astype(float)
y_log = np.log1p(y)  # log para reduzir efeito de outliers extremos

moran_valor = Moran(y, w, permutations=999)
moran_log = Moran(y_log, w, permutations=999)

print("="*70)
print("MORAN GLOBAL — Autocorrelação espacial da variável Valor (severidade)")
print("="*70)
print(f"Valor bruto:      I = {moran_valor.I:.4f}  |  p (permutação, 999x) = {moran_valor.p_sim:.4f}")
print(f"log(1+Valor):     I = {moran_log.I:.4f}  |  p (permutação, 999x) = {moran_log.p_sim:.4f}")
print(f"\nEsperado sob hipótese nula (aleatoriedade espacial): I ≈ {moran_valor.EI:.4f}")
print("Interpretação: I próximo de 0 e p não significativo (p > 0,05) indicam")
print("ausência de autocorrelação espacial — municípios de alta/baixa severidade")
print("não estão geograficamente agrupados mais do que se esperaria ao acaso.")

# ---------- Moran Local (LISA) ----------
lisa = Moran_Local(y_log, w, permutations=999)
agg["lisa_I"] = lisa.Is
agg["lisa_p"] = lisa.p_sim
agg["lisa_quadrante"] = lisa.q  # 1=HH, 2=LH, 3=LL, 4=HL
quad_labels = {1:"Alto-Alto", 2:"Baixo-Alto", 3:"Baixo-Baixo", 4:"Alto-Baixo"}
agg["lisa_quadrante_nome"] = agg["lisa_quadrante"].map(quad_labels)
agg["lisa_significativo"] = agg["lisa_p"] < 0.05

print("\n" + "="*70)
print("MORAN LOCAL (LISA) — Clusters espaciais significativos (p<0,05)")
print("="*70)
n_sig = agg["lisa_significativo"].sum()
print(f"Municípios com padrão espacial local significativo: {n_sig} de {len(agg)} ({n_sig/len(agg)*100:.1f}%)")
if n_sig > 0:
    print(agg[agg.lisa_significativo][["municipio_id","valor","lisa_quadrante_nome","lisa_p"]].to_string(index=False))
else:
    print("Nenhum município apresentou padrão espacial local estatisticamente significativo.")

# ---------- Figura 1: Mapa dos municípios coloridos por severidade (Valor) ----------
fig, ax = plt.subplots(figsize=(6,5.2))
sca = ax.scatter(agg.lon, agg.lat, c=np.log1p(agg.valor), cmap="Reds", s=90, edgecolor="k", linewidth=0.5)
plt.colorbar(sca, ax=ax, label="log(1+Valor)")
ax.set_xlabel("Longitude"); ax.set_ylabel("Latitude")
ax.set_title("Distribuição Geográfica da Severidade (Valor)\n45 municípios brasileiros")
plt.tight_layout()
plt.savefig("/home/claude/espacial/fig_mapa_severidade.png", dpi=200)
plt.close()

# ---------- Figura 2: Moran Scatterplot ----------
y_std = (y_log - y_log.mean()) / y_log.std()
y_lag = w.sparse.dot(y_std)
fig, ax = plt.subplots(figsize=(5.2,4.6))
colors_q = {1:"#b91c1c", 2:"#93c5fd", 3:"#1e3a8a", 4:"#fca5a5"}
for q in [1,2,3,4]:
    mask = agg.lisa_quadrante == q
    ax.scatter(y_std[mask], y_lag[mask], c=colors_q[q], label=quad_labels[q], s=70, edgecolor="k", linewidth=0.4)
ax.axhline(0, color="gray", linewidth=0.8); ax.axvline(0, color="gray", linewidth=0.8)
z = np.polyfit(y_std, y_lag, 1)
xs = np.linspace(y_std.min(), y_std.max(), 50)
ax.plot(xs, z[0]*xs+z[1], "k--", linewidth=1, label=f"I = {moran_log.I:.3f}")
ax.set_xlabel("Valor padronizado (log)"); ax.set_ylabel("Defasagem espacial (média dos 5 vizinhos)")
ax.set_title("Moran Scatterplot — log(Valor)\n(sem padrão espacial significativo)")
ax.legend(fontsize=8, loc="best")
plt.tight_layout()
plt.savefig("/home/claude/espacial/fig_moran_scatter.png", dpi=200)
plt.close()

agg.to_csv("/home/claude/espacial/resultado_espacial.csv", index=False)
print("\nFiguras e CSV salvos.")
