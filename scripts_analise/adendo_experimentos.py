"""
Adendo — Resposta aos comentários do Prof. Cleber Zanchettin
Implementa os 3 pontos pendentes:
  (#3) Normalizar M por população (taxa por 100 mil habitantes)
  (#2) Incluir variáveis espaciais/contextuais (população, densidade, coordenadas)
  (#5) Autoencoder + clusterização no espaço latente, comparado ao espaço original
"""
import pandas as pd, numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from datetime import datetime
from sklearn.preprocessing import MinMaxScaler
from sklearn.cluster import KMeans
from sklearn.metrics import silhouette_score, davies_bouldin_score
from sklearn.neural_network import MLPRegressor
from sklearn.decomposition import PCA

np.random.seed(42)
plt.rcParams.update({"font.size": 11, "font.family": "serif"})

# ---------- 1. Dados base (RFM), com Recência corrigida (data atual real) ----------
df = pd.read_csv("/mnt/user-data/outputs/dados_saude_publica_georfm_v2.csv", parse_dates=["data_notificacao"])
hoje = datetime.now()

agg = df.groupby("municipio_id").agg(
    ultima=("data_notificacao", "max"),
    frequencia=("data_notificacao", "count"),
    casos_total=("casos", "sum"),
    lat=("latitude", "first"),
    lon=("longitude", "first"),
).reset_index()
agg["recencia"] = (hoje - agg["ultima"]).dt.days

# ---------- 2. Variáveis espaciais/contextuais (Comentário #2) ----------
# População e área (km²) — estimativas aproximadas, Censo 2022 IBGE, uso exploratório.
pop_area = {
    3550308:(11451999,1521), 3304557:(6211000,1200), 2304400:(2428708,314),
    2927408:(2418000,693), 3106200:(2315560,331), 4106902:(1773718,435),
    1302603:(2063689,11401), 2611606:(1488920,218), 4314902:(1332570,496),
    5300108:(2817381,5760), 2111300:(1037775,582), 3518800:(1291000,318),
    1501402:(1303403,1059), 3170206:(706597,4115), 4205407:(537000,675),
    2800308:(664000,182), 3543402:(720000,651), 5208707:(1437000,739),
    1400100:(419000,5688), 1721000:(313000,2218), 1200401:(413000,8835),
    2704302:(1025000,509), 2211001:(866000,1392), 3509502:(1139000,794),
    4113700:(575000,1651), 2611101:(354000,4562), 3136702:(573000,1429),
    3301702:(924000,467), 4209102:(604000,1126), 3548500:(433000,281),
    5002704:(906000,8096), 1600303:(522000,6563), 2408102:(890000,167),
    3304904:(1000000,249), 5103403:(650000,3538), 2607901:(392000,41),
    3552205:(317000,626), 4125506:(330000,946), 3106705:(445000,346),
    2916401:(619000,1339), 1721406:(50000,940), 2929206:(342000,3705),
    3552502:(695000,450), 4314548:(517000,1653), 2610707:(334000,94),
}
agg["populacao"] = agg["municipio_id"].map(lambda x: pop_area[x][0])
agg["area_km2"] = agg["municipio_id"].map(lambda x: pop_area[x][1])
agg["densidade"] = agg["populacao"] / agg["area_km2"]

# ---------- 3. Comentário #3: M normalizado (taxa por 100 mil habitantes) ----------
agg["valor_absoluto"] = agg["casos_total"]
agg["valor_normalizado"] = agg["casos_total"] / agg["populacao"] * 100000

print("=== Comparação: Top 5 por Valor ABSOLUTO vs. Valor NORMALIZADO ===")
print("\nTop 5 — Valor absoluto (viés para municípios grandes):")
print(agg.nlargest(5, "valor_absoluto")[["municipio_id","casos_total","populacao","valor_absoluto"]].to_string(index=False))
print("\nTop 5 — Valor normalizado (taxa por 100 mil hab.):")
print(agg.nlargest(5, "valor_normalizado")[["municipio_id","casos_total","populacao","valor_normalizado"]].round(1).to_string(index=False))

# ---------- 4. Três clusterizações para comparar ----------
def cluster_and_score(X, label):
    scaler = MinMaxScaler()
    Xs = scaler.fit_transform(X)
    km = KMeans(n_clusters=5, random_state=42, n_init=10).fit(Xs)
    sil = silhouette_score(Xs, km.labels_)
    db = davies_bouldin_score(Xs, km.labels_)
    print(f"{label:45s} | silhueta={sil:.3f} | davies-bouldin={db:.3f}")
    return Xs, km.labels_, sil, db

print("\n=== Comparação de clusterização (k=5) ===")

# (A) Baseline: RFM original (absoluto) — como nas Entregas 2-4
X_a = agg[["recencia","frequencia","valor_absoluto"]].values
Xs_a, y_a, sil_a, db_a = cluster_and_score(X_a, "(A) RFM original (M absoluto)")

