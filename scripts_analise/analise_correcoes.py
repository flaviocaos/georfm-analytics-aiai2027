import pandas as pd, numpy as np
from datetime import datetime
from sklearn.preprocessing import MinMaxScaler
from sklearn.cluster import KMeans
from sklearn.metrics import silhouette_score, silhouette_samples, davies_bouldin_score, adjusted_rand_score

np.random.seed(42)

# ---------- 0. Recuperar rótulos verdadeiros do gerador (seed=7) ----------
np.random.seed(7)
municipios_keys = [3550308,3304557,2304400,2927408,3106200,4106902,1302603,2611606,4314902,
                   5300108,2111300,3518800,1501402,3170206,4205407,2800308,3543402,5208707,
                   1400100,1721000,1200401,2704302,2211001,3509502,4113700,2611101,3136702,
                   3301702,4209102,3548500,5002704,1600303,2408102,3304904,5103403,2607901,
                   3552205,4125506,3106705,2916401,1721406,2929206,3552502,4314548,2610707]
perfil_true = (["surto_ativo"]*7 + ["alto_risco"]*8 + ["risco_moderado"]*10 +
               ["controlado"]*11 + ["sem_casos"]*9)
np.random.shuffle(perfil_true)
true_label_map = dict(zip(municipios_keys, perfil_true))

# ---------- 1. Dados agregados (RFM), Recência corrigida (data atual real) ----------
np.random.seed(42)
df = pd.read_csv("/mnt/user-data/outputs/dados_saude_publica_georfm_v2.csv", parse_dates=["data_notificacao"])
hoje = datetime.now()

agg = df.groupby("municipio_id").agg(
    ultima=("data_notificacao", "max"),
    frequencia=("data_notificacao", "count"),
    valor=("casos", "sum"),
).reset_index()
agg["recencia"] = (hoje - agg["ultima"]).dt.days
agg["perfil_verdadeiro"] = agg["municipio_id"].map(true_label_map)

X = agg[["recencia", "frequencia", "valor"]].values
scaler = MinMaxScaler()
Xs = scaler.fit_transform(X)

y_true = agg["perfil_verdadeiro"].astype("category").cat.codes.values

print("="*70)
print("ITEM 8a — ARI entre rótulo VERDADEIRO do gerador e cluster K-Means")
print("="*70)
for k in [4, 5]:
    km = KMeans(n_clusters=k, random_state=42, n_init=10).fit(Xs)
    ari = adjusted_rand_score(y_true, km.labels_)
    sil = silhouette_score(Xs, km.labels_)
    print(f"k={k}: ARI(verdadeiro, K-Means) = {ari:.3f}  |  silhueta = {sil:.3f}")
    if k == 5:
        km5 = km
        y5 = km.labels_

print("\nInterpretação: ARI=1.0 indicaria recuperação perfeita dos grupos originais")
print("(confirmaria a preocupação #2 do professor: a 'descoberta' seria só a geração).")
print("ARI moderado indica que ruído/sobreposição introduzidos na geração dos dados")
print("tornam a tarefa não totalmente trivial, mesmo com rótulos pré-definidos.")

print("\n" + "="*70)
print("ITEM 8b — Min-max vs. binning por quartis (score RFM 1-5): teste de sensibilidade")
print("="*70)
# Variante A: min-max (já usada em todas as entregas)
km_minmax = KMeans(n_clusters=5, random_state=42, n_init=10).fit(Xs)

# Variante B: score por quintil (1-5) em cada dimensão, popular na literatura de marketing RFM
def quintile_score(series, reverse=False):
    ranks = pd.qcut(series.rank(method="first"), 5, labels=[1,2,3,4,5]).astype(int)
    return (6 - ranks) if reverse else ranks

agg["r_score"] = quintile_score(agg["recencia"], reverse=True)   # recência menor = melhor score
agg["f_score"] = quintile_score(agg["frequencia"], reverse=False)
agg["m_score"] = quintile_score(agg["valor"], reverse=False)
X_quintil = agg[["r_score","f_score","m_score"]].values.astype(float)
scaler_q = MinMaxScaler()
Xq = scaler_q.fit_transform(X_quintil)
km_quintil = KMeans(n_clusters=5, random_state=42, n_init=10).fit(Xq)

ari_impl = adjusted_rand_score(km_minmax.labels_, km_quintil.labels_)
print(f"Distribuição (min-max):        {np.bincount(km_minmax.labels_)}")
print(f"Distribuição (score 1-5):      {np.bincount(km_quintil.labels_)}")
print(f"ARI entre as duas variantes de pré-processamento: {ari_impl:.3f}")
n_mudam = np.sum(km_minmax.labels_ != km_quintil.labels_)  # nota: rótulos de cluster não são diretamente comparáveis sem alinhamento
print(f"(nota: comparação direta de índices de cluster não é válida sem realinhamento;")
print(f" o ARI acima é a métrica correta de concordância entre partições)")

print("\n" + "="*70)
print("ITEM 8c — Estabilidade do K-Means (30 sementes por k)")
print("="*70)
for k in [4, 5]:
    sils = []
    for seed in range(30):
        km_s = KMeans(n_clusters=k, random_state=seed, n_init=10).fit(Xs)
        sils.append(silhouette_score(Xs, km_s.labels_))
    sils = np.array(sils)
    print(f"k={k}: silhueta média = {sils.mean():.4f}  |  desvio padrão = {sils.std():.4f}  |  min={sils.min():.4f}  max={sils.max():.4f}")

print("\n" + "="*70)
print("ITEM 5 — Lista de municípios ambíguos (menor silhueta, cluster 'Controlado')")
print("="*70)
sil_samples = silhouette_samples(Xs, y5)
agg["cluster_k5"] = y5
agg["silhueta_individual"] = sil_samples

# identifica o cluster com menor silhueta média (equivalente ao "Controlado"/C3)
media_por_cluster = agg.groupby("cluster_k5")["silhueta_individual"].mean().sort_values()
cluster_ambiguo = media_por_cluster.index[0]
print(f"Cluster com menor silhueta média: {cluster_ambiguo} (média={media_por_cluster.iloc[0]:.3f}, n={sum(y5==cluster_ambiguo)})")

top_ambiguos = agg[agg.cluster_k5 == cluster_ambiguo].sort_values("silhueta_individual").head(6)
print("\n6 municípios mais ambíguos (menor silhueta individual) dentro desse cluster:")
print(top_ambiguos[["municipio_id","recencia","frequencia","valor","silhueta_individual"]].round(3).to_string(index=False))

# ---------- Reexame Fig 6: qual variável mais discrimina os clusters (item 6) ----------
print("\n" + "="*70)
print("ITEM 6 — Reexame: qual variável mais discrimina os 5 clusters?")
print("="*70)
for col in ["recencia","frequencia","valor"]:
    medias = agg.groupby("cluster_k5")[col].mean().sort_values()
    print(f"{col:12s}: médias por cluster ordenadas = {medias.round(1).tolist()}")

agg.to_csv("/home/claude/entrega3_fix/resultado_completo.csv", index=False)
print("\nCSV salvo com todos os resultados.")
