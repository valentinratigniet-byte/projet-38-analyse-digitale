"""Extrait l'export GA4 public de la boutique Google Merchandise Store, une seule fois, en deux tables.

- sessions.parquet : une ligne par session (appareil, source, pays, page d'entrée, étapes de l'entonnoir, CA)
- achats_articles.parquet : une ligne par article acheté (catégorie, quantité, CA)
- evenements_jour.parquet : nombre d'événements et de paramètres manquants par jour et par événement (recette du tracking)

Coût : 5,2 Go lus au total, une seule fois (les colonnes utiles des 3,6 Go, relues par 3 requêtes), gratuit sous le palier de 1 To par mois. Plafond dur : maximum_bytes_billed = 5 Go par requête.
Le reste du projet lit ces fichiers en local (DuckDB) : BigQuery n'est plus appelé.
Lancer : python extraction/extraire.py   (GCP_PROJECT = projet qui paie la lecture, bac à sable gratuit)
"""
import os
import pathlib

from google.cloud import bigquery

PROJET = os.environ["GCP_PROJECT"]  # projet GCP qui paie la lecture (obligatoire)
PLAFOND = 5 * 1024**3
SORTIE = pathlib.Path(__file__).resolve().parents[1] / "data"
SRC = "`bigquery-public-data.ga4_obfuscated_sample_ecommerce.events_*`"

SESSIONS = f"""
WITH e AS (
  SELECT user_pseudo_id, event_name, event_timestamp, PARSE_DATE('%Y%m%d', event_date) AS jour,
         (SELECT value.int_value FROM UNNEST(event_params) WHERE key = 'ga_session_id') AS session_id,
         (SELECT value.string_value FROM UNNEST(event_params) WHERE key = 'page_location') AS page,
         device.category AS appareil, device.operating_system AS os, geo.country AS pays,
         traffic_source.source AS source, traffic_source.medium AS support,
         ecommerce.purchase_revenue_in_usd AS ca, ecommerce.transaction_id AS transaction_id
  FROM {SRC}
)
SELECT user_pseudo_id, session_id, MIN(jour) AS jour,
       ANY_VALUE(appareil) AS appareil, ANY_VALUE(os) AS os, ANY_VALUE(pays) AS pays,
       ANY_VALUE(source) AS source, ANY_VALUE(support) AS support,
       ARRAY_AGG(IF(event_name = 'page_view', page, NULL) IGNORE NULLS ORDER BY event_timestamp LIMIT 1)[SAFE_OFFSET(0)] AS page_entree,
       COUNTIF(event_name = 'page_view') AS pages_vues,
       COUNTIF(event_name = 'session_start') AS session_start,
       COUNTIF(event_name = 'view_item') AS view_item,
       COUNTIF(event_name = 'add_to_cart') AS add_to_cart,
       COUNTIF(event_name = 'begin_checkout') AS begin_checkout,
       COUNTIF(event_name = 'add_shipping_info') AS add_shipping_info,
       COUNTIF(event_name = 'add_payment_info') AS add_payment_info,
       COUNTIF(event_name = 'purchase') AS purchase,
       SUM(IF(event_name = 'purchase', ca, 0)) AS ca,
       ARRAY_AGG(IF(event_name = 'purchase', transaction_id, NULL) IGNORE NULLS LIMIT 1)[SAFE_OFFSET(0)] AS transaction_id,
       (MAX(event_timestamp) - MIN(event_timestamp)) / 1e6 AS duree_s
FROM e
GROUP BY user_pseudo_id, session_id
"""

ARTICLES = f"""
SELECT PARSE_DATE('%Y%m%d', event_date) AS jour, user_pseudo_id,
       (SELECT value.int_value FROM UNNEST(event_params) WHERE key = 'ga_session_id') AS session_id,
       ecommerce.transaction_id AS transaction_id,
       i.item_name AS article, i.item_category AS categorie, i.quantity AS quantite,
       i.item_revenue_in_usd AS ca_article
FROM {SRC}, UNNEST(items) AS i
WHERE event_name = 'purchase'
"""

EVENEMENTS = f"""
SELECT PARSE_DATE('%Y%m%d', event_date) AS jour, event_name, COUNT(*) AS nb,
       COUNTIF((SELECT value.int_value FROM UNNEST(event_params) WHERE key = 'ga_session_id') IS NULL) AS sans_session_id,
       COUNTIF((SELECT value.string_value FROM UNNEST(event_params) WHERE key = 'page_location') IS NULL) AS sans_page,
       COUNTIF(event_name = 'purchase' AND (ecommerce.transaction_id IS NULL OR ecommerce.transaction_id = '(not set)')) AS achat_sans_transaction,
       COUNTIF(event_name = 'purchase' AND ecommerce.purchase_revenue_in_usd IS NULL) AS achat_sans_ca,
       COUNTIF(event_name IN ('view_item', 'add_to_cart', 'begin_checkout', 'purchase') AND ARRAY_LENGTH(items) = 0) AS ecommerce_sans_article
FROM {SRC}
GROUP BY 1, 2
"""


def lancer(client, nom, sql):
    cfg = bigquery.QueryJobConfig(maximum_bytes_billed=PLAFOND, dry_run=True, use_query_cache=False)
    estime = client.query(sql, job_config=cfg).total_bytes_processed
    print(f"{nom} : {estime / 1024**3:.2f} Go à lire")
    cfg = bigquery.QueryJobConfig(maximum_bytes_billed=PLAFOND)
    df = client.query(sql, job_config=cfg).to_dataframe()
    df.to_parquet(SORTIE / f"{nom}.parquet", index=False)
    print(f"  -> {len(df):,} lignes".replace(",", " "))
    return estime


if __name__ == "__main__":
    SORTIE.mkdir(exist_ok=True)
    # identifiants : ceux par défaut (ADC), ou un jeton de compte utilisateur (GCP_TOKEN=$(gcloud auth print-access-token))
    jeton = os.environ.get("GCP_TOKEN")
    creds = None
    if jeton:
        from google.oauth2.credentials import Credentials
        creds = Credentials(jeton)
    client = bigquery.Client(project=PROJET, credentials=creds)
    total = sum(lancer(client, n, q) for n, q in
                [("sessions", SESSIONS), ("achats_articles", ARTICLES), ("evenements_jour", EVENEMENTS)])
    print(f"Total lu : {total / 1024**3:.2f} Go")
