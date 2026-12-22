# Análise com dados reais de dengue (InfoDengue, 40 municípios, 157 semanas: 2023-01-01 a 2025-12-28)
# Uso: python analise_dados_reais.py <pasta_com_csvs> <gerar_dados_v2.py> <saida>
import sys, glob, json
import numpy as np, pandas as pd
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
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

SRC, GEN, OUT = sys.argv[1:4]
plt.rcParams.update({"font.size":10,"font.family":"serif","axes.spines.top":False,"axes.spines.right":False})
R = {}; SEG = ["Surto Ativo","Alto Risco","Risco Moderado","Controlado","Sem Casos"]
ALERTA = 3   # semana "de alerta alto" = nível InfoDengue >= 3 (laranja/vermelho)
FMIN = 4     # trimestre "de surto" = >= 4 das 13 semanas em alerta alto

# ---------- carga ----------
fr = []
for f in sorted(glob.glob(f"{SRC}/*.csv")):
    d = pd.read_csv(f, dtype={"id":str}); d["ibge"] = d["id"].str[:7]; fr.append(d)
D = pd.concat(fr, ignore_index=True); D["data"] = pd.to_datetime(D.data_iniSE); D["inc"] = D.casos/D["pop"]*1e5
D = D.sort_values(["ibge","data"]).reset_index(drop=True)
R["n_municipios"] = int(D.ibge.nunique()); R["n_semanas"] = int(D.groupby("ibge").size().iloc[0]); R["semanas_zero_casos"] = int((D.casos==0).sum())
R["periodo"] = [str(D.data.min().date()), str(D.data.max().date())]
# coordenadas (reaproveitadas da base sintética, por nome)
ns = {}; src = open(GEN).read(); exec(src[:src.index("hoje =")], ns)
i0 = src.index("coords_extra = {"); i1 = src.index("coords.update(coords_extra)"); exec(src[i0:i1].replace("coords_extra = {","coords_extra = {",1), ns)
exec(src[src.index("coords = {"):src.index("coords.update")], ns); ns["coords"].update(ns["coords_extra"])
nome2coord = {v.split("/")[0]: ns["coords"][k] for k,v in ns["municipios"].items()}
D["lat"] = D.municipio_nome.map(lambda n: nome2coord[n][0]); D["lon"] = D.municipio_nome.map(lambda n: nome2coord[n][1])

# ---------- CSV para a plataforma: 1 linha por semana de alerta alto; casos = incidência semanal por 100 mil (arredondada) ----------
ev = D[D.nivel>=ALERTA].copy()
plat = pd.DataFrame({"municipio_id":ev.ibge.astype(int),"data_notificacao":ev.data.dt.strftime("%Y-%m-%d"),
                     "casos":ev.inc.round().astype(int),"latitude":ev.lat.round(4),"longitude":ev.lon.round(4)})
plat.to_csv(f"{OUT}/dados_dengue_real_georfm.csv", index=False)
R["plataforma_linhas"] = len(plat)

# ---------- funções comuns (replicam a plataforma) ----------
def mm(v): v=np.asarray(v,float); return np.full(len(v),.5) if v.max()==v.min() else (v-v.min())/(v.max()-v.min())
sc = lambda v: np.where(v>=.75,5,np.where(v>=.5,4,np.where(v>=.35,3,np.where(v>=.2,2,1))))
def regras(rec, freq, val):
    rn = mm(1-mm(rec)); fn = mm(freq); mn = mm(val)
    s = (sc(rn)+sc(fn)+sc(mn))/3
    return np.where(s>=4.2,0,np.where(s>=3.4,1,np.where(s>=2.5,2,np.where(s>=1.8,3,4)))), np.c_[rn,fn,mn], s
conc_gini = lambda x: (2*np.sum(np.arange(1,len(x)+1)*np.sort(x))/(len(x)*np.sum(x)) - (len(x)+1)/len(x))

# ================= A) NÍVEL MUNICÍPIO (janela inteira) — o que a plataforma processa =================
fim = D.data.max() + pd.Timedelta(days=6)
g = ev.groupby("ibge")
M = pd.DataFrame({"nome":g.municipio_nome.first(),"ultima":g.data.max(),"freq":g.size(),"valor":g.inc.sum()}).reset_index()
M["rec"] = (fim - M.ultima).dt.days
M["regra"], XpM, sM = regras(M.rec, M.freq, M.valor)
M["km"] = KMeans(5,random_state=42,n_init=10).fit(MinMaxScaler().fit_transform(M[["rec","freq","valor"]])).labels_
R["A_n"] = len(M); R["A_regra_counts"] = np.bincount(M.regra,minlength=5).tolist()
R["A_ARI_regra_km"] = round(ARI(M.regra,M.km),3)
R["A_segmentos"] = {SEG[i]: M[M.regra==i].nome.tolist() for i in range(5)}
R["A_tabela"] = M[["nome","rec","freq","valor","regra"]].round(1).sort_values("valor",ascending=False).to_dict("records")