# (B) RFM com M normalizado (Comentário #3)
X_b = agg[["recencia","frequencia","valor_normalizado"]].values
Xs_b, y_b, sil_b, db_b = cluster_and_score(X_b, "(B) RFM com M normalizado (taxa/100k)")

# (C) RFM + variáveis espaciais/contextuais (Comentário #2)
agg["log_pop"] = np.log1p(agg["populacao"])
agg["log_dens"] = np.log1p(agg["densidade"])
X_c = agg[["recencia","frequencia","valor_normalizado","log_pop","log_dens"]].values
Xs_c, y_c, sil_c, db_c = cluster_and_score(X_c, "(C) RFM normalizado + pop./densidade")

# (D) Autoencoder (espaço latente 2D) + K-Means (Comentário #5)
# "Autoencoder pobre" via MLPRegressor treinado para reconstruir a entrada (X->X),
# com gargalo de 2 neurônios; extrai-se a ativação do gargalo por forward-pass manual.
ae = MLPRegressor(hidden_layer_sizes=(6, 2, 6), activation="tanh", solver="adam",
                   max_iter=5000, random_state=42, alpha=0.001)
ae.fit(Xs_c, Xs_c)

def forward_to_bottleneck(mlp, X):
    # camadas: entrada -> [6] -> [2] (gargalo) -> [6] -> saída
    A = X
    for i in range(2):  # duas primeiras camadas de pesos levam até o gargalo (índice 1 = 2 neurônios)
        Z = A @ mlp.coefs_[i] + mlp.intercepts_[i]
        A = np.tanh(Z)
    return A

latent = forward_to_bottleneck(ae, Xs_c)
scaler_lat = MinMaxScaler()
latent_s = scaler_lat.fit_transform(latent)
km_lat = KMeans(n_clusters=5, random_state=42, n_init=10).fit(latent_s)
sil_d = silhouette_score(latent_s, km_lat.labels_)
db_d = davies_bouldin_score(latent_s, km_lat.labels_)
y_d = km_lat.labels_
print(f"{'(D) Autoencoder — espaço latente 2D + K-Means':45s} | silhueta={sil_d:.3f} | davies-bouldin={db_d:.3f}")

# ---------- 5. Figura: comparação de silhueta entre as 4 abordagens ----------
labels = ["(A) RFM\noriginal", "(B) RFM\nnormalizado", "(C) RFM+espacial\n(normalizado)", "(D) Autoencoder\n(latente 2D)"]
sils = [sil_a, sil_b, sil_c, sil_d]
dbs = [db_a, db_b, db_c, db_d]

fig, axes = plt.subplots(1, 2, figsize=(9, 3.8))
colors = ["#94a3b8", "#7c3aed", "#22d3ee", "#ef4444"]
axes[0].bar(labels, sils, color=colors)
axes[0].set_ylabel("Coeficiente de Silhueta"); axes[0].set_title("Silhueta (maior = melhor)")
axes[0].tick_params(axis='x', labelsize=8)
axes[1].bar(labels, dbs, color=colors)
axes[1].set_ylabel("Davies-Bouldin"); axes[1].set_title("Davies-Bouldin (menor = melhor)")
axes[1].tick_params(axis='x', labelsize=8)
plt.tight_layout()
plt.savefig("/home/claude/adendo/fig_comparacao_espacos.png", dpi=200)
plt.close()

# ---------- 6. Figura: espaço latente do autoencoder colorido pelos clusters ----------
fig, ax = plt.subplots(figsize=(5.2, 4.3))
scat = ax.scatter(latent[:, 0], latent[:, 1], c=y_d, cmap="tab10", s=60, edgecolor="k", linewidth=0.4)
ax.set_xlabel("Dimensão latente 1"); ax.set_ylabel("Dimensão latente 2")
ax.set_title("Espaço Latente do Autoencoder (2D)\ncolorido por cluster K-Means")
plt.tight_layout()
plt.savefig("/home/claude/adendo/fig_latent_space.png", dpi=200)
plt.close()

# ---------- 7. Tabela comparativa dos rótulos de cluster A vs D (concordância) ----------
from sklearn.metrics import adjusted_rand_score
ari_ab = adjusted_rand_score(y_a, y_b)
ari_ac = adjusted_rand_score(y_a, y_c)
ari_ad = adjusted_rand_score(y_a, y_d)
print(f"\nConcordância (ARI) com o cluster original (A):")
print(f"  A vs B (M normalizado):        ARI={ari_ab:.3f}")
print(f"  A vs C (+ espacial):           ARI={ari_ac:.3f}")
print(f"  A vs D (autoencoder latente):  ARI={ari_ad:.3f}")

agg.to_csv("/home/claude/adendo/resultado_agregado.csv", index=False)
print("\nFiguras e CSV salvos.")
