"""Entonnoir de conversion, North Star et indicateurs de la boutique, à partir de data/*.parquet (DuckDB, en local).

Sorties dans resultats/ (CSV lus par le rapport Power BI et cités dans le README).
Lancer : python analyse/analyser.py
"""
import pathlib
import sys

import duckdb

ICI = pathlib.Path(__file__).resolve().parents[1]
DATA, SORTIE = ICI / "data", ICI / "resultats"

# add_to_cart n'a pas été envoyé du 02 au 15/11 ni du 21 au 24/11/2020 (recette T15) : les taux de
# l'entonnoir se lisent sur la période au tracking complet.
DEBUT_COMPLET = "2020-11-25"

ETAPES = [("sessions", "Session"), ("view_item", "Fiche produit vue"), ("add_to_cart", "Ajout au panier"),
          ("begin_checkout", "Passage en caisse"), ("add_shipping_info", "Livraison renseignée"),
          ("add_payment_info", "Paiement renseigné"), ("purchase", "Achat")]

# Regroupement des sources GA4 en canaux. « <Other> » et « (data deleted) » : valeurs masquées par Google
# dans l'export anonymisé, on ne les attribue pas.
CANAL = """CASE WHEN source = '(direct)' THEN 'Accès direct'
            WHEN support = 'organic' THEN 'Recherche naturelle'
            WHEN support = 'cpc' THEN 'Recherche payante'
            WHEN support = 'referral' THEN 'Sites référents'
            ELSE 'Non attribuable (masqué)' END"""
ENTREE = """CASE WHEN page_entree IS NULL THEN 'Inconnue (pas de page vue)'
            WHEN regexp_matches(page_entree, '^https://(www\\.|shop\\.)?googlemerchandisestore\\.com/(store\\.html)?(\\?.*)?$') THEN 'Accueil'
            WHEN regexp_matches(lower(page_entree), '/google(\\+| |%20)redesign') THEN 'Catalogue (catégorie ou produit)'
            WHEN regexp_matches(page_entree, '/(basket|signin)\\.html') THEN 'Panier ou connexion'
            ELSE 'Recherche, aide ou autre' END"""


def connexion():
    c = duckdb.connect()
    c.sql(f"""CREATE VIEW sessions AS
              SELECT *, {CANAL} AS canal, {ENTREE} AS type_entree, 1 AS sessions,
                     date_trunc('month', jour) AS mois
              FROM '{(DATA / 'sessions.parquet').as_posix()}'""")
    c.sql(f"CREATE VIEW articles AS SELECT * FROM '{(DATA / 'achats_articles.parquet').as_posix()}'")
    return c


def entonnoir(c, axe=None, complet=True):
    """Entonnoir « ouvert » : une session compte à une étape si l'événement y a été envoyé au moins une fois."""
    cols = ", ".join(f"SUM(CASE WHEN {e} > 0 THEN 1 ELSE 0 END) AS {e}" for e, _ in ETAPES)
    grp = f"{axe} AS segment," if axe else ("'Toutes'" if complet else "'Toutes (période entière, tracking incomplet)'") + " AS segment,"
    filtre = f"WHERE jour >= DATE '{DEBUT_COMPLET}'" if complet else ""
    lignes = []
    for r in c.sql(f"SELECT {grp} {cols} FROM sessions {filtre} {'GROUP BY 1' if axe else ''} ORDER BY sessions DESC").fetchall():
        seg, vals = r[0], r[1:]
        for i, ((e, lib), v) in enumerate(zip(ETAPES, vals)):
            lignes.append({"segment": seg, "ordre": i + 1, "etape": lib, "sessions": int(v),
                           "taux_depuis_session": v / vals[0], "taux_depuis_etape_precedente": (v / vals[i - 1] if vals[i - 1] else None) if i else 1.0})
    return lignes


