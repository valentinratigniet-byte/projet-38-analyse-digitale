"""Génère le rapport Power BI « Analyse digitale » au format PBIP (modèle TMDL + rapport PBIR), en texte versionnable.

Le modèle lit data/pbi/sessions.parquet (produit par analyse/analyser.py) et resultats/recette_tracking.csv.
Le paramètre Dossier pointe vers la racine du projet. Par défaut, il vaut un chemin neutre : le passer en argument
pour un usage local (python powerbi/generer_pbip.py "D:\\mon\\dossier"), sans le committer.
Ouvrir ensuite powerbi/Analyse digitale.pbip dans Power BI Desktop, puis Actualiser.
"""
import hashlib
import json
import pathlib
import shutil
import sys
import uuid

ICI = pathlib.Path(__file__).resolve().parent
NOM = "Analyse digitale"
DOSSIER_NEUTRE = r"C:\projet-38-analyse-digitale"
PAGE_ACTIVE = 0  # page affichée à l'ouverture (changée seulement pour les captures)
PETROLE, AMBRE, GRIS = "#137A8B", "#E4A93C", "#5F6B6D"


def gid(*cle):
    """Identifiant stable (même entrée = même identifiant) : un regénéré ne crée pas de diff inutile."""
    return hashlib.md5("|".join(map(str, cle)).encode()).hexdigest()[:20]


def tag(*cle):
    return str(uuid.UUID(hashlib.md5(("tag|" + "|".join(cle)).encode()).hexdigest()))


# --------------------------------------------------------------------------- modèle (TMDL)
COLONNES = [  # nom, type TMDL, format, résumé
    ("session", "string", None), ("utilisateur", "string", None), ("jour", "dateTime", "dd/mm/yyyy"),
    ("semaine", "dateTime", "dd/mm/yyyy"), ("appareil", "string", None), ("canal", "string", None),
    ("type_entree", "string", None), ("pays", "string", None), ("fiche_vue", "int64", "0"),
    ("ajout_panier", "int64", "0"), ("caisse", "int64", "0"), ("livraison", "int64", "0"),
    ("paiement", "int64", "0"), ("achat", "int64", "0"), ("ca", "double", '#,0.00" $"'), ("tracking_complet", "int64", "0"),
]
POURCENT, DOLLAR, ENTIER = "0.00 %;-0.00 %;0.00 %", '#,0.00" $"', "#,0"
MESURES = [  # nom, DAX, format, description
    ("Sessions", "COUNTROWS(Sessions)", ENTIER, "Nombre de sessions GA4 (utilisateur + ga_session_id)."),
    ("Utilisateurs", "DISTINCTCOUNT(Sessions[utilisateur])", ENTIER, "Utilisateurs distincts (user_pseudo_id)."),
    ("Sessions avec achat", "CALCULATE([Sessions], Sessions[achat] = 1)", ENTIER, "Sessions qui envoient au moins un purchase."),
    ("Taux de conversion", "DIVIDE([Sessions avec achat], [Sessions])", POURCENT, "Sessions avec achat / sessions."),
    ("Chiffre d'affaires", "SUM(Sessions[ca])", DOLLAR, "Somme de purchase_revenue_in_usd."),
    ("Panier moyen", "DIVIDE([Chiffre d'affaires], [Sessions avec achat])", DOLLAR, "CA / sessions avec achat."),
    ("CA par session", "DIVIDE([Chiffre d'affaires], [Sessions])", '0.000" $"',
     "North Star : CA par session = taux de conversion × panier moyen."),
    ("Taux d'ajout au panier", "DIVIDE(CALCULATE([Sessions], Sessions[ajout_panier] = 1), [Sessions])", POURCENT,
     "Sessions avec add_to_cart / sessions. Fiable à partir du 25/11/2020 (recette T15)."),
    ("Sessions à l'étape",
     "VAR t = CALCULATETABLE(Sessions, Sessions[tracking_complet] = 1)\n"
     "RETURN SWITCH(SELECTEDVALUE('Étapes'[Ordre]),\n"
     "    1, COUNTROWS(t),\n"
     "    2, COUNTROWS(FILTER(t, Sessions[fiche_vue] = 1)),\n"
     "    3, COUNTROWS(FILTER(t, Sessions[ajout_panier] = 1)),\n"
     "    4, COUNTROWS(FILTER(t, Sessions[caisse] = 1)),\n"
     "    5, COUNTROWS(FILTER(t, Sessions[livraison] = 1)),\n"
     "    6, COUNTROWS(FILTER(t, Sessions[paiement] = 1)),\n"
     "    7, COUNTROWS(FILTER(t, Sessions[achat] = 1)))",
     ENTIER, "Entonnoir ouvert, sur la période au tracking complet (25/11/2020-31/01/2021)."),
    ("Passage depuis l'étape précédente",
     "VAR o = SELECTEDVALUE('Étapes'[Ordre])\nVAR prec = CALCULATE([Sessions à l'étape], REMOVEFILTERS('Étapes'), 'Étapes'[Ordre] = o - 1)\n"
     "RETURN IF(o = 1, 1, DIVIDE([Sessions à l'étape], prec))", POURCENT, "Part des sessions de l'étape précédente qui atteignent celle-ci."),
    ("Contrôles KO", "CALCULATE(COUNTROWS(Recette), Recette[Statut] = \"KO\")", "0", "Contrôles de la recette du tracking en échec."),
    ("Contrôles à vérifier", "CALCULATE(COUNTROWS(Recette), Recette[Statut] = \"À VÉRIFIER\")", "0", "Écarts à expliquer."),
]
ETAPES = ["Session", "Fiche produit vue", "Ajout au panier", "Passage en caisse", "Livraison renseignée",
          "Paiement renseigné", "Achat"]


