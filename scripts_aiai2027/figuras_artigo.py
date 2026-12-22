# Figuras 2 e 3 do artigo GeoRFM (AIAI 2027).
# Uso: python figuras_artigo.py <csv_2016_2022> <pasta_csvs_2023_2025> <resultados_10anos.json> <saida>
import sys, glob, json
import numpy as np, pandas as pd
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt

OLD, NEWDIR, RES, OUT = sys.argv[1:5]
plt.rcParams.update({"font.size": 8, "font.family": "serif", "axes.spines.top": False, "axes.spines.right": False})

a = pd.read_csv(OLD, dtype={"id": str}); a["ibge"] = a["id"].str[:7]
b = pd.concat([pd.read_csv(f, dtype={"id": str}) for f in sorted(glob.glob(f"{NEWDIR}/*.csv"))], ignore_index=True); b["ibge"] = b["id"].str[:7]
cols = ["data_iniSE", "SE", "casos", "nivel", "pop", "ibge", "municipio_nome"]
D = pd.concat([a[cols], b[cols]], ignore_index=True).drop_duplicates(["ibge", "SE"])
D["data"] = pd.to_datetime(D.data_iniSE); D["inc"] = D.casos / D["pop"] * 1e5
D = D.sort_values(["municipio_nome", "data"])

# ---- Fig. 2: incidência semanal (log) e semanas em alerta alto, 2016-2025 ----
order = D.groupby("municipio_nome").inc.max().sort_values(ascending=False).index.tolist()
piv = D.pivot(index="municipio_nome", columns="data", values="inc").loc[order]
alert = D.pivot(index="municipio_nome", columns="data", values="nivel").loc[order] >= 3
fig, ax = plt.subplots(figsize=(6.6, 5.4))
im = ax.imshow(np.log10(piv.values + 1), aspect="auto", cmap="YlOrRd", interpolation="nearest",
               extent=[0, piv.shape[1], len(order), 0])
yy, xx = np.where(alert.values)
ax.scatter(xx + .5, yy + .5, s=0.5, c="#1b2a41", marker="s", lw=0)
ax.set_yticks(np.arange(len(order)) + .5); ax.set_yticklabels(order, fontsize=5)
dates = piv.columns
ticks = [i for i, d in enumerate(dates) if d.month == 1 and d.day <= 7]
ax.set_xticks(ticks); ax.set_xticklabels([str(dates[i].year) for i in ticks], fontsize=7)
for s in ax.spines.values(): s.set_visible(False)
cb = plt.colorbar(im, ax=ax, pad=.01, fraction=.035); cb.set_label("log10(weekly incidence per 100,000 + 1)", fontsize=6.5); cb.ax.tick_params(labelsize=6)
plt.tight_layout()
plt.savefig(f"{OUT}/fig2_incidence_alerts.pdf"); plt.savefig(f"{OUT}/fig2_incidence_alerts.png", dpi=300); plt.close()

# ---- Fig. 3: AUC por ano de teste ----
R = json.load(open(RES))["B_por_ano"]
years = sorted(R.keys(), key=int)
mods = [("MLP (RFV+est)", "MLP + season", "#b03a2e", "o"), ("Reg. Logística (RFV+est)", "Logistic regression + season", "#1f4e79", "s"),
        ("Gradient Boosting (RFV+est)", "Gradient boosting + season", "#6c8e3d", "^"), ("Random Forest (RFV+est)", "Random Forest + season", "#8e6c3d", "D"),
        ("MLP (RFV)", "MLP, RFV only", "#9aa5b1", "x")]
fig, ax = plt.subplots(figsize=(4.8, 2.7))
for key, lab, c, mk in mods:
    ax.plot([int(y) for y in years], [R[y]["auc"][key] for y in years], marker=mk, ms=3.5, lw=1.1, color=c, label=lab,
            ls="--" if "only" in lab else "-")
ax2 = ax.twinx(); ax2.bar([int(y) for y in years], [R[y]["surtos"] for y in years], width=.5, color="#d9d9d9", zorder=0)
ax2.set_ylabel("Outbreak quarters in test year", fontsize=7); ax2.set_ylim(0, 300); ax2.tick_params(labelsize=6)
ax2.spines["top"].set_visible(False)
ax.set_zorder(ax2.get_zorder() + 1); ax.patch.set_visible(False)
ax.set_ylabel("AUC"); ax.set_xlabel("Test year"); ax.set_ylim(0.55, 0.95); ax.set_xticks([int(y) for y in years])
ax.legend(fontsize=6, frameon=False, loc="lower left", ncol=2)
plt.tight_layout()
plt.savefig(f"{OUT}/fig3_auc_by_year.pdf"); plt.savefig(f"{OUT}/fig3_auc_by_year.png", dpi=300); plt.close()
print("ok")
