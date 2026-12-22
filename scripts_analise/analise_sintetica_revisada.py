# Análises adicionais para responder aos comentários do professor sobre a Entrega 4.
# Replica fielmente a lógica de segmentação da plataforma (regras de pontuação RFM em App.jsx)
import sys, json
import numpy as np, pandas as pd
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
from datetime import datetime
from sklearn.cluster import KMeans
from sklearn.decomposition import PCA
from sklearn.preprocessing import MinMaxScaler
from sklearn.metrics import (adjusted_rand_score as ARI, normalized_mutual_info_score as NMI,
                             silhouette_score, silhouette_samples, accuracy_score, f1_score)
from sklearn.model_selection import LeaveOneOut
from sklearn.neighbors import KNeighborsClassifier
from sklearn.tree import DecisionTreeClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.neural_network import MLPClassifier
from sklearn.dummy import DummyClassifier
from scipy.stats import spearmanr

DATA, TEMP, GEN, OUT = sys.argv[1:5]
plt.rcParams.update({"font.size": 10, "font.family": "serif", "axes.spines.top": False, "axes.spines.right": False})
R = {}
SEG = ["Surto Ativo","Alto Risco","Risco Moderado","Controlado","Sem Casos"]

# ---------- dados ----------
df = pd.read_csv(DATA, parse_dates=["data_notificacao"])
now = pd.Timestamp(datetime.now())
a = df.groupby("municipio_id").agg(ultima=("data_notificacao","max"), freq=("data_notificacao","count"),
                                   valor=("casos","sum")).reset_index().sort_values("municipio_id").reset_index(drop=True)
a["rec"] = (now - a.ultima).dt.days
a["rec_rel"] = (df.data_notificacao.max() - a.ultima).dt.days  # relativa à notificação mais recente (só para exibição)
# rótulo do gerador sintético (reconstruído com a mesma semente)
ns = {}; src = open(GEN).read(); exec(src[:src.index("hoje =")], ns)
perfil = dict(zip(ns["municipios"].keys(), ns["perfil"]))
a["gerador"] = a.municipio_id.map(perfil)

# ---------- 1) segmentação por regras (idêntica ao App.jsx: buildClients) ----------
def mm(v): v = np.asarray(v, float); return np.full(len(v), .5) if v.max()==v.min() else (v-v.min())/(v.max()-v.min())
rn = mm(1 - mm(a.rec)); fn = mm(a.freq); mn = mm(a.valor)
sc = lambda v: np.where(v>=.75,5,np.where(v>=.5,4,np.where(v>=.35,3,np.where(v>=.2,2,1))))
rs, fs, ms = sc(rn), sc(fn), sc(mn)
score = (rs+fs+ms)/3
a["regra"] = np.where(score>=4.2,0,np.where(score>=3.4,1,np.where(score>=2.5,2,np.where(score>=1.8,3,4))))
R["regra_counts"] = np.bincount(a.regra, minlength=5).tolist()
Xp = np.c_[rn, fn, mn]           # entradas do K-Means/MLP da plataforma

# ---------- 2) K-Means nativo da plataforma (centróides iniciais = 5 primeiros; 50 iterações) ----------
c = Xp[:5].copy()
for _ in range(50):
    asg = ((Xp[:,None,:]-c[None])**2).sum(2).argmin(1)
    c = np.array([Xp[asg==i].mean(0) if (asg==i).any() else c[i] for i in range(5)])
a["km_plat"] = asg
# K-Means sklearn (k-means++), usado na análise independente
Xs = MinMaxScaler().fit_transform(a[["rec","freq","valor"]])
km = KMeans(5, random_state=42, n_init=10).fit(Xs); a["km"] = km.labels_
R["km_counts"] = np.bincount(a.km).tolist(); R["kmplat_counts"] = np.bincount(a.km_plat).tolist()

# ---------- 3) concordância entre rótulos ----------
pairs = {"regras×KMeans(sklearn)":("regra","km"), "regras×KMeans(plataforma)":("regra","km_plat"),
         "KMeans(sklearn)×KMeans(plataforma)":("km","km_plat"), "regras×gerador":("regra","gerador"),
         "KMeans(sklearn)×gerador":("km","gerador")}
