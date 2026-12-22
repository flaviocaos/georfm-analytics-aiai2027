# Baixa do InfoDengue a série semanal de dengue dos 40 municípios do GeoRFM
# e junta tudo num CSV só: infodengue_40mun_2016_2022.csv
# Uso (no seu PC, com Python 3 instalado):  python baixar_infodengue.py
import csv, io, time, urllib.parse, urllib.request

ANO_INI, ANO_FIM = 2016, 2022
SAIDA = f"infodengue_40mun_{ANO_INI}_{ANO_FIM}.csv"
MUNICIPIOS = {
    "3550308": "São Paulo", "2910800": "Feira de Santana", "4113700": "Londrina",
    "1716109": "Paraíso do Tocantins", "1400100": "Boa Vista", "1200401": "Rio Branco",
    "2927408": "Salvador", "3106200": "Belo Horizonte", "4106902": "Curitiba",
    "1302603": "Manaus", "2611606": "Recife", "3543402": "Ribeirão Preto",
    "3170206": "Uberlândia", "5208707": "Goiânia", "3304557": "Rio de Janeiro",
    "4314902": "Porto Alegre", "3136702": "Juiz de Fora", "5002704": "Campo Grande",
    "5103403": "Cuiabá", "2408102": "Natal", "2704302": "Maceió", "2800308": "Aracaju",
    "2211001": "Teresina", "2611101": "Petrolina", "1721000": "Palmas", "1600303": "Macapá",
    "5300108": "Brasília", "3106705": "Betim", "3554102": "Taubaté",
    "4125506": "São José dos Pinhais", "2933307": "Vitória da Conquista",
    "4305108": "Caxias do Sul", "1501402": "Belém", "2111300": "São Luís",
    "3518800": "Guarulhos", "3509502": "Campinas", "3548500": "Santos",
    "4209102": "Joinville", "4205407": "Florianópolis", "2304400": "Fortaleza",
}
BASE = "https://info.dengue.mat.br/api/alertcity"

cabecalho, linhas, falhas = None, [], []
for i, (geocode, nome) in enumerate(MUNICIPIOS.items(), 1):
    params = dict(geocode=geocode, disease="dengue", format="csv",
                  ew_start=1, ew_end=53, ey_start=ANO_INI, ey_end=ANO_FIM)
    url = BASE + "?" + urllib.parse.urlencode(params)
    try:
        with urllib.request.urlopen(url, timeout=60) as r:
            texto = r.read().decode("utf-8")
        leitor = csv.reader(io.StringIO(texto))
        cab = next(leitor); dados = list(leitor)
        if cabecalho is None:
            cabecalho = cab + ["municipio_nome_geo", "geocode"]
        for row in dados:
            linhas.append(row + [nome, geocode])
        print(f"{i:2d}/40 {nome}: {len(dados)} semanas")
    except Exception as e:
        falhas.append(nome); print(f"{i:2d}/40 {nome}: FALHOU ({e})")
    time.sleep(1)

with open(SAIDA, "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f); w.writerow(cabecalho); w.writerows(linhas)
print(f"\nPronto: {SAIDA} com {len(linhas)} linhas.")
if falhas:
    print("Falharam (rode de novo ou baixe no site):", ", ".join(falhas))