def q(nom):
    """Nom entre apostrophes en TMDL : une apostrophe du nom se double."""
    return nom.replace("'", "''")


def tmdl_mesures_propres():
    """Mesures avec leur description (/// en tête, syntaxe TMDL)."""
    l = []
    for nom, mesure, fmt, desc in MESURES:
        l.append(f"\t/// {desc}")
        if "\n" in mesure:
            l.append(f"\tmeasure '{q(nom)}' =")
            l += [f"\t\t\t{x}" for x in mesure.split("\n")]
        else:
            l.append(f"\tmeasure '{q(nom)}' = {mesure}")
        l += [f"\t\tformatString: {fmt}", f"\t\tlineageTag: {tag('m', nom)}", ""]
    return l


def tmdl_table_sessions():
    l = ["table Sessions", f"\tlineageTag: {tag('Sessions')}", ""] + tmdl_mesures_propres()
    for nom, typ, fmt in COLONNES:
        l += [f"\tcolumn {nom}", f"\t\tdataType: {typ}"] + ([f"\t\tformatString: {fmt}"] if fmt else [])
        l += [f"\t\tlineageTag: {tag('c', nom)}", "\t\tsummarizeBy: none", f"\t\tsourceColumn: {nom}", ""]
    l += ["\tpartition Sessions = m", "\t\tmode: import", "\t\tsource =", "\t\t\t\tlet",
          '\t\t\t\t    Source = Parquet.Document(File.Contents(Dossier & "\\data\\pbi\\sessions.parquet"))',
          "\t\t\t\tin", "\t\t\t\t    Source", ""]
    return "\n".join(l)


def tmdl_etapes():
    lignes = ", ".join(f'{{{i}, "{e}"}}' for i, e in enumerate(ETAPES, 1))
    return "\n".join([
        "table 'Étapes'", f"\tlineageTag: {tag('Étapes')}", "",
        "\tcolumn Ordre", "\t\tdataType: int64", "\t\tformatString: 0", f"\t\tlineageTag: {tag('e', 'Ordre')}",
        "\t\tsummarizeBy: none", "\t\tisNameInferred", "\t\tsourceColumn: [Ordre]", "",
        "\tcolumn 'Étape'", "\t\tdataType: string", f"\t\tlineageTag: {tag('e', 'Étape')}", "\t\tsummarizeBy: none",
        "\t\tisNameInferred", "\t\tsourceColumn: [Étape]", "\t\tsortByColumn: Ordre", "",
        "\tpartition 'Étapes' = calculated", "\t\tmode: import",
        f'\t\tsource = DATATABLE("Ordre", INTEGER, "Étape", STRING, {{{lignes}}})', ""])