R["concord"] = {k:{"ARI":round(ARI(a[x],a[y]),3),"NMI":round(NMI(a[x],a[y]),3)} for k,(x,y) in pairs.items()}
R["tab_regra_km"] = pd.crosstab(a.regra, a.km).values.tolist()
# K-Means só com Valor (1-D) vs K-Means 3-D -> a segmentação é essencialmente intensidade?
km1 = KMeans(5, random_state=42, n_init=10).fit(np.log1p(a[["valor"]])).labels_
km1r = KMeans(5, random_state=42, n_init=10).fit(a[["valor"]]).labels_
R["intensidade"] = {"ARI_KM3D_vs_KM_valor_bruto":round(ARI(a.km,km1r),3), "ARI_KM3D_vs_KM_log_valor":round(ARI(a.km,km1),3),
    "ARI_regras_vs_KM_valor":round(ARI(a.regra,km1r),3),
    "spearman_valor_vs_regra":round(spearmanr(a.valor,-a.regra)[0],3),
    "spearman_valor_vs_freq":round(spearmanr(a.valor,a.freq)[0],3),
    "spearman_valor_vs_rec":round(spearmanr(a.valor,a.rec)[0],3)}
R["corr_pearson"] = a[["rec","freq","valor"]].corr().round(3).values.tolist()
R["corr_spearman"] = a[["rec","freq","valor"]].corr(method="spearman").round(3).values.tolist()

# ---------- 4) PCA: dimensionalidade efetiva ----------
pca = PCA(3).fit(Xs); ev = pca.explained_variance_ratio_
R["pca_var"] = ev.round(4).tolist(); R["pca_loadings"] = pca.components_.round(3).tolist()
km2d = KMeans(5, random_state=42, n_init=10).fit(pca.transform(Xs)[:,:2]).labels_
R["ARI_KM2PC_vs_KM3D"] = round(ARI(km2d, a.km),3)
R["ARI_KM_PC1only_vs_KM3D"] = round(ARI(KMeans(5,random_state=42,n_init=10).fit(pca.transform(Xs)[:,:1]).labels_, a.km),3)

# ---------- 5) concentração de casos ----------
tot = a.valor.sum()
def conc(lab, nome):
    g = a.groupby(lab).agg(n=("valor","size"), casos=("valor","sum"), vmed=("valor","mean")).reset_index()
    g["pct_mun"] = 100*g.n/len(a); g["pct_casos"] = 100*g.casos/tot
    return g
cr, ck = conc("regra","regra"), conc("km","km")
R["conc_regra"] = cr.round(2).to_dict("records"); R["conc_km"] = ck.round(2).to_dict("records")
srt = a.valor.sort_values(ascending=False).values; cum = np.cumsum(srt)/tot
R["top15_pct_casos"] = round(100*cum[14],1); R["top15_n"] = 15
R["top_regra_surto_alto_pct_casos"] = round(100*a[a.regra<=1].valor.sum()/tot,1)
R["n_surto_alto"] = int((a.regra<=1).sum())
gini = lambda x: (2*np.sum((np.arange(1,len(x)+1))*np.sort(x))/(len(x)*np.sum(x)) - (len(x)+1)/len(x))
R["gini_valor"] = round(gini(a.valor.values),3)

# ---------- 6) silhueta por cluster, k=4 vs k=5, e município de fronteira ----------
a["sil5"] = silhouette_samples(Xs, a.km)
R["sil_cluster5"] = a.groupby("km").sil5.mean().round(3).to_dict()
k4 = KMeans(4, random_state=42, n_init=10).fit(Xs); a["km4"]=k4.labels_; a["sil4"]=silhouette_samples(Xs,k4.labels_)
R["sil_k4"] = round(silhouette_score(Xs,k4.labels_),3); R["sil_k5"] = round(silhouette_score(Xs,a.km),3)
R["sil_cluster4"] = a.groupby("km4").sil4.mean().round(3).to_dict()
# cluster de menor silhueta
c3 = a.groupby("km").sil5.mean().idxmin(); R["cluster_min_sil"] = int(c3)
R["c3_frac_sil_lt_025"] = round(float((a[a.km==c3].sil5<0.25).mean()),2)
cent = pd.DataFrame(km.cluster_centers_)
d = ((cent.values[c3]-cent.values)**2).sum(1)**.5; d[c3]=np.inf; R["c3_vizinho"] = int(d.argmin())
R["c3_vs_k4"] = pd.crosstab(a.km, a.km4).values.tolist()
R["ARI_k5_vs_gerador"]=round(ARI(a.km,a.gerador),3); R["ARI_k4_vs_gerador"]=round(ARI(a.km4,a.gerador),3)
# perfis do gerador dentro do cluster 3
R["gerador_em_c3"] = a[a.km==c3].gerador.value_counts().to_dict()
R["sil_gap_c3"] = None