M.assign(segmento=[SEG[i] for i in M.regra])[["ibge","nome","rec","freq","valor","segmento"]].round(1).to_csv(f"{OUT}/resultado_por_municipio_reais.csv",index=False)
# ================= B) UNIDADES MUNICÍPIO×TRIMESTRE (13 semanas) =================
D["idx"] = D.groupby("ibge").cumcount(); D = D[D.idx<156].copy(); D["q"] = D.idx//13 + 1
rows = []
for (ib,q),x in D.groupby(["ibge","q"]):
    qend = x.data.max() + pd.Timedelta(days=6); al = x[x.nivel>=ALERTA]
    rows.append(dict(ibge=ib,nome=x.municipio_nome.iloc[0],q=q,F=len(al),V=x.inc.sum(),
                     R=(qend-al.data.max()).days if len(al) else 91, Vmax=x.inc.max()))
U = pd.DataFrame(rows)
U["regra"], XpU, sU = regras(U.R, U.F, U.V)
XsU = MinMaxScaler().fit_transform(U[["R","F","V"]])
kmU = KMeans(5,random_state=42,n_init=10).fit(XsU); U["km"] = kmU.labels_
R["B_n_unidades"] = len(U); R["B_regra_counts"] = np.bincount(U.regra,minlength=5).tolist(); R["B_km_counts"] = np.bincount(U.km,minlength=5).tolist()
R["B_ARI_regra_km"] = round(ARI(U.regra,U.km),3)
# dimensionalidade
pca = PCA(3).fit(XsU); R["B_pca_var"] = pca.explained_variance_ratio_.round(4).tolist(); R["B_pca_load"] = pca.components_.round(3).tolist()
R["B_ARI_km_pc1"] = round(ARI(KMeans(5,random_state=42,n_init=10).fit(pca.transform(XsU)[:,:1]).labels_,U.km),3)
R["B_ARI_km_valor"] = round(ARI(KMeans(5,random_state=42,n_init=10).fit(U[["V"]]).labels_,U.km),3)
R["B_spearman"] = U[["R","F","V"]].corr(method="spearman").round(3).values.tolist()
R["B_spearman_valor_regra"] = round(spearmanr(U.V,-U.regra)[0],3)
# concentração (Valor = incidência acumulada)
tot = U.V.sum(); srt = np.sort(U.V.values)[::-1]; cum = np.cumsum(srt)/tot; k3 = int(round(len(U)/3))
R["B_top_terco_pct_valor"] = round(100*cum[k3-1],1); R["B_gini"] = round(conc_gini(U.V.values),3)
cs = U.groupby("regra").agg(n=("V","size"),v=("V","sum")).reindex(range(5),fill_value=0); cs["pm"]=100*cs.n/len(U); cs["pv"]=100*cs.v/tot
R["B_conc_regra"] = cs.round(1).reset_index().to_dict("records")
# validação por k
ks = range(2,9); mk = {}
for k in ks:
    m = KMeans(k,random_state=42,n_init=10).fit(XsU); mk[k] = dict(inercia=round(m.inertia_,2),sil=round(silhouette_score(XsU,m.labels_),3),db=round(davies_bouldin_score(XsU,m.labels_),3))
R["B_metricas_k"] = mk
# MLP e baselines predizendo o segmento das regras: leave-one-municipality-out
grp = U.ibge.values; y = U.regra.values
mods = {"Dummy (majoritária)":lambda:DummyClassifier(strategy="most_frequent"),"Reg. Logística":lambda:LogisticRegression(max_iter=3000),
        "Árvore (prof.=3)":lambda:DecisionTreeClassifier(max_depth=3,random_state=42),"k-NN (k=3)":lambda:KNeighborsClassifier(3),
        "MLP (32,16)":lambda:MLPClassifier((32,16),max_iter=3000,random_state=42)}
def logo(mk_):
    p = np.zeros(len(y),int)
    for tr,te in LeaveOneGroupOut().split(XpU,y,grp):
        p[te] = mk_().fit(XpU[tr],y[tr]).predict(XpU[te])
    return round(accuracy_score(y,p),3), round(f1_score(y,p,average="macro"),3)
R["B_logo_regras"] = {k:dict(zip(["acc","f1"],logo(m))) for k,m in mods.items()}

