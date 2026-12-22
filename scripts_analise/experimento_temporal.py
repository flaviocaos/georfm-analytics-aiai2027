import pandas as pd, numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from sklearn.neural_network import MLPClassifier
from sklearn.preprocessing import MinMaxScaler, LabelEncoder
from sklearn.metrics import accuracy_score, f1_score, confusion_matrix
from sklearn.dummy import DummyClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.tree import DecisionTreeClassifier

np.random.seed(42)
plt.rcParams.update({"font.size": 11, "font.family": "serif"})

agg = pd.read_csv("/home/claude/temporal/dados_temporais_agregado.csv")
niveis = ["sem_casos","controlado","risco_moderado","alto_risco","surto_ativo"]
le = LabelEncoder().fit(niveis)

# ---------- Construir pares (features em t) -> (rótulo verdadeiro em t+1) ----------
def build_pairs(periodos_treino):
    Xs, ys, y_prev = [], [], []
    for m in agg.municipio_id.unique():
        sub = agg[agg.municipio_id == m].set_index("periodo")
        for t in periodos_treino:
            if t in sub.index and (t+1) in sub.index:
                Xs.append([sub.loc[t,"recencia"], sub.loc[t,"frequencia"], sub.loc[t,"valor"]])
                ys.append(sub.loc[t+1, "perfil_verdadeiro"])
                y_prev.append(sub.loc[t, "perfil_verdadeiro"])
    return np.array(Xs, dtype=float), np.array(ys), np.array(y_prev)

X_train, y_train_raw, yprev_train = build_pairs([1,2,3])   # transições 1->2, 2->3, 3->4
X_test,  y_test_raw,  yprev_test  = build_pairs([4])        # transição 4->5 (holdout temporal)

print(f"Treino: {len(X_train)} exemplos (transições período 1→2, 2→3, 3→4)")
print(f"Teste:  {len(X_test)} exemplos (transição período 4→5, holdout temporal genuíno)")

y_train = le.transform(y_train_raw)
y_test = le.transform(y_test_raw)
yprev_test_enc = le.transform(yprev_test)

scaler = MinMaxScaler().fit(X_train)
Xtr = scaler.transform(X_train)
Xte = scaler.transform(X_test)

# ---------- Baseline 1: Persistência (segmento futuro = segmento atual) ----------
acc_persist = accuracy_score(y_test, yprev_test_enc)
f1_persist = f1_score(y_test, yprev_test_enc, average="macro")
print(f"\n[Baseline] Persistência (t+1 = t):        acurácia = {acc_persist:.3f}  |  F1-macro = {f1_persist:.3f}")

# ---------- Baseline 2: classe majoritária do treino ----------
dummy = DummyClassifier(strategy="most_frequent").fit(Xtr, y_train)
acc_dummy = accuracy_score(y_test, dummy.predict(Xte))
print(f"[Baseline] Classe majoritária:              acurácia = {acc_dummy:.3f}")

# ---------- Baseline 3: Regressão Logística ----------
lr = LogisticRegression(max_iter=2000).fit(Xtr, y_train)
acc_lr = accuracy_score(y_test, lr.predict(Xte))
f1_lr = f1_score(y_test, lr.predict(Xte), average="macro")
print(f"[Baseline] Regressão Logística:              acurácia = {acc_lr:.3f}  |  F1-macro = {f1_lr:.3f}")

# ---------- Baseline 4: Árvore de decisão ----------
dt = DecisionTreeClassifier(max_depth=3, random_state=42).fit(Xtr, y_train)
acc_dt = accuracy_score(y_test, dt.predict(Xte))
f1_dt = f1_score(y_test, dt.predict(Xte), average="macro")
print(f"[Baseline] Árvore de Decisão (depth=3):      acurácia = {acc_dt:.3f}  |  F1-macro = {f1_dt:.3f}")

# ---------- MLP (tarefa temporal genuína) ----------
mlp = MLPClassifier(hidden_layer_sizes=(32,16), activation="relu", alpha=0.001,
                     max_iter=3000, random_state=42)