# ---------- 7) MLP e baselines sobre rótulos da PLATAFORMA (regras): LOOCV ----------
y = a.regra.values
def loo(model):
    p=[]
    for tr,te in LeaveOneOut().split(Xp):
        m = model.__class__(**model.get_params()); m.fit(Xp[tr],y[tr]); p.append(m.predict(Xp[te])[0])
    return accuracy_score(y,p), f1_score(y,p,average="macro")
models = {"Dummy (majoritária)":DummyClassifier(strategy="most_frequent"),
          "Reg. Logística":LogisticRegression(max_iter=2000),
          "Árvore (prof.=3)":DecisionTreeClassifier(max_depth=3,random_state=42),
          "Árvore (prof.=5)":DecisionTreeClassifier(max_depth=5,random_state=42),
          "k-NN (k=3)":KNeighborsClassifier(3),
          "MLP (32,16)":MLPClassifier((32,16),max_iter=2000,random_state=42)}
R["loocv_regras"] = {k:dict(zip(["acc","f1"],np.round(loo(m),3))) for k,m in models.items()}
# MLP com 10 sementes (não-determinismo)
accs=[]
for s in range(10):
    p=[]
    for tr,te in LeaveOneOut().split(Xp):
        m=MLPClassifier((32,16),max_iter=2000,random_state=s).fit(Xp[tr],y[tr]); p.append(m.predict(Xp[te])[0])
    accs.append(accuracy_score(y,p))
R["mlp_loocv_10seeds"] = {"mean":round(float(np.mean(accs)),3),"sd":round(float(np.std(accs)),3),"min":round(min(accs),3),"max":round(max(accs),3)}
# fronteira: o MLP herda a regra? casos de teste manual: score por regra explícita
def regra_manual(rec,freq,val):
    r=1-(rec-a.rec.min())/(a.rec.max()-a.rec.min()); f=(freq-a.freq.min())/(a.freq.max()-a.freq.min()); m=(val-a.valor.min())/(a.valor.max()-a.valor.min())
    s=(sc(np.array([r]))[0]+sc(np.array([f]))[0]+sc(np.array([m]))[0])/3
    return SEG[0 if s>=4.2 else 1 if s>=3.4 else 2 if s>=2.5 else 3 if s>=1.8 else 4], round(float(s),2)
R["regra_nos_testes"] = {n:regra_manual(*t) for n,t in {"obvio":(2,22,6000),"fronteira":(60,5,100),"sem_atividade":(300,1,3),"rec2_f6_v300":(2,6,300)}.items()}

# ---------- 8) tarefa independente: prever surto/alto risco no PRÓXIMO período, com split temporal ----------
t = pd.read_csv(TEMP)
alto = {"alto_risco","surto_ativo"}
rows=[]
for m,g in t.groupby("municipio_id"):
    g=g.set_index("periodo")
    for p in range(1,5):
        rows.append(dict(m=m,p=p,r=g.loc[p,"recencia"],f=g.loc[p,"frequencia"],v=g.loc[p,"valor"],
                         y=int(g.loc[p+1,"perfil_verdadeiro"] in alto), atual=int(g.loc[p,"perfil_verdadeiro"] in alto),
                         rp=g.loc[p-1,"recencia"] if p>1 else np.nan, fp=g.loc[p-1,"frequencia"] if p>1 else np.nan, vp=g.loc[p-1,"valor"] if p>1 else np.nan))