def tmdl_recette():
    # (nom affiché, colonne du CSV, type)
    cols = [("Contrôle", "id", "string"), ("Règle du plan de taggage", "regle", "string"), ("Mesure", "mesure", "string"),
            ("Valeur", "valeur", "double"), ("Statut", "statut", "string"), ("Résultat", "resultat", "string")]
    l = ["table Recette", f"\tlineageTag: {tag('Recette')}", ""]
    for nom, src, typ in cols:
        l += [f"\tcolumn '{q(nom)}'", f"\t\tdataType: {typ}"] + (["\t\tformatString: 0.0000"] if typ == "double" else [])
        l += [f"\t\tlineageTag: {tag('r', src)}", "\t\tsummarizeBy: none", f"\t\tsourceColumn: {src}", ""]
    l += ["\tpartition Recette = m", "\t\tmode: import", "\t\tsource =", "\t\t\t\tlet",
          '\t\t\t\t    Source = Csv.Document(File.Contents(Dossier & "\\resultats\\recette_tracking.csv"), '
          '[Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]),',
          "\t\t\t\t    Entetes = Table.PromoteHeaders(Source, [PromoteAllScalars = true]),",
          '\t\t\t\t    Types = Table.TransformColumnTypes(Entetes, {{"valeur", type number}}, "en-US")',
          "\t\t\t\tin", "\t\t\t\t    Types", ""]
    return "\n".join(l)


def ecrire_modele(racine, dossier):
    m = racine / f"{NOM}.SemanticModel"
    if m.exists():
        shutil.rmtree(m)
    d = m / "definition"
    (d / "tables").mkdir(parents=True)
    (m / "definition.pbism").write_text(json.dumps({
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/semanticModel/definitionProperties/1.0.0/schema.json",
        "version": "4.2", "settings": {}}, indent=2), encoding="utf-8")
    (m / ".platform").write_text(json.dumps(plateforme("SemanticModel", NOM), indent=2), encoding="utf-8")
    (d / "database.tmdl").write_text("database\n\tcompatibilityLevel: 1606\n", encoding="utf-8")
    (d / "model.tmdl").write_text("\n".join([
        "model Model", "\tculture: fr-FR", "\tdefaultPowerBIDataSourceVersion: powerBI_V3", "\tdiscourageImplicitMeasures",
        "\tsourceQueryCulture: fr-FR", "\tdataAccessOptions", "\t\tlegacyRedirects", "\t\treturnErrorValuesAsNull", "",
        "annotation __PBI_TimeIntelligenceEnabled = 0", "",
        "ref table Sessions", "ref table 'Étapes'", "ref table Recette", ""]), encoding="utf-8")
    (d / "expressions.tmdl").write_text(
        f'expression Dossier = "{dossier}" meta [IsParameterQuery=true, Type="Text", IsParameterQueryRequired=true]\n'
        f"\tlineageTag: {tag('Dossier')}\n\n\tannotation PBI_ResultType = Text\n", encoding="utf-8")
    (d / "tables" / "Sessions.tmdl").write_text(tmdl_table_sessions(), encoding="utf-8")
    (d / "tables" / "Étapes.tmdl").write_text(tmdl_etapes(), encoding="utf-8")
    (d / "tables" / "Recette.tmdl").write_text(tmdl_recette(), encoding="utf-8")


# --------------------------------------------------------------------------- rapport (PBIR)
SCHEMA_V = "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/visualContainer/2.13.0/schema.json"


def lit(v):
    return {"expr": {"Literal": {"Value": v}}}


def couleur(c):
    return {"solid": {"color": lit(f"'{c}'")}}


