# Note pour l'équipe CRO : où la boutique perd des ventes, et comment le prouver

**Destinataires** : équipe e-commerce et CRO (optimisation du taux de conversion).
**Données** : export GA4 de la boutique Google Merchandise Store, du 01/11/2020 au 31/01/2021 (360 129 sessions), et un A/B test publicitaire public (588 101 utilisateurs).

## En bref

1. **La boutique transforme 1,35 % de ses sessions en commande, avec un panier moyen de 74,70 $.** La North Star retenue est le **CA par session : 1,006 $**. Elle combine les deux leviers (conversion × panier) et se compare d'une semaine à l'autre.
2. **La fuite principale est sur la fiche produit** : seules 25,9 % des sessions qui voient une fiche ajoutent au panier. C'est le premier test à lancer.
3. **La recherche payante rapporte 0,58 $ par session, contre 0,85 $ pour la recherche naturelle et 1,31 $ pour les sites référents.** Les sessions qui arrivent directement sur le catalogue convertissent deux fois moins que celles qui arrivent par l'accueil.
4. **Le test publicitaire est concluant** : +0,77 point de conversion (IC 95 % : +0,60 à +0,94), soit +43 %. Mais la répartition 96 % / 4 % a coûté cher : un test 50/50 obtenait la même précision avec 6 fois moins d'utilisateurs.
5. **Avant tout test, il faut corriger le tracking** : 6 contrôles sur 15 échouent, dont l'absence totale d'`add_to_cart` pendant 21 jours (voir `tracking/PLAN_DE_TAGGAGE.md`).

## 1. L'entonnoir

Les taux sont calculés sur la période où le tracking est complet (25/11/2020 au 31/01/2021, 275 709 sessions). Avant le 25/11, `add_to_cart` manquait 21 jours, ce qui faisait tomber le passage de la fiche produit au panier à 19,7 % au lieu de 25,9 %.

| Étape | Sessions | Passage depuis l'étape précédente |
|---|---:|---:|
| Session | 275 709 | |
| Fiche produit vue | 56 687 | 20,6 % |
| **Ajout au panier** | 14 656 | **25,9 %** |
| Passage en caisse | 7 657 | 52,2 % |
| Paiement renseigné | 5 087 | 66,4 % |
| Achat | 3 710 | 72,9 % |

L'étape « livraison renseignée » est retirée du tableau : elle part en même temps que le passage en caisse (contrôle T12), donc elle ne mesure rien.

**Mobile et ordinateur font jeu égal** : 1,39 % de conversion sur mobile, 1,31 % sur ordinateur, avec le même entonnoir. Pas de chantier spécifique au mobile à ouvrir sur ces chiffres.

**La page d'entrée compte plus que l'appareil** :

| Page d'entrée | Sessions | Conversion | CA par session |
|---|---:|---:|---:|
| Panier ou connexion (visiteurs qui reviennent finir un achat) | 8 124 | 6,24 % | 5,16 $ |
| Accueil | 166 995 | 1,73 % | 1,28 $ |
| Catalogue (catégorie ou produit) | 152 106 | 0,93 % | 0,68 $ |
| Recherche, aide ou autre | 6 458 | 0,62 % | 0,44 $ |

## 2. Lecture de l'A/B test

**Le test** : 564 577 utilisateurs ont vu la publicité (groupe « ad ») et 23 524 une annonce d'intérêt général (groupe témoin « psa »). La mesure est la conversion.

| | Publicité | Témoin |
|---|---:|---:|
| Utilisateurs | 564 577 (96,0 %) | 23 524 (4,0 %) |
| Conversion | 2,555 % | 1,785 % |