# ================= C) TAREFA INDEPENDENTE REAL: "trimestre seguinte em surto?" (split temporal) =================
U = U.sort_values(["ibge","q"]).reset_index(drop=True)
rec_ = []
for ib,x in U.groupby("ibge"):
    x = x.set_index("q")
    for q in range(1,12):
        rec_.append(dict(ibge=ib,q=q,R=x.loc[q,"R"],F=x.loc[q,"F"],V=x.loc[q,"V"],y=int(x.loc[q+1,"F"]>=FMIN),
                         persist=int(x.loc[q,"F"]>=FMIN),sazonal=int(x.loc[q-3,"F"]>=FMIN) if q>=4 else -1,
                         s1=int((q)%4==0),s2=int((q)%4==1),s3=int((q)%4==2)))   # trimestre-alvo (q+1) -> estação
T = pd.DataFrame(rec_)
split = {"treino":T[T.q<=6],"validacao":T[T.q.isin([7,8])],"teste":T[T.q>=9]}
R["C_n"] = {k:len(v) for k,v in split.items()}; R["C_prev"] = {k:round(float(v.y.mean()),3) for k,v in split.items()}
f_rsv = ["R","F","V"]; f_sea = f_rsv+["s1","s2","s3"]
scl = MinMaxScaler().fit(split["treino"][f_rsv])
def X(df,f): 
    a = df[f_rsv].values; a = scl.transform(df[f_rsv])
    return np.c_[a, df[["s1","s2","s3"]].values] if f is f_sea else a
Y = {k:v.y.values for k,v in split.items()}
res = {}; PRED = {}
def add(name, pv, pt):
    PRED[name] = np.asarray(pt); res[name] = {"validacao":round(float(accuracy_score(Y["validacao"],pv)),3) if pv is not None else None,
                                    "teste":round(float(accuracy_score(Y["teste"],pt)),3),
                                    "acertos_teste":int((Y["teste"]==pt).sum()),"f1_teste":round(float(f1_score(Y["teste"],pt,zero_division=0)),3)}
add("Persistência (surto no trimestre atual)", split["validacao"].persist.values, split["teste"].persist.values)
add("Sazonal ingênuo (mesmo trimestre do ano anterior)", split["validacao"].sazonal.values, split["teste"].sazonal.values)
maj = int(Y["treino"].mean()>=.5); add("Classe majoritária", np.full(len(Y["validacao"]),maj), np.full(len(Y["teste"]),maj))
for nome,f in [("Reg. Logística (R,F,V)",f_rsv),("Reg. Logística (+ estação)",f_sea)]:
    m = LogisticRegression(max_iter=3000).fit(X(split["treino"],f),Y["treino"]); add(nome,m.predict(X(split["validacao"],f)),m.predict(X(split["teste"],f)))
m = DecisionTreeClassifier(max_depth=3,random_state=42).fit(X(split["treino"],f_sea),Y["treino"]); add("Árvore (prof.=3, + estação)",m.predict(X(split["validacao"],f_sea)),m.predict(X(split["teste"],f_sea)))
for nome,f in [("MLP (R,F,V)",f_rsv),("MLP (+ estação)",f_sea)]:
    best = None
    for hs in [(8,),(16,),(32,16)]:
        for al in [1e-4,1e-2]:
            va = np.mean([accuracy_score(Y["validacao"],MLPClassifier(hs,alpha=al,max_iter=3000,random_state=s).fit(X(split["treino"],f),Y["treino"]).predict(X(split["validacao"],f))) for s in range(5)])
            if best is None or va>best[0]: best = (va,hs,al)
    te=[];f1=[];ac=[];allp=[]
    for s in range(10):
        m = MLPClassifier(best[1],alpha=best[2],max_iter=3000,random_state=s).fit(X(split["treino"],f),Y["treino"]); p = m.predict(X(split["teste"],f)); allp.append(p)
        te.append(accuracy_score(Y["teste"],p)); f1.append(f1_score(Y["teste"],p,zero_division=0)); ac.append((Y["teste"]==p).sum())
    PRED[nome] = (np.mean(allp,axis=0)>=.5).astype(int)   # voto majoritário das 10 sementes
    res[nome] = {"validacao":round(float(best[0]),3),"teste":round(float(np.mean(te)),3),"acertos_teste":round(float(np.mean(ac)),1),"f1_teste":round(float(np.mean(f1)),3),"sd":round(float(np.std(te)),3),"hiper":[list(best[1]),best[2]]}
R["C_resultados"] = res
# bootstrap por município (reamostra municípios inteiros) — diferenças de acurácia no teste
rng = np.random.default_rng(0); gte = split["teste"].ibge.values; ug = np.unique(gte); yt = Y["teste"]
idx_by = {g: np.where(gte==g)[0] for g in ug}
def boot_diff(a_, b_, B=4000):
    ca = (PRED[a_]==yt).astype(float); cb = (PRED[b_]==yt).astype(float); d=[]
    for _ in range(B):
        ii = np.concatenate([idx_by[g] for g in rng.choice(ug,len(ug))]); d.append(ca[ii].mean()-cb[ii].mean())
    d = np.array(d); return {"dif":round(float((ca.mean()-cb.mean())),3),"ic95":[round(float(np.percentile(d,2.5)),3),round(float(np.percentile(d,97.5)),3)]}