def champ(table, nom, mesure=False):
    cle = "Measure" if mesure else "Column"
    return {"field": {cle: {"Expression": {"SourceRef": {"Entity": table}}, "Property": nom}},
            "queryRef": f"{table}.{nom}", "nativeQueryRef": nom}


def mes(nom):
    return champ("Sessions", nom, True)


def titre(texte, taille=12):
    return {"title": [{"properties": {"show": lit("true"), "text": lit("'" + texte.replace("'", "''") + "'"), "fontColor": couleur(PETROLE),
                                      "fontSize": lit(f"{taille}D"), "bold": lit("true")}}],
            "background": [{"properties": {"show": lit("true"), "color": couleur("#FFFFFF")}}],
            "border": [{"properties": {"show": lit("true"), "color": couleur("#DCE3E5"), "radius": lit("6D")}}]}


def visuel(page, n, type_, x, y, w, h, roles=None, objets=None, conteneur=None, tri=None):
    v = {"visualType": type_}
    if roles:
        v["query"] = {"queryState": {r: {"projections": p} for r, p in roles.items()}}
        if tri:  # (projection, sens) : barres triées par valeur
            v["query"]["sortDefinition"] = {"sort": [{"field": tri[0]["field"], "direction": tri[1]}]}
    if objets:
        v["objects"] = objets
    if conteneur:
        v["visualContainerObjects"] = conteneur
    v["drillFilterOtherVisuals"] = True
    nom = gid(page, n)
    return nom, {"$schema": SCHEMA_V, "name": nom,
                 "position": {"x": x, "y": y, "z": n * 1000, "height": h, "width": w, "tabOrder": n * 1000}, "visual": v}


def texte(page, n, x, y, w, h, lignes):
    """lignes : [(texte, taille_pt, couleur, gras)]"""
    paras = [{"textRuns": [{"value": t, "textStyle": {"fontSize": f"{s}pt", "color": c, "fontWeight": "bold" if g else "normal"}}]}
             for t, s, c, g in lignes]
    return visuel(page, n, "textbox", x, y, w, h, objets={"general": [{"properties": {"paragraphs": paras}}]})


def carte(page, n, x, y, nom, libelle, accent=False):
    return visuel(page, n, "card", x, y, 240, 96, {"Values": [mes(nom)]},
                  objets={"labels": [{"properties": {"color": couleur(AMBRE if accent else PETROLE), "fontSize": lit("22D")}}],
                          "categoryLabels": [{"properties": {"show": lit("false")}}]},
                  conteneur={**titre(libelle, 10)})


def segment(page, n, x, y, col, libelle):
    return visuel(page, n, "slicer", x, y, 200, 64, {"Values": [champ("Sessions", col)]},
                  objets={"data": [{"properties": {"mode": lit("'Dropdown'")}}], "header": [{"properties": {"show": lit("false")}}]},
                  conteneur=titre(libelle, 9))


def entete(page, titre_page, sous_titre):
    return [texte(page, 1, 16, 8, 900, 64, [(titre_page, 20, PETROLE, True), (sous_titre, 10, GRIS, False)])]


PIED = ("Source : export GA4 anonymisé de la boutique Google Merchandise Store (BigQuery public), 01/11/2020-31/01/2021. "
        "« <Other> » et « (data deleted) » : valeurs masquées par Google, regroupées en « Non attribuable ».")


