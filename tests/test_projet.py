"""Tests sans les données réelles (qui ne sont pas dans le dépôt) : petits cas calculés à la main.
Lancer : python -m pytest tests -q
"""
import json
import re
import math
import pathlib
import subprocess
import sys

import pandas as pd
import pytest

RACINE = pathlib.Path(__file__).resolve().parents[1]
sys.path[:0] = [str(RACINE / "abtest"), str(RACINE / "tracking")]

from lire_ab import comparer, effet_minimal, taille_par_groupe  # noqa: E402
from recette import mesurer  # noqa: E402


# --------------------------------------------------------------------------- A/B test
def groupe(nom, n, convertis):
    return pd.DataFrame({"groupe": [nom] * n, "converti": [True] * convertis + [False] * (n - convertis)})


def test_comparer_cas_a_la_main():
    df = pd.concat([groupe("ad", 1000, 60), groupe("psa", 1000, 40)])
    r = comparer(df)
    assert r["conv_ad"] == pytest.approx(0.06) and r["conv_psa"] == pytest.approx(0.04)
    # z calculé à la main avec la proportion commune p = 0,05
    z = 0.02 / math.sqrt(0.05 * 0.95 * (2 / 1000))
    assert r["z"] == pytest.approx(z, rel=1e-9)
    assert r["p_value"] == pytest.approx(math.erfc(z / math.sqrt(2)), rel=1e-6)
    # IC de Wald de l'écart, sans proportion commune
    demi = 1.959964 * math.sqrt(0.06 * 0.94 / 1000 + 0.04 * 0.96 / 1000)
    assert r["ic_bas"] == pytest.approx(0.02 - demi, abs=1e-5) and r["ic_haut"] == pytest.approx(0.02 + demi, abs=1e-5)
    assert r["hausse_relative"] == pytest.approx(0.5)


def test_pas_d_effet_non_significatif():
    r = comparer(pd.concat([groupe("ad", 500, 25), groupe("psa", 500, 25)]))
    assert r["ecart_points"] == 0 and not r["significatif"]


def test_puissance_coherente():
    # un groupe déséquilibré détecte moins bien qu'un 50/50 de même total
    assert effet_minimal(9600, 400, 0.02) > effet_minimal(5000, 5000, 0.02)
    # plus l'effet cherché est petit, plus il faut de monde (environ 1 / effet²)
    n10, n5 = taille_par_groupe(0.05, 0.10), taille_par_groupe(0.05, 0.05)
    assert 3.5 < n5 / n10 < 4.5
    # ordre de grandeur des tables classiques : 5 % -> 5,5 %, 80 %, alpha 5 % ≈ 31 000 par groupe
    assert 30_000 < n10 < 32_500


# --------------------------------------------------------------------------- recette du tracking
@pytest.fixture
def export(tmp_path):
    """2 sessions : la première achète deux fois la même commande (doublon), la seconde n'achète pas."""
    s = pd.DataFrame({
        "user_pseudo_id": ["u1", "u2"], "session_id": [1, 2], "pages_vues": [3, 0], "session_start": [1, 1],
        "view_item": [1, 0], "add_to_cart": [1, 0], "begin_checkout": [1, 0], "add_shipping_info": [1, 0],
        "add_payment_info": [1, 0], "purchase": [2, 0], "ca": [50.0, 0.0]})
    a = pd.DataFrame({"user_pseudo_id": ["u1"], "session_id": [1], "transaction_id": ["T1"], "ca_article": [50.0]})
    e = pd.DataFrame({
        "jour": ["2020-12-01"] * 4,
        "event_name": ["page_view", "view_item", "begin_checkout", "purchase"], "nb": [3, 1, 1, 2],
        "sans_session_id": [0, 0, 0, 0], "sans_page": [0, 0, 0, 0], "achat_sans_transaction": [0, 0, 0, 1],
        "achat_sans_ca": [0, 0, 0, 0], "ecommerce_sans_article": [0, 1, 0, 0]})
    for nom, df in [("sessions", s), ("achats_articles", a), ("evenements_jour", e)]:
        df.to_parquet(tmp_path / f"{nom}.parquet", index=False)
    return {l["id"]: l for l in mesurer(dossier=tmp_path.as_posix())}


def test_recette_detecte_les_defauts(export):
    assert export["T01"]["statut"] == "OK"
    assert export["T03"]["statut"] == "KO" and export["T03"]["valeur"] == 0.5      # 1 achat sur 2 sans transaction
    assert export["T05"]["statut"] == "KO"                                         # view_item sans article
    assert export["T07"]["statut"] == "KO"                                         # 2 purchase pour 1 transaction
    assert export["T09"]["statut"] == "OK"                                         # CA = somme des articles
    assert export["T14"]["valeur"] == 0.5                                          # 1 session sur 2 sans page vue
    assert export["T15"]["statut"] == "KO"                                         # aucun add_to_cart ce jour-là


# --------------------------------------------------------------------------- rapport Power BI
def test_pbip_genere_et_coherent(tmp_path):
    subprocess.run([sys.executable, str(RACINE / "powerbi" / "generer_pbip.py")], check=True, capture_output=True)
    pbi = RACINE / "powerbi"
    tmdl = "\n".join(p.read_text(encoding="utf-8") for p in (pbi / "Analyse digitale.SemanticModel").rglob("*.tmdl"))
    assert "Users" not in tmdl, "chemin personnel dans le modèle publié"
    mesures = {m.replace("''", "'") for m in re.findall(r"measure '((?:[^']|'')*)'", tmdl)}
    # chaque mesure utilisée par un visuel existe dans le modèle
    for v in (pbi / "Analyse digitale.Report").rglob("visual.json"):
        texte = json.dumps(json.load(open(v, encoding="utf-8")))
        for bloc in json.load(open(v, encoding="utf-8"))["visual"].get("query", {}).get("queryState", {}).values():
            for p in bloc["projections"]:
                if "Measure" in p["field"]:
                    assert p["field"]["Measure"]["Property"] in mesures, (v, texte[:80])