mlp.fit(Xtr, y_train)
pred_mlp = mlp.predict(Xte)
acc_mlp = accuracy_score(y_test, pred_mlp)
f1_mlp = f1_score(y_test, pred_mlp, average="macro")
print(f"\n[MLP] Previsão temporal (32,16):              acurácia = {acc_mlp:.3f}  |  F1-macro = {f1_mlp:.3f}")

print(f"\n>>> MLP supera o baseline de persistência? {'SIM' if acc_mlp > acc_persist else 'NÃO'}")
print(f">>> Diferença: {acc_mlp - acc_persist:+.3f}")

# ---------- MLP com estado atual como feature adicional (teste justo) ----------
# A persistência "trapaceia" ao ter acesso direto ao rótulo atual; um MLP que também
# recebe essa informação (codificada) compete em pé de igualdade.
def build_pairs_with_state(periodos_treino):
    Xs, ys = [], []
    for m in agg.municipio_id.unique():
        sub = agg[agg.municipio_id == m].set_index("periodo")
        for t in periodos_treino:
            if t in sub.index and (t+1) in sub.index:
                estado_atual = le.transform([sub.loc[t,"perfil_verdadeiro"]])[0]
                onehot = [1.0 if i == estado_atual else 0.0 for i in range(5)]
                Xs.append([sub.loc[t,"recencia"], sub.loc[t,"frequencia"], sub.loc[t,"valor"]] + onehot)
                ys.append(sub.loc[t+1, "perfil_verdadeiro"])
    return np.array(Xs, dtype=float), np.array(ys)

Xs_train2, y_train2_raw = build_pairs_with_state([1,2,3])
Xs_test2, y_test2_raw = build_pairs_with_state([4])
y_train2 = le.transform(y_train2_raw)
y_test2 = le.transform(y_test2_raw)

scaler2 = MinMaxScaler().fit(Xs_train2)
Xtr2 = scaler2.transform(Xs_train2)
Xte2 = scaler2.transform(Xs_test2)

mlp2 = MLPClassifier(hidden_layer_sizes=(32,16), activation="relu", alpha=0.001,
                      max_iter=3000, random_state=42)
mlp2.fit(Xtr2, y_train2)
pred_mlp2 = mlp2.predict(Xte2)
acc_mlp2 = accuracy_score(y_test2, pred_mlp2)
f1_mlp2 = f1_score(y_test2, pred_mlp2, average="macro")
print(f"\n[MLP+estado atual] RFM(t) + estado(t) -> estado(t+1):  acurácia = {acc_mlp2:.3f}  |  F1-macro = {f1_mlp2:.3f}")
print(f">>> MLP+estado supera a persistência? {'SIM' if acc_mlp2 > acc_persist else 'NÃO (empate)' if acc_mlp2==acc_persist else 'NÃO'}")
print(f">>> Diferença: {acc_mlp2 - acc_persist:+.3f}")

# ---------- MLP com features de TENDÊNCIA (delta entre períodos t-1 e t) ----------
# Requer t-1, t e t+1 existirem: treino usa t=2,3 (histórico 1,2); teste usa t=4 (histórico 3)
def build_pairs_with_trend(periodos_t, incluir_estado=False):
    Xs, ys = [], []
    for m in agg.municipio_id.unique():
        sub = agg[agg.municipio_id == m].set_index("periodo")
        for t in periodos_t:
            if (t-1) in sub.index and t in sub.index and (t+1) in sub.index:
                r_t, f_t, v_t = sub.loc[t,"recencia"], sub.loc[t,"frequencia"], sub.loc[t,"valor"]
                r_p, f_p, v_p = sub.loc[t-1,"recencia"], sub.loc[t-1,"frequencia"], sub.loc[t-1,"valor"]
                feats = [r_t, f_t, v_t, r_t-r_p, f_t-f_p, v_t-v_p]
                if incluir_estado:
                    estado_atual = le.transform([sub.loc[t,"perfil_verdadeiro"]])[0]
                    feats += [1.0 if i == estado_atual else 0.0 for i in range(5)]
                Xs.append(feats)
                ys.append(sub.loc[t+1, "perfil_verdadeiro"])
    return np.array(Xs, dtype=float), np.array(ys)