def pages():
    p1, p2, p3 = "performance", "entonnoir", "tracking"
    yield p1, "Performance digitale", [
        *entete(p1, "Performance digitale", "North Star : CA par session = taux de conversion × panier moyen"),
        segment(p1, 2, 852, 12, "appareil", "Appareil"), segment(p1, 3, 1064, 12, "canal", "Canal"),
        carte(p1, 4, 16, 88, "Sessions", "Sessions"), carte(p1, 5, 268, 88, "Taux de conversion", "Taux de conversion"),
        carte(p1, 6, 520, 88, "Panier moyen", "Panier moyen"), carte(p1, 7, 772, 88, "Chiffre d'affaires", "Chiffre d'affaires"),
        carte(p1, 8, 1024, 88, "CA par session", "★ CA par session (North Star)", accent=True),
        visuel(p1, 9, "lineChart", 16, 200, 760, 440,
               {"Category": [champ("Sessions", "semaine")], "Y": [mes("CA par session")]},
               objets={"dataPoint": [{"properties": {"fill": couleur(PETROLE)}}]},
               conteneur=titre("CA par session, par semaine")),
        visuel(p1, 10, "clusteredBarChart", 792, 200, 472, 440,
               {"Category": [champ("Sessions", "canal")], "Y": [mes("CA par session")]},
               objets={"labels": [{"properties": {"show": lit("true"), "color": couleur(GRIS), "labelPosition": lit("'OutsideEnd'")}}], "dataPoint": [{"properties": {"fill": couleur(PETROLE)}}]},
               conteneur=titre("CA par session, par canal"), tri=(mes("CA par session"), "Descending")),
        texte(p1, 11, 16, 652, 1248, 48, [(PIED, 8, GRIS, False)]),
    ]
    yield p2, "Entonnoir", [
        *entete(p2, "Entonnoir de conversion", "Période au tracking complet : 25/11/2020-31/01/2021 (add_to_cart absent avant, recette T15)"),
        segment(p2, 2, 852, 12, "appareil", "Appareil"), segment(p2, 3, 1064, 12, "canal", "Canal"),
        visuel(p2, 4, "funnel", 16, 88, 620, 552,
               {"Category": [champ("Étapes", "Étape")], "Y": [mes("Sessions à l'étape")]},
               objets={"dataPoint": [{"properties": {"fill": couleur(PETROLE)}}], "labels": [{"properties": {"show": lit("true")}}]},
               conteneur=titre("Sessions à chaque étape")),
        visuel(p2, 5, "tableEx", 652, 88, 612, 300,
               {"Values": [champ("Étapes", "Étape"), mes("Sessions à l'étape"), mes("Passage depuis l'étape précédente")]},
               objets={"total": [{"properties": {"totals": lit("false")}}]},
               conteneur=titre("Passage d'une étape à l'autre")),
        visuel(p2, 6, "clusteredBarChart", 652, 400, 612, 240,
               {"Category": [champ("Sessions", "type_entree")], "Y": [mes("Taux de conversion")]},
               objets={"labels": [{"properties": {"show": lit("true"), "color": couleur(GRIS), "labelPosition": lit("'OutsideEnd'")}}], "dataPoint": [{"properties": {"fill": couleur(AMBRE)}}]},
               conteneur=titre("Taux de conversion selon la page d'entrée"), tri=(mes("Taux de conversion"), "Descending")),
        texte(p2, 7, 16, 652, 1248, 48, [(PIED, 8, GRIS, False)]),
    ]
    yield p3, "Qualité du tracking", [
        *entete(p3, "Qualité du tracking", "Recette automatique de l'export contre le plan de taggage (tracking/recette.py)"),
        carte(p3, 2, 16, 88, "Contrôles KO", "Contrôles en échec", accent=True),
        carte(p3, 3, 268, 88, "Contrôles à vérifier", "Écarts à expliquer"),
        visuel(p3, 4, "tableEx", 16, 200, 1248, 440,
               {"Values": [champ("Recette", "Contrôle"), champ("Recette", "Statut"), champ("Recette", "Résultat"),
                           champ("Recette", "Règle du plan de taggage")]},
               conteneur=titre("Contrôles du tracking")),
        texte(p3, 5, 16, 652, 1248, 48, [(PIED, 8, GRIS, False)]),
    ]


def plateforme(type_, nom):
    return {"$schema": "https://developer.microsoft.com/json-schemas/fabric/gitIntegration/platformProperties/2.0.0/schema.json",
            "metadata": {"type": type_, "displayName": nom},
            "config": {"version": "2.0", "logicalId": str(uuid.UUID(hashlib.md5((type_ + nom).encode()).hexdigest()))}}


