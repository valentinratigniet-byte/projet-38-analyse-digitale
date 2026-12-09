# Plan de taggage e-commerce (GA4 via Google Tag Manager)

Ce plan décrit ce que le site doit envoyer à GA4 pour que l'entonnoir, le CA et les tests A/B soient mesurables. Il sert de contrat entre trois équipes : le produit (ce qu'on veut mesurer), le développement (qui pousse le data layer) et l'analyse (qui recette).

Les noms d'événements et de paramètres sont ceux des [événements e-commerce recommandés par Google](https://developers.google.com/analytics/devguides/collection/ga4/ecommerce). Avec ces noms, les rapports « Monétisation » de GA4 se remplissent sans configuration.

La dernière colonne de chaque tableau renvoie au contrôle automatique de `tracking/recette.py` qui vérifie la règle sur les données exportées.

## 1. Conventions

- **Noms** : `snake_case`, en anglais, ceux de Google quand ils existent. Un événement personnalisé n'est créé que si aucun événement recommandé ne convient.
- **Devise** : `currency` est toujours envoyé avec `value`, en code ISO 4217 (`EUR`, `USD`).
- **Montants** : `value` = somme de `price × quantity` des articles, hors frais de port et hors taxes. Les frais de port vont dans `shipping`, les taxes dans `tax`.
- **Data layer** : avant chaque événement e-commerce, on vide l'objet précédent avec `dataLayer.push({ ecommerce: null })`. Sinon, GTM fusionne l'ancien panier avec le nouveau.
- **Consentement** : aucun tag analytique ne se déclenche avant le choix de l'utilisateur. Google Consent Mode v2 transmet `analytics_storage` et `ad_storage` à GA4.

## 2. Événements

| Étape | Événement | Déclencheur | Paramètres obligatoires | `items` | Contrôle |
|---|---|---|---|---|---|
| Visite | `session_start`, `page_view` | automatiques (GA4) | `page_location`, `ga_session_id` | non | T01, T02, T13, T14 |
| Liste | `view_item_list` | affichage d'une liste de produits | `item_list_id`, `item_list_name` | oui | – |
| Liste | `select_item` | clic sur un produit d'une liste | `item_list_id` | oui (1 article) | – |
| Fiche produit | `view_item` | affichage d'une fiche produit | `currency`, `value` | **oui** | T05 |
| Panier | `add_to_cart` | clic « Ajouter au panier » réussi | `currency`, `value` | **oui** | T11, T15 |
| Panier | `remove_from_cart` | retrait d'un article | `currency`, `value` | oui | – |
| Caisse | `begin_checkout` | ouverture de la page de paiement | `currency`, `value` | **oui** | T06 |
| Caisse | `add_shipping_info` | **validation** de l'adresse et du mode de livraison | `shipping_tier` | oui | T12 |
| Caisse | `add_payment_info` | **validation** du moyen de paiement | `payment_type` | oui | – |
| Achat | `purchase` | page de confirmation, **une seule fois par commande** | `transaction_id`, `currency`, `value` | **oui** | T03, T04, T07, T08, T09, T10 |
| Après-vente | `refund` | remboursement (envoyé par le serveur) | `transaction_id` | si partiel | – |

**Article (`items`)** : `item_id` ou `item_name` (au moins un des deux), `price`, `quantity`, `item_category`, `item_brand`, `item_variant`.

**Événements clés (conversions)** : `purchase`, et `add_to_cart` comme micro-conversion.

## 3. Exemple de data layer (page de confirmation)

```javascript
dataLayer.push({ ecommerce: null });               // vide l'objet précédent
dataLayer.push({
  event: "purchase",
  ecommerce: {
    transaction_id: "CMD-2026-004512",             // identifiant de la commande, jamais vide
    value: 72.05,                                  // somme price × quantity, sans port ni taxe
    tax: 3.60,
    shipping: 5.99,
    currency: "EUR",
    coupon: "NOEL",
    items: [
      { item_id: "SKU_12345", item_name: "T-shirt Dino", item_category: "Vêtements",
        item_variant: "vert", price: 10.01, quantity: 3 },
      { item_id: "SKU_12346", item_name: "Gourde", item_category: "Maison",
        price: 21.01, quantity: 2 }
    ]
  }
});
```

Pour ne pas envoyer deux fois l'achat (rechargement de la page de confirmation, retour arrière), le site garde en mémoire, pour la session, les `transaction_id` déjà envoyés. Un `purchase` déjà envoyé n'est jamais renvoyé. GA4 dédoublonne aussi sur `transaction_id`, mais seulement s'il est renseigné (voir T03).

## 4. Dimensions personnalisées