T=pd.DataFrame(rows)
split = {"treino":T[T.p<=2], "validacao":T[T.p==3], "teste":T[T.p==4]}
feat=["r","f","v"]
sc_t=MinMaxScaler().fit(split["treino"][feat])
X={k:sc_t.transform(v[feat]) for k,v in split.items()}; Y={k:v.y.values for k,v in split.items()}
R["temporal_n"]={k:len(v) for k,v in split.items()}; R["temporal_prev"]={k:round(float(Y[k].mean()),3) for k in Y}
res={}
res["Persistência (estado atual)"]={s:accuracy_score(Y[s],split[s].atual) for s in ["validacao","teste"]}
res["Classe majoritária"]={s:accuracy_score(Y[s],np.full(len(Y[s]),int(Y["treino"].mean()>=.5))) for s in ["validacao","teste"]}
for nome,mod in {"Reg. Logística":LogisticRegression(max_iter=2000),"Árvore (prof.=3)":DecisionTreeClassifier(max_depth=3,random_state=42)}.items():
    mod.fit(X["treino"],Y["treino"]); res[nome]={s:accuracy_score(Y[s],mod.predict(X[s])) for s in ["validacao","teste"]}
# MLP: seleção de hiperparâmetro na validação, 10 sementes
best=None
for hs in [(8,),(16,),(32,16)]:
    for al in [1e-4,1e-2]:
        va=np.mean([accuracy_score(Y["validacao"],MLPClassifier(hs,alpha=al,max_iter=2000,random_state=s).fit(X["treino"],Y["treino"]).predict(X["validacao"])) for s in range(5)])
        if best is None or va>best[0]: best=(va,hs,al)
R["mlp_escolha_val"]={"hidden":best[1],"alpha":best[2],"acc_val":round(float(best[0]),3)}
te=[];f1s=[]
for s in range(10):
    m=MLPClassifier(best[1],alpha=best[2],max_iter=2000,random_state=s).fit(X["treino"],Y["treino"])
    te.append(accuracy_score(Y["teste"],m.predict(X["teste"]))); f1s.append(f1_score(Y["teste"],m.predict(X["teste"])))
res["MLP (10 sementes)"]={"validacao":round(float(best[0]),3),"teste":float(np.mean(te))}
R["mlp_teste_sd"]=round(float(np.std(te)),3)
R["temporal"]={k:{s:round(float(x),3) for s,x in v.items()} for k,v in res.items()}
R["temporal_f1_persist_teste"]=round(f1_score(Y["teste"],split["teste"].atual),3)
R["temporal_f1_mlp_teste"]=round(float(np.mean(f1s)),3)

# ================= FIGURAS =================
cols5 = ["#c0392b","#e67e22","#f1c40f","#27ae60","#7f8c8d"]
# Fig A: concentração de casos
fig,ax=plt.subplots(1,2,figsize=(7.2,2.9),gridspec_kw={"width_ratios":[1.15,1]})
w=.38; x=np.arange(5)
ax[0].bar(x-w/2,cr.pct_mun,w,label="% dos municípios",color="#9aa5b1"); ax[0].bar(x+w/2,cr.pct_casos,w,label="% dos casos",color="#b03a2e")
for i,(m_,c_) in enumerate(zip(cr.pct_mun,cr.pct_casos)): ax[0].text(i+w/2,c_+1,f"{c_:.0f}",ha="center",fontsize=7)
ax[0].set_xticks(x); ax[0].set_xticklabels([s.replace(" ","\n") for s in SEG],fontsize=7); ax[0].set_ylabel("%"); ax[0].legend(fontsize=7,frameon=False)
ax[0].set_title("(a) Segmentos da plataforma (regras)",fontsize=9)
xs_=np.arange(0,len(srt)+1)/len(srt)*100; ys_=np.r_[0,cum]*100
ax[1].plot(xs_,ys_,color="#b03a2e",lw=2); ax[1].plot([0,100],[0,100],"--",color="#9aa5b1",lw=1)
ax[1].axvline(100*15/45,color="#555",ls=":",lw=1); ax[1].plot([100*15/45],[R["top15_pct_casos"]],"o",color="#b03a2e")
ax[1].annotate(f"15 municípios (33%)\n= {R['top15_pct_casos']:.0f}% dos casos",xy=(100*15/45,R["top15_pct_casos"]),xytext=(45,40),fontsize=7,arrowprops=dict(arrowstyle="->",lw=.7))
ax[1].set_xlabel("% de municípios (maior → menor Valor)"); ax[1].set_ylabel("% acumulado dos casos"); ax[1].set_title("(b) Curva de concentração",fontsize=9)
plt.tight_layout(); plt.savefig(f"{OUT}/figA_concentracao.png",dpi=220); plt.close()

