"""Lecture d'un A/B test réel : publicité (« ad ») contre annonce d'intérêt général (« psa », le groupe témoin).

Données : Kaggle « Marketing A/B Testing » (faviovaz/marketing-ab-testing, licence CC0), 588 101 utilisateurs.
Télécharger : kaggle datasets download -p data/brut --unzip faviovaz/marketing-ab-testing
Sortie : resultats/ab_*.csv et les chiffres repris dans NOTE_CRO.md.
Lancer : python abtest/lire_ab.py
"""
import math
import pathlib
import sys

import pandas as pd
from statsmodels.stats.power import NormalIndPower
from statsmodels.stats.proportion import confint_proportions_2indep, proportion_confint, proportions_ztest, proportion_effectsize

ICI = pathlib.Path(__file__).resolve().parents[1]
SORTIE = ICI / "resultats"


def charger(chemin=ICI / "data" / "brut" / "marketing_AB.csv"):
    df = pd.read_csv(chemin, index_col=0)
    df.columns = ["user_id", "groupe", "converti", "nb_pubs", "jour_max", "heure_max"]
    return df


def comparer(df, alpha=0.05):
    """Test bilatéral de deux proportions : traitement (ad) contre témoin (psa)."""
    g = df.groupby("groupe")["converti"].agg(["sum", "count"])
    x_t, n_t = int(g.loc["ad", "sum"]), int(g.loc["ad", "count"])
    x_c, n_c = int(g.loc["psa", "sum"]), int(g.loc["psa", "count"])
    p_t, p_c = x_t / n_t, x_c / n_c
    z, p = proportions_ztest([x_t, x_c], [n_t, n_c])
    bas, haut = confint_proportions_2indep(x_t, n_t, x_c, n_c, method="wald", alpha=alpha)
    return {"n_ad": n_t, "n_psa": n_c, "conv_ad": p_t, "conv_psa": p_c, "ecart_points": p_t - p_c,
            "ic_bas": bas, "ic_haut": haut, "hausse_relative": p_t / p_c - 1, "z": z, "p_value": p,
            "significatif": p < alpha}


def effet_minimal(n_t, n_c, p_c, alpha=0.05, puissance=0.8):
    """Plus petit écart absolu détectable avec 80 % de puissance, pour ces effectifs (approximation normale)."""
    za, zb = 1.959964, 0.841621
    return (za + zb) * math.sqrt(p_c * (1 - p_c) * (1 / n_t + 1 / n_c))


def taille_par_groupe(p_c, hausse_relative, alpha=0.05, puissance=0.8):
    """Utilisateurs nécessaires par groupe (répartition 50/50) pour détecter une hausse relative donnée."""
    h = proportion_effectsize(p_c * (1 + hausse_relative), p_c)
    return math.ceil(NormalIndPower().solve_power(effect_size=h, alpha=alpha, power=puissance, ratio=1))


def par_segment(df, col):
    lignes = []
    for v, d in df.groupby(col):
        if d["groupe"].nunique() == 2 and (d["groupe"] == "psa").sum() >= 100:
            r = comparer(d); r[col] = v; lignes.append(r)
    return pd.DataFrame(lignes)


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    df = charger()
    SORTIE.mkdir(exist_ok=True)
    doublons = int(df["user_id"].duplicated().sum())
    r = comparer(df)
    mde = effet_minimal(r["n_ad"], r["n_psa"], r["conv_psa"])
    r |= {"part_ad": r["n_ad"] / (r["n_ad"] + r["n_psa"]), "doublons_user_id": doublons, "effet_minimal_points": mde,
          "n_5050_pour_mde_identique": taille_par_groupe(r["conv_psa"], mde / r["conv_psa"]),
          "n_5050_pour_hausse_10pct": taille_par_groupe(r["conv_psa"], 0.10)}
    pd.DataFrame([r]).to_csv(SORTIE / "ab_resultat.csv", index=False)

    jours = par_segment(df, "jour_max")
    # 7 tests au lieu d'un : correction de Bonferroni avant de parler d'un « meilleur jour »
    jours["p_value_bonferroni"] = (jours["p_value"] * len(jours)).clip(upper=1)
    jours.to_csv(SORTIE / "ab_par_jour.csv", index=False)

    # nb_pubs est mesuré APRÈS l'affectation : c'est une conséquence du test, pas un segment comparable
    df["tranche_pubs"] = pd.cut(df["nb_pubs"], [0, 10, 30, 100, 10_000], labels=["1-10", "11-30", "31-100", "> 100"])
    dose = df.groupby(["tranche_pubs", "groupe"], observed=True)["converti"].agg(["mean", "count"]).reset_index()
    dose.to_csv(SORTIE / "ab_par_exposition.csv", index=False)

    ic_c = proportion_confint(round(r["conv_psa"] * r["n_psa"]), r["n_psa"], method="wilson")
    print(f"ad {r['n_ad']:,} ({r['part_ad']:.1%}) · psa {r['n_psa']:,} · doublons {doublons}".replace(",", " "))
    print(f"Conversion ad {r['conv_ad']:.3%} · psa {r['conv_psa']:.3%} (IC 95 % {ic_c[0]:.3%} à {ic_c[1]:.3%})")
    print(f"Écart {r['ecart_points'] * 100:+.3f} pt (IC 95 % {r['ic_bas'] * 100:+.3f} à {r['ic_haut'] * 100:+.3f}) · "
          f"hausse relative {r['hausse_relative']:+.1%} · z {r['z']:.2f} · p {r['p_value']:.2e}")
    print(f"Effet minimal détectable (80 %) : {mde * 100:.3f} pt · même puissance en 50/50 : "
          f"{r['n_5050_pour_mde_identique']:,} par groupe · pour +10 % : {r['n_5050_pour_hausse_10pct']:,}".replace(",", " "))
    print(jours[["jour_max", "conv_ad", "conv_psa", "hausse_relative", "p_value_bonferroni"]].to_string(index=False))
    print(dose.to_string(index=False))


if __name__ == "__main__":
    main()
