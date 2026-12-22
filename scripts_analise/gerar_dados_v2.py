import pandas as pd
import numpy as np
from datetime import datetime, timedelta

np.random.seed(7)

# Conjunto ampliado: 45 municípios reais (IBGE), com maior variabilidade
# para permitir análise quantitativa mais robusta (silhueta, Davies-Bouldin)

municipios = {
    3550308:"São Paulo/SP", 3304557:"Rio de Janeiro/RJ", 2304400:"Fortaleza/CE",
    2927408:"Salvador/BA", 3106200:"Belo Horizonte/MG", 4106902:"Curitiba/PR",
    1302603:"Manaus/AM", 2611606:"Recife/PE", 4314902:"Porto Alegre/RS",
    5300108:"Brasília/DF", 2111300:"São Luís/MA", 3518800:"Guarulhos/SP",
    1501402:"Belém/PA", 3170206:"Uberlândia/MG", 4205407:"Florianópolis/SC",
    2800308:"Aracaju/SE", 3543402:"Ribeirão Preto/SP", 5208707:"Goiânia/GO",
    1400100:"Boa Vista/RR", 1721000:"Palmas/TO", 1200401:"Rio Branco/AC",
    2704302:"Maceió/AL", 2211001:"Teresina/PI", 3509502:"Campinas/SP",
    4113700:"Londrina/PR", 2611101:"Petrolina/PE", 3136702:"Juiz de Fora/MG",
    3301702:"Duque de Caxias/RJ", 4209102:"Joinville/SC", 3548500:"Santos/SP",
    5002704:"Campo Grande/MS", 1600303:"Macapá/AP", 2408102:"Natal/RN",
    3304904:"São Gonçalo/RJ", 5103403:"Cuiabá/MT", 2607901:"Olinda/PE",
    3552205:"Taubaté/SP", 4125506:"São José dos Pinhais/PR", 3106705:"Betim/MG",
    2916401:"Feira de Santana/BA", 1721406:"Paraíso do Tocantins/TO",
    2929206:"Vitória da Conquista/BA", 3552502:"Sorocaba/SP",
    4314548:"Caxias do Sul/RS", 2610707:"Paulista/PE"
}

perfil = (["surto_ativo"]*7 + ["alto_risco"]*8 + ["risco_moderado"]*10 +
          ["controlado"]*11 + ["sem_casos"]*9)
np.random.shuffle(perfil)

hoje = datetime(2025, 8, 31)
rows = []

# coordenadas aproximadas (reaproveitando + novas)
coords_extra = {
    3509502:(-22.9099,-47.0626), 4113700:(-23.3103,-51.1628), 2611101:(-9.3891,-40.5030),
    3136702:(-21.7642,-43.3496), 3301702:(-22.7858,-43.3053), 4209102:(-26.3044,-48.8487),
    3548500:(-23.9608,-46.3339), 5002704:(-20.4697,-54.6201), 1600303:(0.0349,-51.0694),
    2408102:(-5.7945,-35.2110), 3304904:(-22.8268,-43.0634), 5103403:(-15.6014,-56.0979),
    2607901:(-7.9938,-34.8511), 3552205:(-23.0206,-45.5561), 4125506:(-25.5304,-49.2062),
    3106705:(-19.9678,-44.1980), 2916401:(-12.2664,-38.9663), 1721406:(-10.1737,-48.8975),
    2929206:(-14.8661,-40.8394), 3552502:(-23.5015,-47.4526), 4314548:(-29.1634,-51.1797),
    2610707:(-7.9407,-34.8728),
}
coords = {
    3550308:(-23.5505,-46.6333), 3304557:(-22.9068,-43.1729), 2304400:(-3.7319,-38.5267),
    2927408:(-12.9777,-38.5016), 3106200:(-19.9167,-43.9345), 4106902:(-25.4284,-49.2733),
    1302603:(-3.1190,-60.0217), 2611606:(-8.0476,-34.8770), 4314902:(-30.0346,-51.2177),
    5300108:(-15.7939,-47.8828), 2111300:(-2.5297,-44.3028), 3518800:(-23.4538,-46.5333),
    1501402:(-1.4558,-48.4902), 3170206:(-18.9186,-48.2772), 4205407:(-27.5954,-48.5480),
    2800308:(-10.9472,-37.0731), 3543402:(-21.1775,-47.8103), 5208707:(-16.6869,-49.2648),
    1400100:(2.8235,-60.6758), 1721000:(-10.2491,-48.3243), 1200401:(-9.9754,-67.8249),
    2704302:(-9.6498,-35.7089), 2211001:(-5.0892,-42.8019),
}
coords.update(coords_extra)

for (cod, nome), p in zip(municipios.items(), perfil):
    lat, lon = coords[cod]
    if p == "surto_ativo":
        n_reg = np.random.randint(18, 26); dias_max = 12; casos_range = (140, 420)
    elif p == "alto_risco":
        n_reg = np.random.randint(11, 18); dias_max = 35; casos_range = (75, 210)
    elif p == "risco_moderado":
        n_reg = np.random.randint(6, 11); dias_max = 95; casos_range = (28, 95)
    elif p == "controlado":
        n_reg = np.random.randint(3, 6); dias_max = 190; casos_range = (5, 32)
    else:
        n_reg = np.random.randint(1, 3); dias_max = 380; casos_range = (1, 9)

    for _ in range(n_reg):
        dias_atras = np.random.randint(0, dias_max)
        data_not = hoje - timedelta(days=int(dias_atras))
        casos = np.random.randint(casos_range[0], casos_range[1])
        rows.append([cod, data_not.strftime("%Y-%m-%d"), casos, lat, lon])

df = pd.DataFrame(rows, columns=["municipio_id","data_notificacao","casos","latitude","longitude"])
df = df.sort_values(["municipio_id","data_notificacao"]).reset_index(drop=True)
df.to_csv("/mnt/user-data/outputs/dados_saude_publica_georfm_v2.csv", index=False)
print("Total registros:", len(df), "| Municípios:", df.municipio_id.nunique())