# Fig B: PCA scree + correlação + loadings
fig,ax=plt.subplots(1,3,figsize=(7.2,2.5),gridspec_kw={"width_ratios":[1,1,1.05]})
ax[0].bar(["PC1","PC2","PC3"],ev*100,color="#34495e"); ax[0].plot(range(3),np.cumsum(ev)*100,"o-",color="#b03a2e")
for i,v in enumerate(ev*100): ax[0].text(i,max(v/2,3) if v>10 else v+6,f"{v:.1f}%",ha="center",fontsize=7,color="white" if v>10 else "k")
ax[0].set_ylim(0,110); ax[0].set_ylabel("Variância explicada (%)"); ax[0].set_title("(a) Scree",fontsize=9)
im=ax[1].imshow(np.array(R["corr_spearman"]),cmap="RdBu_r",vmin=-1,vmax=1); ax[1].set_xticks(range(3)); ax[1].set_xticklabels(["R","F","V"]); ax[1].set_yticks(range(3)); ax[1].set_yticklabels(["R","F","V"])
for i in range(3):
    for j in range(3): ax[1].text(j,i,f"{R['corr_spearman'][i][j]:.2f}",ha="center",va="center",fontsize=8,color="white")
ax[1].set_title("(b) Correlação (Spearman)",fontsize=9); ax[1].spines[:].set_visible(False)
L=np.array(R["pca_loadings"]); xx=np.arange(3); ww=.26
for k,(lab,cc) in enumerate(zip(["R","F","V"],["#2980b9","#27ae60","#c0392b"])): ax[2].bar(xx+(k-1)*ww,L[:,k],ww,label=lab,color=cc)
ax[2].axhline(0,color="k",lw=.6); ax[2].set_xticks(xx); ax[2].set_xticklabels(["PC1","PC2","PC3"]); ax[2].legend(fontsize=7,frameon=False,ncol=3,loc="lower right"); ax[2].set_title("(c) Pesos das variáveis",fontsize=9)
plt.tight_layout(); plt.savefig(f"{OUT}/figB_pca.png",dpi=220); plt.close()

# Fig C: continuum de intensidade (strip, log) colorido por cluster K-Means
order=a.groupby("km").valor.mean().sort_values().index.tolist(); rank={c:i for i,c in enumerate(order)}
a["km_rank"]=a.km.map(rank)
fig,ax=plt.subplots(figsize=(7.2,2.4))
srt_df=a.sort_values("valor").reset_index(drop=True)
cc=["#7f8c8d","#27ae60","#f1c40f","#e67e22","#c0392b"]
ax.scatter(srt_df.index,np.log10(srt_df.valor+1),c=[cc[i] for i in srt_df.km_rank],s=34,edgecolor="k",lw=.4)
ax.set_xlabel("Municípios ordenados por Valor (casos)"); ax.set_ylabel("log10(Valor + 1)")
from matplotlib.lines import Line2D
nomes=["C%d"%c for c in order]
ax.legend([Line2D([],[],marker="o",ls="",color=cc[i],mec="k") for i in range(5)],[f"{nomes[i]} (n={int((a.km_rank==i).sum())})" for i in range(5)],fontsize=7,frameon=False,ncol=5,loc="upper left")
ax.set_ylim(0,4.6)
plt.tight_layout(); plt.savefig(f"{OUT}/figC_continuo.png",dpi=220); plt.close()
R["ordem_clusters_por_valor"]=[int(c) for c in order]