R["C_boot"] = {"MLP(R,F,V) − majoritária":boot_diff("MLP (R,F,V)","Classe majoritária"),
               "Árvore(+estação) − majoritária":boot_diff("Árvore (prof.=3, + estação)","Classe majoritária"),
               "Árvore(+estação) − MLP(R,F,V)":boot_diff("Árvore (prof.=3, + estação)","MLP (R,F,V)"),
               "MLP(R,F,V) − persistência":boot_diff("MLP (R,F,V)","Persistência (surto no trimestre atual)"),
               "Árvore(+estação) − persistência":boot_diff("Árvore (prof.=3, + estação)","Persistência (surto no trimestre atual)")}


# ================= FIGURAS =================
# H) séries semanais (incidência, log) com semanas de alerta
order = D.groupby("municipio_nome").inc.max().sort_values(ascending=False).index.tolist()
piv = D.pivot(index="municipio_nome",columns="data",values="inc").loc[order]
alert = D.pivot(index="municipio_nome",columns="data",values="nivel").loc[order]>=ALERTA
fig,ax = plt.subplots(figsize=(7.2,5.6))
im = ax.imshow(np.log10(piv.values+1),aspect="auto",cmap="YlOrRd",extent=[0,piv.shape[1],len(order),0])
yy,xx = np.where(alert.values); ax.scatter(xx+.5,yy+.5,s=1.6,c="#1b2a41",marker="s",lw=0)
ax.set_yticks(np.arange(len(order))+.5); ax.set_yticklabels(order,fontsize=5.5)
ax.set_xticks([0,52,104,156]); ax.set_xticklabels(["jan/2023","jan/2024","jan/2025","dez/2025"],fontsize=8); ax.spines[:].set_visible(False)
cb = plt.colorbar(im,ax=ax,pad=.01); cb.set_label("log10(inc. semanal/100 mil + 1)",fontsize=7); cb.ax.tick_params(labelsize=7)
ax.set_title("Incidência semanal de dengue (cor) e semanas em alerta alto (pontos escuros)",fontsize=9)
plt.tight_layout(); plt.savefig(f"{OUT}/figH_series.png",dpi=220); plt.close()
# I) temporal real
lab = list(res.keys()); vals = [res[k]["teste"] for k in lab]
fig,ax = plt.subplots(figsize=(3.6,3.0)); cols=["#b03a2e" if "MLP" in l else "#9aa5b1" for l in lab[::-1]]
b = ax.barh([l.replace(" (","\n(",1) if len(l)>30 else l for l in lab[::-1]],vals[::-1],color=cols); ax.bar_label(b,fmt="%.2f",fontsize=7)
ax.set_xlim(0,1.12); ax.set_xlabel("Acurácia (teste: 2025)"); ax.tick_params(axis="y",labelsize=6)
plt.tight_layout(); plt.savefig(f"{OUT}/figI_temporal_real.png",dpi=220); plt.close()
# J) estrutura (scree + concentração)
fig,ax = plt.subplots(1,2,figsize=(7.2,2.6))
ev_ = pca.explained_variance_ratio_*100; ax[0].bar(["PC1","PC2","PC3"],ev_,color="#34495e")
for i,v in enumerate(ev_): ax[0].text(i,v+2,f"{v:.1f}%",ha="center",fontsize=8)
ax[0].set_ylim(0,110); ax[0].set_ylabel("Variância explicada (%)"); ax[0].set_title("(a) PCA (180 unidades)",fontsize=9)
w=.38; x=np.arange(5); ax[1].bar(x-w/2,cs.pm,w,color="#9aa5b1",label="% das unidades"); ax[1].bar(x+w/2,cs.pv,w,color="#b03a2e",label="% do Valor")
for i,c in enumerate(cs.pv): ax[1].text(i+w/2,c+1,f"{c:.0f}",ha="center",fontsize=7)
ax[1].set_xticks(x); ax[1].set_xticklabels([s.replace(" ","\n") for s in SEG],fontsize=7); ax[1].legend(fontsize=7,frameon=False); ax[1].set_title("(b) Concentração por segmento (regras)",fontsize=9)
plt.tight_layout(); plt.savefig(f"{OUT}/figJ_estrutura_real.png",dpi=220); plt.close()

json.dump(R,open(f"{OUT}/resultados_reais.json","w"),ensure_ascii=False,indent=1,default=lambda o:o.item() if hasattr(o,"item") else str(o))
print(json.dumps({k:R[k] for k in R if k not in ("A_tabela",)},ensure_ascii=False,indent=1,default=lambda o:o.item() if hasattr(o,"item") else str(o)))
