# Analyse digitale d'une boutique en ligne : où les parcours perdent des ventes

[![CI](https://github.com/valentinratigniet-byte/projet-38-analyse-digitale/actions/workflows/ci.yml/badge.svg)](https://github.com/valentinratigniet-byte/projet-38-analyse-digitale/actions/workflows/ci.yml)
![GA4](https://img.shields.io/badge/Google%20Analytics%204-export%20BigQuery-137A8B) ![A/B testing](https://img.shields.io/badge/A%2FB%20testing-puissance%20%C2%B7%20IC-E4A93C) ![Power BI](https://img.shields.io/badge/Power%20BI-PBIP%20%2F%20TMDL-555) ![Licence MIT](https://img.shields.io/badge/licence-MIT-555)

Livrables : [note pour l'équipe CRO](NOTE_CRO.md) · [plan de taggage et recette du tracking](tracking/PLAN_DE_TAGGAGE.md) ·
[rapport Power BI](powerbi/) · [résultats chiffrés](resultats/)

Le travail d'un analyste digital sur les **vraies données** d'une boutique en ligne :
- mesurer l'entonnoir de conversion et fixer une North Star ;
- vérifier que le tracking dit vrai ;
- lire un A/B test sans se faire piéger ;
- en tirer des tests à lancer, avec leur durée.

**Les données.**
- L'**export GA4 réel de la boutique Google Merchandise Store** : 360 129 sessions du 01/11/2020 au 31/01/2021. C'est un jeu public de BigQuery, anonymisé par Google.
- Un **A/B test publicitaire public** : 588 101 utilisateurs, [Kaggle](https://www.kaggle.com/datasets/faviovaz/marketing-ab-testing), licence CC0.

## Ce que l'analyse a trouvé

| Indicateur | Valeur |
|---|---:|
| Sessions | 360 129 |
| Taux de conversion (sessions avec achat) | 1,35 % |
| Panier moyen | 74,70 $ |
| Chiffre d'affaires | 362 165 $ |
| **CA par session (North Star)** | **1,006 $** |

1. **Le tracking a menti pendant trois semaines.** `add_to_cart` n'a pas été envoyé du 02 au 15/11 ni du 21 au 24/11/2020, alors que les ventes continuaient. Lu sur toute la période, le passage de la fiche produit au panier tombe à 19,7 % au lieu de 25,9 %. L'entonnoir se lit donc à partir du 25/11. Au total, la recette automatique trouve 6 défauts sur 15 contrôles, dont 15,9 % d'achats sans identifiant de transaction.
2. **La fuite principale est la fiche produit** : 25,9 % des sessions qui voient une fiche ajoutent au panier, puis 52,2 % passent en caisse et 72,9 % des paiements renseignés aboutissent.
3. **Le canal et la page d'entrée comptent plus que l'appareil.**
   - Par canal, le CA par session est de 0,58 $ en recherche payante, contre 1,31 $ pour les sites référents.
   - Par page d'entrée, la conversion est de 0,93 % sur le catalogue, contre 1,73 % sur l'accueil.
   - Par appareil, mobile et ordinateur font jeu égal (1,39 % contre 1,31 %).
4. **Le test publicitaire est concluant**, mais il a été mal dimensionné.
   - L'effet est de +0,77 point de conversion (IC 95 % : +0,60 à +0,94 ; p = 1,7 × 10⁻¹³).
   - La répartition 96 % / 4 % a consommé 588 101 utilisateurs, là où un test 50/50 obtenait la même précision avec 96 358.

D'où trois tests à lancer, par ordre de priorité, une fois le tracking corrigé : la fiche produit, le panier, puis les pages d'arrivée des campagnes payantes. Ils sont détaillés dans la [note CRO](NOTE_CRO.md), avec l'effectif et la durée de chacun.

![Rapport Power BI : performance digitale](docs/images/rapport_performance.png)

## Démarche

**1. Extraire une fois, analyser en local.**
- `extraction/extraire.py` lit l'export GA4 dans BigQuery avec trois requêtes : une ligne par session, une par article acheté et un relevé des événements par jour.
- **Coût : 0 €.** L'extraction a lu 5,2 Go, une seule fois, sous le palier gratuit de 1 To par mois. Chaque requête a un plafond dur de 5 Go (`maximum_bytes_billed`).
- Ensuite, tout tourne en local avec DuckDB.

**2. Mesurer** (`analyse/analyser.py`).
- **L'entonnoir ouvert** : une session compte à une étape si l'événement y a été envoyé.
- **Les segments** : appareil, canal, page d'entrée et mois.
- **La North Star** : le CA par session. Elle se décompose en taux de conversion × panier moyen, ce qui dit tout de suite lequel des deux leviers a bougé.
- **Les sources masquées** par l'anonymisation (`<Other>`, `(data deleted)`) sont regroupées à part et ne sont attribuées à aucun canal.

**3. Recetter le tracking** ([plan de taggage](tracking/PLAN_DE_TAGGAGE.md)).
- Le plan de taggage reprend les événements e-commerce recommandés par GA4, avec un exemple de data layer, les dimensions à ajouter pour lire un A/B test et 8 cas de recette à la main.
- `tracking/recette.py` vérifie 15 règles du plan sur les données réelles. Chaque défaut est accompagné de son explication et de son ticket.

![Rapport Power BI : qualité du tracking](docs/images/rapport_tracking.png)

**4. Lire l'A/B test** (`abtest/lire_ab.py`).
- **Le test** : test bilatéral de deux proportions, intervalle de confiance de l'écart, effet minimal détectable et effectif nécessaire.
- **Pièges évités** : le « meilleur jour » trouvé en découpant 7 fois, donc corrigé par Bonferroni, et le segment mesuré après l'affectation (le nombre de publicités vues).
- **Ce qui reste invérifiable faute de dates** : l'arrêt au premier résultat favorable et l'effet de nouveauté.

**5. Restituer dans Power BI** (`powerbi/`).
- Le rapport a 3 pages : performance, entonnoir et qualité du tracking. Il est au format PBIP, c'est-à-dire du texte versionnable (modèle TMDL et rapport PBIR), généré par `powerbi/generer_pbip.py`.
- **Parité vérifiée** : les mesures DAX, interrogées par requête sur le modèle chargé, redonnent les chiffres de Python à l'unité près (sessions, conversion, CA, panier, les 7 étapes de l'entonnoir).
- Un bogue DAX a été trouvé et corrigé en relisant les pages : le « passage depuis l'étape précédente » restait vide parce que le filtre de la ligne bloquait l'étape précédente (corrigé par `REMOVEFILTERS`).

![Rapport Power BI : entonnoir](docs/images/rapport_entonnoir.png)

## Rejouer

```bash
pip install -r requirements.txt
kaggle datasets download -p data/brut --unzip faviovaz/marketing-ab-testing   # A/B test (CC0)
pip install google-cloud-bigquery db-dtypes
GCP_PROJECT=<votre-projet> python extraction/extraire.py                       # export GA4, ~5,2 Go lus une fois
python analyse/analyser.py && python tracking/recette.py && python abtest/lire_ab.py
python powerbi/generer_pbip.py "<chemin du dossier du projet>"                 # puis ouvrir powerbi/Analyse digitale.pbip et actualiser
python -m pytest tests -q
```

Les données ne sont pas dans le dépôt : l'export se relit dans BigQuery, et le test se télécharge sur Kaggle. Les résultats agrégés sont dans `resultats/`.

**La CI** rejoue les tests sur des cas calculés à la main (le test de proportions et les 15 contrôles du tracking sur un mini-export). Elle vérifie aussi que le rapport Power BI regénéré est identique à celui du dépôt.

## Limites

- **Un seul trimestre, Noël compris.** En janvier, la conversion tombe à 0,94 % et le panier à 51 $. Il faut l'année précédente pour séparer la saisonnalité d'une vraie baisse.
- **L'export est anonymisé** : 21 % des sessions ont une source masquée, et les montants sont en dollars.
- **Le test publicitaire ne porte pas sur la boutique.** Il montre la méthode de lecture, qui est la même pour un test de page. Sa provenance n'est pas documentée par son auteur, et il ne contient ni dates ni répartition prévue.
- **Pas d'outil de test ni de carte de chaleur** : les outils payants ont été écartés. Le plan de taggage prévoit les paramètres `experiment_id` et `variant` qu'un outil de test enverrait.

## Stack

BigQuery (export GA4) · DuckDB · Python (pandas, statsmodels) · Power BI (PBIP, TMDL, DAX) · GitHub Actions