def ecrire_rapport(racine):
    r = racine / f"{NOM}.Report"
    if r.exists():
        shutil.rmtree(r)
    d = r / "definition"
    (d / "pages").mkdir(parents=True)
    res = r / "StaticResources"
    (res / "SharedResources" / "BaseThemes").mkdir(parents=True)
    (res / "RegisteredResources").mkdir(parents=True)
    shutil.copy(ICI / "theme" / "CY26SU07.json", res / "SharedResources" / "BaseThemes")
    shutil.copy(ICI / "theme" / "Portfolio_Data_Petrol_Ambre_v2.json", res / "RegisteredResources")
    j = lambda chemin, obj: chemin.write_text(json.dumps(obj, indent=2, ensure_ascii=False), encoding="utf-8")
    j(r / ".platform", plateforme("Report", NOM))
    j(r / "definition.pbir", {"$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definitionProperties/2.0.0/schema.json",
                              "version": "4.0", "datasetReference": {"byPath": {"path": f"../{NOM}.SemanticModel"}}})
    j(d / "version.json", {"$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/versionMetadata/1.0.0/schema.json",
                           "version": "2.0.0"})
    rv = {"visual": "2.11.0", "report": "3.4.0", "page": "2.3.1"}
    j(d / "report.json", {
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/report/3.3.0/schema.json",
        "themeCollection": {"baseTheme": {"name": "CY26SU07", "reportVersionAtImport": rv, "type": "SharedResources"},
                            "customTheme": {"name": "Portfolio_Data_Petrol_Ambre_v2.json", "reportVersionAtImport": rv,
                                            "type": "RegisteredResources"}},
        "resourcePackages": [
            {"name": "SharedResources", "type": "SharedResources",
             "items": [{"name": "CY26SU07", "path": "BaseThemes/CY26SU07.json", "type": "BaseTheme"}]},
            {"name": "RegisteredResources", "type": "RegisteredResources",
             "items": [{"name": "Portfolio_Data_Petrol_Ambre_v2.json", "path": "Portfolio_Data_Petrol_Ambre_v2.json", "type": "CustomTheme"}]}],
        "settings": {"useStylableVisualContainerHeader": True, "exportDataMode": "AllowSummarized",
                     "defaultDrillFilterOtherVisuals": True, "allowChangeFilterTypes": True, "useEnhancedTooltips": True,
                     "useDefaultAggregateDisplayName": True}})
    ordre = []
    for nom, affiche, visuels in pages():
        pid = gid("page", nom)
        ordre.append(pid)
        pd_ = d / "pages" / pid
        (pd_ / "visuals").mkdir(parents=True)
        j(pd_ / "page.json", {"$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/page/2.1.0/schema.json",
                              "name": pid, "displayName": affiche, "displayOption": "FitToPage", "height": 720, "width": 1280,
                              "objects": {"background": [{"properties": {"color": couleur("#F4F6F8"), "transparency": lit("0D")}}],
                                          "outspace": [{"properties": {"color": couleur("#F4F6F8")}}]}})
        for vid, contenu in visuels:
            (pd_ / "visuals" / vid).mkdir()
            j(pd_ / "visuals" / vid / "visual.json", contenu)
    j(d / "pages" / "pages.json", {"$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/pagesMetadata/1.1.0/schema.json",
                                   "pageOrder": ordre, "activePageName": ordre[PAGE_ACTIVE]})
    j(racine / f"{NOM}.pbip", {"$schema": "https://developer.microsoft.com/json-schemas/fabric/pbip/pbipProperties/1.0.0/schema.json",
                               "version": "1.0", "artifacts": [{"report": {"path": f"{NOM}.Report"}}],
                               "settings": {"enableAutoRecovery": True}})


if __name__ == "__main__":
    dossier = sys.argv[1] if len(sys.argv) > 1 else DOSSIER_NEUTRE
    PAGE_ACTIVE = int(sys.argv[2]) if len(sys.argv) > 2 else 0
    ecrire_modele(ICI, dossier)
    ecrire_rapport(ICI)
    print(f"{NOM}.pbip généré (Dossier = {'chemin neutre' if dossier == DOSSIER_NEUTRE else 'chemin local'})")