| Paramètre | Portée | Valeurs | Usage |
|---|---|---|---|
| `experiment_id`, `variant` | événement | `exp_fiche_2026_01`, `A` / `B` | Lire un A/B test dans GA4 et BigQuery. L'outil de test pousse la variante dans le data layer. |
| `page_type` | événement | `accueil`, `liste`, `fiche`, `panier`, `caisse`, `confirmation` | Analyser les pages d'entrée sans dépendre des URL. Dans ce projet, il a fallu deviner le type de page depuis l'URL, avec des variantes d'écriture. |
| `customer_type` | événement (`purchase`) | `new`, `returning` | Séparer la conquête de la fidélisation. |

## 5. Recette

### a. Avant la mise en ligne, à la main

Le testeur suit le parcours complet dans l'aperçu de GTM (Tag Assistant) et dans le DebugView de GA4 :

| # | Cas de test | Résultat attendu |
|---|---|---|
| R1 | Ouvrir une fiche produit | 1 `view_item` avec le bon `item_id`, `price` et `currency` |
| R2 | Ajouter 2 articles au panier | 1 `add_to_cart`, `quantity` = 2, `value` = 2 × `price` |
| R3 | Ouvrir la caisse | 1 `begin_checkout` avec tous les articles du panier |
| R4 | Ouvrir la caisse sans valider l'adresse | aucun `add_shipping_info` (il ne part qu'à la validation) |
| R5 | Payer avec une carte de test | 1 `purchase` avec un `transaction_id` égal au numéro de commande affiché |
| R6 | Recharger la page de confirmation | aucun second `purchase` |
| R7 | Refuser les cookies, puis refaire R1 | GA4 reçoit seulement des signaux sans cookie (Consent Mode) |
| R8 | Comparer avec le back-office le lendemain | CA GA4 = CA des commandes web à ± 2 % (écart dû au consentement, documenté) |

### b. Après la mise en ligne, automatiquement

`python tracking/recette.py` relit l'export BigQuery et vérifie les règles ci-dessus sur toutes les données. Les résultats s'affichent aussi dans la page « Qualité du tracking » du rapport Power BI.

**Résultats sur l'export de la boutique (01/11/2020 au 31/01/2021)** : 15 contrôles, 5 OK, 6 KO, 4 à vérifier.

| Contrôle | Résultat | Ce que ça veut dire | Action |
|---|---|---|---|
| T03 `purchase` sans `transaction_id` | **KO**, 15,9 % | GA4 ne peut pas dédoublonner ces achats | Ticket au développement : renseigner l'identifiant de commande |
| T05 `view_item` sans `items` | **KO**, 37,3 % | Le CA par produit vu est faux sur un tiers des fiches | Ticket au développement : `items` obligatoire |
| T06 `begin_checkout` sans `items` | **KO**, 17,5 % | Le panier abandonné ne peut pas être chiffré | Ticket au développement |
| T07 `purchase` envoyé plusieurs fois | **KO**, 6,2 % des sessions avec achat | Achats comptés en double (236 autres sessions ont vraiment plusieurs commandes, elles sont exclues) | Mémoriser les `transaction_id` déjà envoyés (section 3) |
| T08 transaction dans plusieurs sessions | **KO**, 15 transactions | Rechargement de la confirmation dans une nouvelle session | Même correction que T07 |
| T15 `add_to_cart` absent | **KO**, 21 jours | Aucun ajout au panier du 02 au 15/11 et du 21 au 24/11/2020, alors que les ventes continuaient | Alerte quotidienne : un événement clé à zéro un jour de vente. L'entonnoir se lit à partir du 25/11. |
| T11 achat sans `add_to_cart` | à vérifier, 41,3 % | Surtout expliqué par T15, en partie par des paniers remplis lors d'une session précédente | Relire après correction de T15 |
| T12 `add_shipping_info` = `begin_checkout` | à vérifier, 0,01 % d'écart | Les deux partent ensemble : l'étape « livraison » ne mesure rien | Déclencher à la validation de l'adresse (R4) |
| T13 session sans `session_start` | à vérifier, 1,5 % | Sessions à cheval sur minuit, ou coupées par l'anonymisation | Pas d'action si le taux reste stable |
| T14 session sans `page_view` | à vérifier, 7,3 % | Sessions sans page vue (événements techniques seuls) | Exclure de l'entonnoir, ce qui est fait |

Les contrôles OK : `ga_session_id` et `page_location` toujours présents (T01, T02), `value` toujours renseigné (T04), CA des commandes égal à la somme des articles à 0,02 % près (T09), achat toujours précédé d'un passage en caisse (T10).
