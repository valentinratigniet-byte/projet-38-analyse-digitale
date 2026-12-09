"""Recette automatique du tracking : l'export GA4 respecte-t-il le plan de taggage (tracking/PLAN_DE_TAGGAGE.md) ?

Chaque contrôle a un identifiant (T01…), une règle du plan, une mesure sur les vraies données et un statut :
OK, KO (règle violée : ticket au développeur), À VÉRIFIER (écart qui peut être normal, à expliquer).
Sortie : resultats/recette_tracking.csv. Lancer : python tracking/recette.py
"""
import csv
import pathlib
import sys

import duckdb

ICI = pathlib.Path(__file__).resolve().parents[1]
D = (ICI / "data").as_posix()


def mesurer(c=None, dossier=D):
    c = c or duckdb.connect()
    c.sql(f"CREATE OR REPLACE VIEW s AS SELECT * FROM '{dossier}/sessions.parquet'")
    c.sql(f"CREATE OR REPLACE VIEW a AS SELECT * FROM '{dossier}/achats_articles.parquet'")
    c.sql(f"CREATE OR REPLACE VIEW e AS SELECT * FROM '{dossier}/evenements_jour.parquet'")
    v = lambda q: c.sql(q).fetchone()[0] or 0
    ev = lambda nom, col: v(f"SELECT SUM({col}) FROM e WHERE event_name = '{nom}'")
    total = v("SELECT SUM(nb) FROM e")
    achats = ev("purchase", "nb")
    vues = ev("view_item", "nb")
    sess_achat = v("SELECT COUNT(*) FROM s WHERE purchase > 0")
    ca_ev, ca_art = v("SELECT SUM(ca) FROM s"), v("SELECT SUM(ca_article) FROM a")
    checkout, livraison = v("SELECT SUM(begin_checkout > 0) FROM s"), v("SELECT SUM(add_shipping_info > 0) FROM s")
    nb_sessions = v("SELECT COUNT(*) FROM s")

    def ligne(id_, regle, mesure, valeur, seuil_ok, statut_sinon="KO"):
        return {"id": id_, "regle": regle, "mesure": mesure, "valeur": round(valeur, 6),
                "statut": "OK" if valeur <= seuil_ok else statut_sinon}

    return [
        ligne("T01", "Chaque événement porte ga_session_id", "part des événements sans ga_session_id",
              v("SELECT SUM(sans_session_id) FROM e") / total, 0.001),
        ligne("T02", "Chaque page_view porte page_location", "part des page_view sans page_location",
              ev("page_view", "sans_page") / ev("page_view", "nb"), 0.001),
        ligne("T03", "Chaque purchase porte un transaction_id renseigné", "part des purchase sans transaction_id (ou « (not set) »)",
              ev("purchase", "achat_sans_transaction") / achats, 0.0),
        ligne("T04", "Chaque purchase porte value (CA)", "part des purchase sans value",
              ev("purchase", "achat_sans_ca") / achats, 0.0),
        ligne("T05", "view_item porte le tableau items", "part des view_item sans article",
              ev("view_item", "ecommerce_sans_article") / vues, 0.001),
        ligne("T06", "begin_checkout porte le tableau items", "part des begin_checkout sans article",
              ev("begin_checkout", "ecommerce_sans_article") / ev("begin_checkout", "nb"), 0.001),
        ligne("T07", "Un seul purchase par transaction (plusieurs transactions distinctes dans une session : normal)",
              "part des sessions avec achat qui envoient purchase plusieurs fois pour moins de transactions distinctes",
              v("""SELECT COUNT(*) FROM s JOIN (SELECT user_pseudo_id, session_id, COUNT(DISTINCT transaction_id) AS nt
                   FROM a WHERE transaction_id NOT IN ('(not set)', '') GROUP BY ALL) t USING (user_pseudo_id, session_id)
                   WHERE s.purchase > t.nt""") / sess_achat, 0.0),
        ligne("T08", "Une transaction appartient à une seule session", "transactions vues dans plusieurs sessions",
              v("""SELECT COUNT(*) FROM (SELECT transaction_id FROM a WHERE transaction_id NOT IN ('(not set)', '')
                   GROUP BY 1 HAVING COUNT(DISTINCT user_pseudo_id || '-' || session_id) > 1)"""), 0),
        ligne("T09", "Le CA des achats = la somme du CA des articles", "écart relatif value / somme des items",
              abs(ca_ev - ca_art) / ca_art, 0.001),
        ligne("T10", "Un achat suit un passage en caisse dans la session", "part des sessions avec achat sans begin_checkout",
              v("SELECT COUNT(*) FROM s WHERE purchase > 0 AND begin_checkout = 0") / sess_achat, 0.001),
        ligne("T11", "Un achat suit un ajout au panier (même session ou précédente)", "part des sessions avec achat sans add_to_cart",
              v("SELECT COUNT(*) FROM s WHERE purchase > 0 AND add_to_cart = 0") / sess_achat, 0.05, "À VÉRIFIER"),
        {"id": "T12", "regle": "add_shipping_info est envoyé quand l'adresse est validée, pas à l'ouverture de la caisse",
         "mesure": "écart relatif sessions livraison / sessions caisse (0 = envoyés ensemble)",
         "valeur": round(abs(livraison - checkout) / checkout, 6),
         "statut": "OK" if abs(livraison - checkout) / checkout >= 0.01 else "À VÉRIFIER"},
        ligne("T13", "Chaque session commence par session_start", "part des sessions sans session_start",
              v("SELECT COUNT(*) FROM s WHERE session_start = 0") / nb_sessions, 0.01, "À VÉRIFIER"),
        ligne("T14", "Chaque session a au moins une page vue", "part des sessions sans page_view",
              v("SELECT COUNT(*) FROM s WHERE pages_vues = 0") / nb_sessions, 0.01, "À VÉRIFIER"),
        ligne("T15", "add_to_cart est envoyé chaque jour (au moins la moitié des passages en caisse)",
              "jours où add_to_cart < 50 % des begin_checkout",
              v("""SELECT COUNT(*) FROM (SELECT jour, COALESCE(SUM(nb) FILTER (WHERE event_name = 'add_to_cart'), 0) AS atc,
                   COALESCE(SUM(nb) FILTER (WHERE event_name = 'begin_checkout'), 0) AS bc FROM e GROUP BY 1) WHERE atc < 0.5 * bc"""), 0),
    ]


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    lignes = mesurer()
    for l in lignes:  # valeur lisible, reprise telle quelle par le rapport Power BI
        l["resultat"] = (f"{l['valeur']:.0f}" if l["id"] in ("T08", "T15")
                         else f"{l['valeur'] * 100:.2f} %".replace(".", ","))
    (ICI / "resultats").mkdir(exist_ok=True)
    with open(ICI / "resultats" / "recette_tracking.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(lignes[0])); w.writeheader(); w.writerows(lignes)
    for l in lignes:
        print(f"{l['id']} {l['statut']:<10} {l['valeur']:>10.4%}  {l['mesure']}" if l["id"] not in ("T08", "T15")
              else f"{l['id']} {l['statut']:<10} {l['valeur']:>10.0f}  {l['mesure']}")
    ko = sum(l["statut"] == "KO" for l in lignes)
    print(f"{len(lignes)} contrôles : {sum(l['statut'] == 'OK' for l in lignes)} OK, {ko} KO, "
          f"{sum(l['statut'] == 'À VÉRIFIER' for l in lignes)} à vérifier")


if __name__ == "__main__":
    main()