def kpi(c, axe, ordre="sessions DESC"):
    return c.sql(f"""
        SELECT {axe} AS segment, COUNT(*) AS sessions, COUNT(DISTINCT user_pseudo_id) AS utilisateurs,
               SUM(CASE WHEN purchase > 0 THEN 1 ELSE 0 END) AS sessions_achat,
               SUM(CASE WHEN purchase > 0 THEN 1 ELSE 0 END) / COUNT(*) AS taux_conversion,
               SUM(CASE WHEN add_to_cart > 0 THEN 1 ELSE 0 END) / COUNT(*) AS taux_ajout_panier,
               ROUND(SUM(ca), 2) AS ca,
               ROUND(SUM(ca) / NULLIF(SUM(CASE WHEN purchase > 0 THEN 1 ELSE 0 END), 0), 2) AS panier_moyen,
               ROUND(SUM(ca) / COUNT(*), 4) AS ca_par_session
        FROM sessions GROUP BY 1 ORDER BY {ordre}""")


def ecrire(nom, rel_ou_lignes):
    SORTIE.mkdir(exist_ok=True)
    chemin = SORTIE / f"{nom}.csv"
    if isinstance(rel_ou_lignes, list):
        import csv
        with open(chemin, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(rel_ou_lignes[0]))
            w.writeheader(); w.writerows(rel_ou_lignes)
    else:
        rel_ou_lignes.df().to_csv(chemin, index=False, encoding="utf-8")
    return chemin


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    c = connexion()
    ecrire("entonnoir", entonnoir(c) + entonnoir(c, complet=False) + entonnoir(c, "appareil") + entonnoir(c, "canal") + entonnoir(c, "type_entree"))
    for axe, nom in [("'Toutes'", "kpi_global"), ("mois", "kpi_mois"), ("appareil", "kpi_appareil"),
                     ("canal", "kpi_canal"), ("type_entree", "kpi_entree"), ("pays", "kpi_pays")]:
        ecrire(nom, kpi(c, axe, "segment" if axe == "mois" else "sessions DESC"))
    ecrire("ca_categorie", c.sql("""
        SELECT COALESCE(NULLIF(categorie, ''), '(sans catégorie)') AS categorie, ROUND(SUM(ca_article), 2) AS ca,
               SUM(quantite) AS quantite, ROUND(SUM(ca_article) / SUM(SUM(ca_article)) OVER (), 4) AS part_ca
        FROM articles GROUP BY 1 ORDER BY ca DESC"""))
    ecrire("ca_jour", c.sql("""
        SELECT jour, COUNT(*) AS sessions, SUM(CASE WHEN purchase > 0 THEN 1 ELSE 0 END) AS sessions_achat,
               ROUND(SUM(ca), 2) AS ca FROM sessions GROUP BY 1 ORDER BY 1"""))
    # table lue par le rapport Power BI (powerbi/generer_pbip.py) : une ligne par session, étapes en 0/1
    (DATA / "pbi").mkdir(exist_ok=True)
    c.sql(f"""COPY (SELECT user_pseudo_id || '-' || session_id AS session, user_pseudo_id AS utilisateur, jour,
                       CAST(date_trunc('week', jour) AS DATE) AS semaine, appareil, canal, type_entree, pays,
                       (view_item > 0)::INT AS fiche_vue, (add_to_cart > 0)::INT AS ajout_panier,
                       (begin_checkout > 0)::INT AS caisse, (add_shipping_info > 0)::INT AS livraison,
                       (add_payment_info > 0)::INT AS paiement, (purchase > 0)::INT AS achat, ca, (jour >= DATE '{DEBUT_COMPLET}')::INT AS tracking_complet
                FROM sessions) TO '{(DATA / "pbi" / "sessions.parquet").as_posix()}' (FORMAT parquet)""")
    g = kpi(c, "'Toutes'").fetchone()
    print(f"Sessions {g[1]:,} · utilisateurs {g[2]:,} · sessions avec achat {g[3]:,}".replace(",", " "))
    print(f"Conversion {g[4]:.2%} · ajout panier {g[5]:.2%} · CA {g[6]:,.0f} $ · panier {g[7]:.2f} $ · CA/session {g[8]:.3f} $".replace(",", " "))
    for r in kpi(c, "appareil").fetchall():
        print(f"  {r[0]:<8} conversion {r[4]:.2%}  CA/session {r[8]:.3f} $")


if __name__ == "__main__":
    main()