- **Écart** : +0,769 point, IC 95 % de +0,595 à +0,943 point, soit +43,1 % en relatif. Le test bilatéral de deux proportions donne z = 7,37 et p = 1,7 × 10⁻¹³ : l'écart n'est pas dû au hasard.
- **Ce que ça rapporte** : environ 4 340 conversions en plus sur la période (entre 3 360 et 5 320). Pour dire si la campagne est rentable, il manque son coût, qui n'est pas dans les données.
- **Puissance** : avec ces effectifs, le plus petit écart détectable à 80 % de puissance est de 0,25 point. Le résultat est donc bien au-dessus du seuil.
- **La répartition 96 / 4 a gaspillé du trafic.** Un test 50/50 aurait atteint le même écart minimal détectable avec 48 179 utilisateurs par groupe, soit 96 358 au total au lieu de 588 101. La précision d'un test dépend surtout de son plus petit groupe.

**Les pièges évités** :

- **Le « meilleur jour »** : en découpant par jour, la hausse va de +7 % (jeudi) à +111 % (mardi). Comme il y a 7 tests au lieu d'un, la correction de Bonferroni s'impose. Seuls lundi, mardi et mercredi restent significatifs. C'est une piste à tester, pas un résultat.
- **Le nombre de publicités vues** est mesuré après l'affectation : c'est une conséquence du test, pas un segment comparable. Entre 1 et 10 publicités, le groupe publicité convertit même moins que le témoin (0,33 % contre 0,40 %). Ce sont simplement des utilisateurs peu présents, pas un effet négatif de la publicité.

**Ce que les données ne permettent pas de vérifier** (à demander à l'équipe qui a lancé le test) :

- **La répartition prévue** : sans elle, on ne peut pas vérifier que le tirage n'a pas dérivé (test SRM).
- **Les dates** : sans elles, on ne peut pas voir un effet de nouveauté qui s'éteint, ni savoir si le test a été arrêté au premier résultat favorable. Un test qui s'arrête dès que p < 0,05 donne beaucoup plus de faux positifs que les 5 % annoncés.
- **La provenance du jeu de données**, qui n'est pas documentée par son auteur.

## 3. Tests recommandés, par ordre de priorité

La durée suppose une répartition 50/50, un risque de 5 % et une puissance de 80 %, avec le trafic de la période. Un test dure au minimum 2 semaines complètes, pour couvrir les écarts entre jours de semaine et week-end.

| # | Hypothèse | Mesure principale | Base | Effectif pour +10 % | Durée |
|---|---|---|---:|---:|---|
| 1 | Afficher le délai et le coût de livraison sur la fiche produit lève le frein à l'ajout au panier | ajout au panier / fiche vue | 25,9 % | 4 644 sessions par groupe | 2 semaines (11 jours suffisent en volume) |
| 2 | Un panier qui rappelle le seuil de livraison gratuite pousse vers la caisse | passage en caisse / ajout au panier | 52,2 % | 1 424 par groupe | 2 semaines |
| 3 | Les campagnes payantes qui envoient vers une page catégorie plutôt qu'un produit seul convertissent mieux | CA par session payante | 0,58 $ | à calculer avec la variance du CA | 4 semaines |

Pour détecter +5 % au lieu de +10 %, il faut environ 4 fois plus de trafic : 6 à 8 semaines pour les tests 1 et 2.

**Avant de lancer** :

- corriger T03, T05, T07 et T15 ;
- ajouter `experiment_id` et `variant` aux événements (plan de taggage, section 4) ;
- écrire l'hypothèse, la mesure et la durée avant le début du test, et ne pas regarder le résultat avant la fin.

## Limites

- **Un seul trimestre**, qui contient Noël : en janvier, la conversion tombe à 0,94 % et le panier à 51 $. Il faut l'année précédente pour séparer la saisonnalité d'une vraie baisse.
- **21 % des sessions ont une source masquée** par l'anonymisation de Google (`<Other>`, `(data deleted)`). Les écarts entre canaux portent sur le reste.
- **Le test publicitaire ne porte pas sur la boutique.** Il sert à montrer la méthode de lecture, qui est la même pour un test de page : test de proportions, intervalle de confiance, puissance et pièges.