for incluir_estado, nome in [(False, "RFM+tendência"), (True, "RFM+tendência+estado")]:
    Xtr_raw, ytr_raw = build_pairs_with_trend([2,3], incluir_estado=incluir_estado)
    Xte_raw, yte_raw = build_pairs_with_trend([4], incluir_estado=incluir_estado)
    ytr_enc = le.transform(ytr_raw)
    yte_enc = le.transform(yte_raw)
    sc = MinMaxScaler().fit(Xtr_raw)
    Xtr_s = sc.transform(Xtr_raw); Xte_s = sc.transform(Xte_raw)
    mlp_t = MLPClassifier(hidden_layer_sizes=(32,16), activation="relu", alpha=0.001,
                           max_iter=3000, random_state=42).fit(Xtr_s, ytr_enc)
    pred_t = mlp_t.predict(Xte_s)
    acc_t = accuracy_score(yte_enc, pred_t)
    f1_t = f1_score(yte_enc, pred_t, average="macro")
    # baseline de persistência recalculado para este subconjunto (t=4 apenas, igual ao anterior)
    print(f"\n[MLP {nome}] (N treino={len(Xtr_raw)}, N teste={len(Xte_raw)}): acurácia = {acc_t:.3f} | F1-macro = {f1_t:.3f}")
    print(f">>> Supera persistência ({acc_persist:.3f})? {'SIM' if acc_t > acc_persist else 'NÃO (empate)' if acc_t==acc_persist else 'NÃO'}  |  Diferença: {acc_t - acc_persist:+.3f}")
    if nome == "RFM+tendência+estado":
        acc_mlp3, f1_mlp3 = acc_t, f1_t

# ---------- Figura comparativa ----------
labels = ["Persistência\n(t+1=t)", "Classe\nmajoritária", "Regressão\nLogística", "Árvore de\nDecisão", "MLP\n(RFM)", "MLP\n(RFM+estado)"]
accs = [acc_persist, acc_dummy, acc_lr, acc_dt, acc_mlp, acc_mlp2]
colors = ["#f59e0b", "#94a3b8", "#7c3aed", "#22d3ee", "#ef4444", "#10b981"]

fig, ax = plt.subplots(figsize=(8.5, 4.4))
bars = ax.bar(labels, accs, color=colors)
ax.axhline(acc_persist, color="#f59e0b", linestyle="--", linewidth=1, alpha=0.7, label="Linha de base (persistência)")
ax.set_ylabel("Acurácia (holdout temporal: período 4→5)")
ax.set_title("Previsão do Próximo Período: MLP vs. Baselines\n(tarefa temporal genuína, não circular)")
ax.set_ylim(0, 1.0)
ax.bar_label(bars, fmt="%.3f", fontsize=9)
ax.legend(fontsize=9)
plt.tight_layout()
plt.savefig("/home/claude/temporal/fig_previsao_temporal.png", dpi=200)
plt.close()

# ---------- Matriz de confusão do MLP ----------
cm = confusion_matrix(y_test, pred_mlp, labels=range(5))
fig, ax = plt.subplots(figsize=(4.8,4.2))
im = ax.imshow(cm, cmap="Purples")
ax.set_xticks(range(5)); ax.set_xticklabels(niveis, rotation=45, ha="right", fontsize=8)
ax.set_yticks(range(5)); ax.set_yticklabels(niveis, fontsize=8)
ax.set_xlabel("Predito"); ax.set_ylabel("Verdadeiro (período 5)")
ax.set_title("Matriz de Confusão — MLP\n(holdout temporal)")
for i in range(5):
    for j in range(5):
        ax.text(j, i, cm[i,j], ha="center", va="center", color="white" if cm[i,j]>cm.max()/2 else "black", fontsize=9)
plt.tight_layout()
plt.savefig("/home/claude/temporal/fig_confusao_mlp.png", dpi=200)
plt.close()

print("\nFiguras salvas.")
