import pandas as pd, numpy as np
from datetime import datetime, timedelta

np.random.seed(2026)

municipios_keys = [3550308,3304557,2304400,2927408,3106200,4106902,1302603,2611606,4314902,
                   5300108,2111300,3518800,1501402,3170206,4205407,2800308,3543402,5208707,
                   1400100,1721000,1200401,2704302,2211001,3509502,4113700,2611101,3136702,
                   3301702,4209102,3548500,5002704,1600303,2408102,3304904,5103403,2607901,
                   3552205,4125506,3106705,2916401,1721406,2929206,3552502,4314548,2610707]

niveis = ["sem_casos","controlado","risco_moderado","alto_risco","surto_ativo"]  # ordem de severidade
nivel_idx = {n:i for i,n in enumerate(niveis)}

# distribuição inicial (mesma proporção usada nas Entregas 2-4)
perfil_inicial = (["surto_ativo"]*7 + ["alto_risco"]*8 + ["risco_moderado"]*10 +
                   ["controlado"]*11 + ["sem_casos"]*9)
np.random.shuffle(perfil_inicial)

N_PERIODOS = 5
DIAS_POR_PERIODO = 90
hoje = datetime.now()

# limites de cada período: P1 (mais antigo) .. P5 (mais recente)
periodo_fim = [hoje - timedelta(days=DIAS_POR_PERIODO*(N_PERIODOS-1-i)) for i in range(N_PERIODOS)]
periodo_ini = [d - timedelta(days=DIAS_POR_PERIODO) for d in periodo_fim]

def transicionar(nivel_atual):
    r = np.random.random()
    idx = nivel_idx[nivel_atual]
    if r < 0.75:
        return nivel_atual  # persiste
    elif r < 0.90:
        # move um nível adjacente (para cima ou para baixo), respeitando limites
        delta = np.random.choice([-1, 1])
        novo_idx = min(max(idx + delta, 0), 4)
        return niveis[novo_idx]
    else:
        # choque raro: salto para nível aleatório
        return np.random.choice(niveis)

# parâmetros por perfil, escalados para uma janela de 90 dias
params = {
    "surto_ativo":     dict(n_reg=(8,14),  dias_max=12, casos_range=(140,420)),
    "alto_risco":      dict(n_reg=(5,9),   dias_max=30, casos_range=(75,210)),
    "risco_moderado":  dict(n_reg=(3,6),   dias_max=55, casos_range=(28,95)),
    "controlado":      dict(n_reg=(1,3),   dias_max=80, casos_range=(5,32)),
    "sem_casos":       dict(n_reg=(0,2),   dias_max=88, casos_range=(1,9)),
}

registros = []
trajetorias = {m: [] for m in municipios_keys}

for m, perfil0 in zip(municipios_keys, perfil_inicial):
    nivel = perfil0
    for p in range(N_PERIODOS):
        if p > 0:
            nivel = transicionar(nivel)
        trajetorias[m].append(nivel)
        pr = params[nivel]
        n_reg = np.random.randint(pr["n_reg"][0], pr["n_reg"][1]+1)
        for _ in range(n_reg):
            dias_atras = np.random.randint(0, min(pr["dias_max"], DIAS_POR_PERIODO-1)+1)
            data_not = periodo_fim[p] - timedelta(days=int(dias_atras))
            casos = np.random.randint(pr["casos_range"][0], pr["casos_range"][1])
            registros.append([m, p+1, data_not.strftime("%Y-%m-%d"), casos])

df = pd.DataFrame(registros, columns=["municipio_id","periodo","data_notificacao","casos"])
df["data_notificacao"] = pd.to_datetime(df["data_notificacao"])
df.to_csv("/home/claude/temporal/dados_temporais_raw.csv", index=False)

# ---------- Agregação por (município, período): RFM em janela + acumulado ----------
linhas = []
for m in municipios_keys:
    hist = df[df.municipio_id == m]
    for p in range(1, N_PERIODOS+1):
        fim = periodo_fim[p-1]
        janela = hist[hist.periodo == p]
        freq = len(janela)
        valor = janela["casos"].sum() if freq > 0 else 0
        cumulativo = hist[hist.data_notificacao <= fim]
        if len(cumulativo) > 0:
            recencia = (fim - cumulativo["data_notificacao"].max()).days
        else:
            recencia = 800  # sentinela: nenhuma notificação até esta data
        linhas.append([m, p, recencia, freq, valor, trajetorias[m][p-1]])

agg = pd.DataFrame(linhas, columns=["municipio_id","periodo","recencia","frequencia","valor","perfil_verdadeiro"])
agg.to_csv("/home/claude/temporal/dados_temporais_agregado.csv", index=False)

print(f"Total de municípios: {len(municipios_keys)}")
print(f"Total de registros brutos: {len(df)}")
print(f"Total de linhas agregadas (município x período): {len(agg)}")
print("\nDistribuição de perfis por período:")
print(agg.groupby("periodo")["perfil_verdadeiro"].value_counts().unstack(fill_value=0))
print("\nExemplo de trajetória (primeiros 5 municípios):")
for m in municipios_keys[:5]:
    print(f"  {m}: {trajetorias[m]}")