# Fig D: silhueta (plot) k=5
fig,ax=plt.subplots(figsize=(3.4,2.9)); yl=5
for i in order:
    v=np.sort(a[a.km==i].sil5.values); ax.fill_betweenx(np.arange(yl,yl+len(v)),0,v,color=cc[rank[i]],alpha=.9); ax.text(-.04,yl+len(v)/2,f"C{i}",ha="right",va="center",fontsize=7); yl+=len(v)+4
ax.axvline(R["sil_k5"],color="#b03a2e",ls="--",lw=1); ax.set_xlim(-.2,1); ax.set_yticks([]); ax.set_xlabel("Silhueta"); ax.set_title(f"k=5 (média {R['sil_k5']:.3f})",fontsize=9)
plt.tight_layout(); plt.savefig(f"{OUT}/figD_silhueta.png",dpi=220); plt.close()

# Fig E: elbow + silhueta k=2..8
ks=range(2,9); inn=[];sl=[];db=[]
from sklearn.metrics import davies_bouldin_score
for k in ks:
    m=KMeans(k,random_state=42,n_init=10).fit(Xs); inn.append(m.inertia_); sl.append(silhouette_score(Xs,m.labels_)); db.append(davies_bouldin_score(Xs,m.labels_))
R["metricas_k"]={k:{"inercia":round(i,2),"sil":round(s,3),"db":round(d,3)} for k,i,s,d in zip(ks,inn,sl,db)}
fig,ax=plt.subplots(1,2,figsize=(7.2,2.5))
ax[0].plot(list(ks),inn,"o-",color="#34495e"); ax[0].axvline(5,color="#e67e22",ls="--"); ax[0].set_xlabel("k"); ax[0].set_ylabel("Inércia (WCSS)"); ax[0].set_title("(a) Cotovelo",fontsize=9)
ax[1].plot(list(ks),sl,"o-",color="#16a085"); ax[1].axvline(5,color="#e67e22",ls="--"); ax[1].set_xlabel("k"); ax[1].set_ylabel("Silhueta"); ax[1].set_title("(b) Silhueta",fontsize=9)
plt.tight_layout(); plt.savefig(f"{OUT}/figE_elbow_sil.png",dpi=220); plt.close()

# Fig F: temporal
lab=list(res.keys()); vals=[res[k]["teste"] for k in lab]
fig,ax=plt.subplots(figsize=(3.5,2.7)); b=ax.barh(lab[::-1],vals[::-1],color=["#b03a2e" if "MLP" in l else "#9aa5b1" for l in lab[::-1]])
ax.bar_label(b,fmt="%.3f",fontsize=7); ax.set_xlim(0,1.08); ax.set_xlabel("Acurácia (teste 4→5)"); ax.tick_params(axis="y",labelsize=7)
plt.tight_layout(); plt.savefig(f"{OUT}/figF_temporal.png",dpi=220); plt.close()

json.dump(R,open(f"{OUT}/resultados.json","w"),ensure_ascii=False,indent=1,default=lambda o:o.item() if hasattr(o,"item") else str(o))
print(json.dumps(R,ensure_ascii=False,indent=1,default=lambda o:o.item() if hasattr(o,"item") else str(o)))

# Fig G: box-plots por cluster (ordenados por Valor), Valor em escala log — sem distorção
fig,ax=plt.subplots(1,3,figsize=(7.2,2.4))
for k,(col,lab) in enumerate([("rec_rel","Recência (dias)"),("freq","Frequência (nº not.)"),("valor","Valor (casos, log)")]):
    data=[a[a.km==c][col].values for c in order]
    bp=ax[k].boxplot(data,patch_artist=True,widths=.6,medianprops=dict(color="k"))
    for p,c_ in zip(bp["boxes"],cc): p.set_facecolor(c_); p.set_alpha(.85)
    ax[k].set_xticklabels([f"C{c}" for c in order],fontsize=8); ax[k].set_title(lab,fontsize=9)
    if col=="valor": ax[k].set_yscale("symlog",linthresh=10)
plt.tight_layout(); plt.savefig(f"{OUT}/figG_boxplots.png",dpi=220); plt.close()
