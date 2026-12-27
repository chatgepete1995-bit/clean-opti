"""Suivi des tâches ménagères à deux. Lancement : streamlit run Clean_Opti.py"""
import sqlite3
from contextlib import closing
from datetime import date, datetime, timedelta
from html import escape
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

DB = Path(__file__).with_name("menage.db")
ALTERNANCE = "En alternance"

# (tâche, fréquence en jours, durée estimée en minutes)
CATALOGUE = {
    "Cuisine": [("Faire la vaisselle", 1, 15), ("Nettoyer plan de travail et plaques", 2, 10),
                ("Nettoyer le frigo", 30, 30), ("Nettoyer le four", 60, 30)],
    "Salle de bain et WC": [("Nettoyer les WC", 7, 10), ("Nettoyer douche ou baignoire", 7, 20),
                            ("Nettoyer lavabo et miroir", 7, 10)],
    "Sols": [("Passer l'aspirateur", 7, 20), ("Laver les sols", 14, 25)],
    "Linge": [("Lancer et étendre une lessive", 4, 15), ("Plier et ranger le linge", 4, 20),
              ("Changer les draps", 14, 15)],
    "Pièces de vie": [("Ranger le salon", 2, 10), ("Dépoussiérer les meubles", 14, 20),
                      ("Laver les vitres", 90, 45)],
    "Courses et déchets": [("Faire les courses", 7, 60), ("Sortir les poubelles", 3, 5),
                           ("Trier le recyclage", 7, 10)],
}


ICONES = {"Cuisine": "🍽️", "Salle de bain et WC": "🚿", "Sols": "🧽", "Linge": "🧺",
          "Pièces de vie": "🛋️", "Courses et déchets": "🛒"}


def hm(minutes):
    """65 -> '1h05min'"""
    if pd.isna(minutes):
        return "–"
    total = int(round(abs(minutes)))
    h, m = divmod(total, 60)
    signe = "-" if minutes < 0 and total else ""
    return signe + (f"{h}h{m:02d}min" if h else f"{m}min")


def axe_duree(fig, maxi, axe="y"):
    """Graduations et infobulles en heures et minutes."""
    pas = next((p for p in (1, 5, 10, 15, 30, 60, 120, 300, 600, 1200) if maxi / p <= 6), 3000)
    vals = list(range(0, int(maxi) + pas, pas))
    fig.update_layout(**{f"{axe}axis": dict(tickmode="array", tickvals=vals, title=None,
                                           ticktext=[hm(v) for v in vals])})
    cat = "x" if axe == "y" else "y"
    fig.update_traces(hovertemplate="%{" + cat + "}<br>%{customdata[0]}")
    return fig


# ---------- Base de données ----------
def sql(requete, params=()):
    with closing(sqlite3.connect(DB)) as con, con:
        con.row_factory = sqlite3.Row
        return [dict(r) for r in con.execute(requete, params).fetchall()]


def init_db():
    sql("CREATE TABLE IF NOT EXISTS personnes (id INTEGER PRIMARY KEY, nom TEXT)")
    # responsable : 0 = alternance, 1 ou 2 = personne
    sql("""CREATE TABLE IF NOT EXISTS taches (id INTEGER PRIMARY KEY AUTOINCREMENT,
           nom TEXT, categorie TEXT, frequence INTEGER, estime REAL,
           responsable INTEGER, debut TEXT)""")
    sql("""CREATE TABLE IF NOT EXISTS realisations (id INTEGER PRIMARY KEY AUTOINCREMENT,
           tache_id INTEGER, tache TEXT, categorie TEXT, personne INTEGER,
           jour TEXT, minutes REAL, estime REAL)""")
    sql("CREATE TABLE IF NOT EXISTS chronos (tache_id INTEGER PRIMARY KEY, personne INTEGER, depart TEXT)")
    # Mise à jour d'une base existante, sans perte de données
    for table, col in (("taches", "penibilite INTEGER DEFAULT 2"), ("realisations", "points REAL"),
                       ("chronos", "cumul REAL DEFAULT 0")):
        if col.split()[0] not in [c["name"] for c in sql(f"PRAGMA table_info({table})")]:
            sql(f"ALTER TABLE {table} ADD COLUMN {col}")
    sql("UPDATE realisations SET points = estime * 1.5 WHERE points IS NULL")


def ajouter_tache(nom, categorie, frequence, estime, responsable=0, penibilite=2):
    sql("INSERT INTO taches (nom, categorie, frequence, estime, responsable, debut, penibilite) VALUES (?,?,?,?,?,?,?)",
        (nom, categorie, frequence, estime, responsable, date.today().isoformat(), penibilite))


def enregistrer(t, personne, jour, minutes):
    sql("""INSERT INTO realisations (tache_id, tache, categorie, personne, jour, minutes, estime, points)
           VALUES (?,?,?,?,?,?,?,?)""",
        (t["id"], t["nom"], t["categorie"], personne, jour.isoformat(), round(minutes, 1), t["estime"],
         t["estime"] * (1 + (t["penibilite"] - 1) / 2)))
    st.session_state.message = f"{t['nom']} enregistrée : {hm(minutes)}"


def planning():
    """Tâches avec prochaine échéance et personne dont c'est le tour."""
    taches = sql("SELECT * FROM taches")
    for t in taches:
        dernier = sql("SELECT jour, personne FROM realisations WHERE tache_id=? ORDER BY jour DESC, id DESC LIMIT 1",
                      (t["id"],))
        if dernier:
            t["echeance"] = date.fromisoformat(dernier[0]["jour"]) + timedelta(days=t["frequence"])
            suivant = 3 - dernier[0]["personne"]
        else:
            t["echeance"] = date.fromisoformat(t["debut"])
            suivant = 1
        t["tour"] = t["responsable"] or suivant
    return sorted(taches, key=lambda t: (t["echeance"], t["nom"]))


# ---------- Interface ----------
st.set_page_config(page_title="Clean Opti - Partage Equitable", page_icon="🧹", layout="wide")
# Réduit l'espace vide en haut de la page
st.html("""<style>
[data-testid="stHeader"] { background: transparent; }
[data-testid="stMainBlockContainer"] { padding-top: 2rem; }
h1 { padding-top: 0 !important; font-size: 2.2rem !important; }
</style>""")
init_db()
if "message" in st.session_state:
    st.toast(st.session_state.pop("message"), icon="✅")

noms = {r["id"]: r["nom"] for r in sql("SELECT * FROM personnes")}
with st.sidebar:
    st.header("Qui fait le ménage ?")
    n1 = st.text_input("Personne 1", noms.get(1, "")).strip()
    n2 = st.text_input("Personne 2", noms.get(2, "")).strip()
    if st.button("Enregistrer les noms"):
        if not n1 or not n2 or n1 == n2 or ALTERNANCE in (n1, n2):
            st.error("Saisissez deux prénoms différents.")
        else:
            for i, n in ((1, n1), (2, n2)):
                sql("INSERT OR REPLACE INTO personnes VALUES (?,?)", (i, n))
            st.rerun()

st.title("Clean Opti - Partage Equitable 🧹")
if len(noms) < 2:
    st.info("Commencez par saisir vos deux prénoms dans le menu de gauche.")
    st.stop()

choix_resp = {ALTERNANCE: 0, noms[1]: 1, noms[2]: 2}
nom_resp = {v: k for k, v in choix_resp.items()}
onglet_jour, onglet_plan, onglet_stats, onglet_histo = st.tabs(
    ["À faire", "Planning", "Analyses", "Historique"])


def secondes(c):
    encours = (datetime.now() - datetime.fromisoformat(c["depart"])).total_seconds() if c["depart"] else 0
    return c["cumul"] + encours


@st.fragment(run_every=1)
def afficher_chrono(c):
    n = int(secondes(c))
    st.metric("Temps écoulé" if c["depart"] else "En pause", f"{n // 3600:02d}:{n % 3600 // 60:02d}:{n % 60:02d}")


def carte_tache(t, en_cours):
    titre = f"**{t['nom']}** : {noms[t['tour']]}, {hm(t['estime'])}"
    if t["echeance"] != date.today():
        titre += f" ({t['echeance']:%d/%m})"
    with st.expander(titre + (" ⏱️" if en_cours else ""), expanded=bool(en_cours)):
        qui = st.radio("Réalisée par", [1, 2], index=(en_cours or {"personne": t["tour"]})["personne"] - 1,
                       format_func=noms.get, horizontal=True, key=f"qui{t['id']}")
        chrono, manuel = st.tabs(["Chronomètre", "Saisie manuelle"])
        with chrono:
            if en_cours:
                afficher_chrono(en_cours)
                c1, c2, c3 = st.columns(3)
                if c1.button("Mettre en pause" if en_cours["depart"] else "Reprendre", key=f"pause{t['id']}"):
                    sql("UPDATE chronos SET cumul=?, depart=? WHERE tache_id=?",
                        (secondes(en_cours), "" if en_cours["depart"] else datetime.now().isoformat(), t["id"]))
                    st.rerun()
                if c2.button("Arrêter et enregistrer", key=f"stop{t['id']}", type="primary"):
                    enregistrer(t, qui, date.today(), secondes(en_cours) / 60)
                    sql("DELETE FROM chronos WHERE tache_id=?", (t["id"],))
                    st.rerun()
                if c3.button("Annuler le chrono", key=f"annul{t['id']}"):
                    sql("DELETE FROM chronos WHERE tache_id=?", (t["id"],))
                    st.rerun()
            elif st.button("Démarrer le chrono", key=f"go{t['id']}", type="primary"):
                sql("INSERT OR REPLACE INTO chronos (tache_id, personne, depart) VALUES (?,?,?)",
                    (t["id"], qui, datetime.now().isoformat()))
                st.rerun()
        with manuel:
            c1, c2, c3 = st.columns(3)
            h, m = divmod(int(round(t["estime"])), 60)
            heures = c1.number_input("Heures", 0, 12, h, key=f"h{t['id']}")
            mins = c2.number_input("Minutes", 0, 59, m, key=f"m{t['id']}")
            jour = c3.date_input("Date", date.today(), max_value=date.today(),
                                 format="DD/MM/YYYY", key=f"jour{t['id']}")
            if st.button("Enregistrer ce temps", key=f"man{t['id']}",
                         disabled=bool(en_cours) or heures * 60 + mins == 0):
                enregistrer(t, qui, jour, heures * 60 + mins)
                st.rerun()


with onglet_jour:
    aujourd_hui = date.today()
    taches = planning()
    chronos = {c["tache_id"]: c for c in sql("SELECT * FROM chronos")}
    c1, c2 = st.columns(2)
    filtre = c1.segmented_control("Tâches de", ["Nous deux", noms[1], noms[2]], default="Nous deux")
    horizon = c2.slider("Jours à venir affichés", 0, 30, 7)
    # Le filtre s'applique aux indicateurs et à la liste
    selection_taches = [t for t in taches if filtre in (None, "Nous deux", noms[t["tour"]])]

    dues = [t for t in selection_taches if t["echeance"] <= aujourd_hui]
    cols = st.columns(3)
    cols[0].metric("En retard", sum(t["echeance"] < aujourd_hui for t in dues), border=True)
    cols[1].metric("Pour aujourd'hui", sum(t["echeance"] == aujourd_hui for t in dues), border=True)
    cols[2].metric("Temps estimé à faire", hm(sum(t["estime"] for t in dues)), border=True)

    visibles = [t for t in selection_taches
                if t["id"] in chronos or t["echeance"] <= aujourd_hui + timedelta(days=horizon)]
    if not visibles:
        st.success("Rien à faire ici. Si le planning est vide, ajoutez des tâches dans l'onglet Planning.")
    groupes = (("🔴 En retard", lambda e: e < aujourd_hui), ("🟠 Aujourd'hui", lambda e: e == aujourd_hui),
               ("🟢 À venir", lambda e: e > aujourd_hui))
    for libelle, test in groupes:
        groupe = [t for t in visibles if test(t["echeance"])]
        if groupe:
            st.subheader(f"{libelle} ({len(groupe)})")
            # Catégories dans l'ordre du catalogue, les autres à la fin
            ordre = list(CATALOGUE)
            categories = sorted({t["categorie"] for t in groupe},
                                key=lambda c: (ordre.index(c) if c in ordre else len(ordre), c))
            for cat in categories:
                taches_cat = [t for t in groupe if t["categorie"] == cat]
                total = hm(sum(t["estime"] for t in taches_cat))
                st.markdown(f"#### {ICONES.get(cat, '🧹')} {cat} ({len(taches_cat)} tâche{'s' if len(taches_cat) > 1 else ''}, {total})")
                for t in taches_cat:
                    carte_tache(t, chronos.get(t["id"]))

with onglet_plan:
    st.subheader("Ajouter des tâches proposées")
    existantes = {t["nom"] for t in sql("SELECT nom FROM taches")}
    proposees = {f"{cat} : {nom} (tous les {f} j, {m} min)": (nom, cat, f, m)
                 for cat, liste in CATALOGUE.items() for nom, f, m in liste if nom not in existantes}
    tout = st.checkbox("Tout sélectionner")
    selection = st.multiselect("Catalogue", list(proposees), default=list(proposees) if tout else [])
    if st.button("Ajouter au planning", disabled=not selection):
        for s in selection:
            ajouter_tache(*proposees[s])
        st.rerun()

    st.subheader("Votre planning")
    st.caption("Modifiez les cases, ajoutez une ligne en bas ou supprimez-en, puis enregistrez.")
    colonnes = ["id", "nom", "categorie", "frequence", "estime", "penibilite", "responsable", "echeance"]
    df = pd.DataFrame(planning(), columns=colonnes)
    df["responsable"] = df["responsable"].map(nom_resp)
    df = df.astype({"id": "Int64", "nom": "string", "categorie": "string", "frequence": "Int64",
                    "estime": "float", "penibilite": "Int64", "responsable": "string"})
    df["echeance"] = pd.to_datetime(df["echeance"])
    version = st.session_state.get("version", 0)
    edite = st.data_editor(
        df, num_rows="dynamic", hide_index=True, key=f"editeur{version}",
        column_config={
            "id": None,
            "nom": st.column_config.TextColumn("Tâche", required=True),
            "categorie": st.column_config.SelectboxColumn(
                "Catégorie", options=[*CATALOGUE, "Divers"], default="Divers", required=True),
            "frequence": st.column_config.NumberColumn("Tous les (j)", min_value=1, step=1, default=7, required=True),
            "estime": st.column_config.NumberColumn("Estimé (min)", min_value=1, default=15, required=True),
            "penibilite": st.column_config.NumberColumn(
                "Pénibilité (1 à 3)", min_value=1, max_value=3, step=1, default=2, required=True),
            "responsable": st.column_config.SelectboxColumn(
                "Responsable", options=list(choix_resp), default=ALTERNANCE, required=True),
            "echeance": st.column_config.DateColumn("Prochaine fois", format="DD/MM/YYYY", disabled=True),
        })
    if st.button("Enregistrer le planning", type="primary"):
        gardes = set(edite["id"].dropna().astype(int))
        for i in set(df["id"].dropna().astype(int)) - gardes:
            sql("DELETE FROM taches WHERE id=?", (int(i),))
            sql("DELETE FROM chronos WHERE tache_id=?", (int(i),))
        for r in edite.dropna(subset=["nom"]).to_dict("records"):
            valeurs = (r["nom"], r["categorie"], int(r["frequence"]), float(r["estime"]),
                       choix_resp[r["responsable"]], int(r["penibilite"]))
            if pd.isna(r["id"]):
                ajouter_tache(*valeurs)
            else:
                sql("UPDATE taches SET nom=?, categorie=?, frequence=?, estime=?, responsable=?, penibilite=? WHERE id=?",
                    (*valeurs, int(r["id"])))
        st.session_state.version = version + 1
        st.rerun()

histo = pd.DataFrame(sql("""SELECT r.id, COALESCE(t.nom, r.tache) AS tache,
    COALESCE(t.categorie, r.categorie) AS categorie, r.personne, r.jour, r.minutes, r.estime, r.points
    FROM realisations r LEFT JOIN taches t ON t.id = r.tache_id ORDER BY r.jour DESC, r.id DESC"""))
if not histo.empty:
    histo["jour"] = pd.to_datetime(histo["jour"])
    histo["personne"] = histo["personne"].map(noms)

with onglet_stats:
    passe, futur = st.tabs(["Réalisé (passé)", "Planification (à venir)"])

with passe:
    if histo.empty:
        st.info("Les graphiques apparaîtront après votre première tâche enregistrée.")
    else:
        reel = st.toggle("Temps réels", value=True, help="Désactivez pour analyser les temps estimés.")
        st.caption(f"Les analyses ci-dessous portent sur les temps {'réels' if reel else 'estimés'}.")
        base = histo if reel else histo.assign(minutes=histo["estime"])
        periodes = {"7 derniers jours": 7, "30 derniers jours": 30, "12 derniers mois": 365, "Tout": None}
        jours = periodes[st.selectbox("Période", list(periodes), index=1)]
        d = base if jours is None else base[base["jour"].dt.date > date.today() - timedelta(days=jours)]
        if d.empty:
            st.info("Aucune tâche sur cette période. Choisissez une période plus longue.")
        else:
            couleurs = {noms[1]: "#0F766E", noms[2]: "#E0A100"}
            commun = {"color": "personne", "color_discrete_map": couleurs,
                      "category_orders": {"personne": [noms[1], noms[2]]},
                      "labels": {"personne": "Personne", "categorie": "Catégorie", "tache": "Tâche"}}
            prec = None
            if jours:
                fin = date.today() - timedelta(days=jours)
                prec = base[(base["jour"].dt.date <= fin) & (base["jour"].dt.date > fin - timedelta(days=jours))]
            points = {n: d.loc[d["personne"] == n, "points"].sum() for n in noms.values()}
            for col, n in zip(st.columns(2), noms.values()):
                m = d.loc[d["personne"] == n, "minutes"]
                delta = None
                if prec is not None and not prec.empty:
                    delta = m.sum() - prec.loc[prec['personne'] == n, 'minutes'].sum()
                    delta = ("+" if delta > 0 else "") + hm(delta) + " vs période précédente"
                col.metric(n, hm(m.sum()), delta, delta_color="off", border=True)
                col.write(f"{len(m)} tâches, {points[n]:.0f} points")
                if reel:
                    ecart = m.sum() - d.loc[d["personne"] == n, "estime"].sum()
                    col.write(f"Écart avec l'estimé : {'+' if ecart >= 0.5 else ''}{hm(ecart)}")
            part = points[noms[1]] / sum(points.values())
            # Barre aux couleurs de chaque personne (mêmes que les graphiques)
            legende = "".join(
                f'<span style="margin-right:1.5rem"><span style="display:inline-block;width:.8rem;height:.8rem;'
                f'background:{couleurs[n]};margin-right:.4rem"></span>{escape(n)} {p:.0%}</span>'
                for n, p in ((noms[1], part), (noms[2], 1 - part)))
            st.markdown(
                f'<div>Équilibre des points</div><div>{legende}</div>'
                f'<div style="display:flex;height:.8rem;border-radius:.4rem;overflow:hidden;margin:.4rem 0">'
                f'<div style="width:{part:.2%};background:{couleurs[noms[1]]}"></div>'
                f'<div style="width:{1 - part:.2%};background:{couleurs[noms[2]]}"></div></div>',
                unsafe_allow_html=True)
            st.caption("Points = durée estimée, multipliée par 1, 1,5 ou 2 selon la pénibilité. "
                       "Aller lentement ne rapporte donc pas plus.")

            def resume(cles, calcul="sum"):
                g = d.groupby(cles, as_index=False)["minutes"].agg(calcul)
                g["duree"] = g["minutes"].map(hm)
                return g

            gauche, droite = st.columns(2)
            camembert = px.pie(resume(["personne"]), names="personne", values="minutes", hole=0.5,
                               custom_data=["duree"], title="Répartition du temps", **commun)
            camembert.update_traces(hovertemplate="%{label}<br>%{customdata[0]}", sort=False)
            camembert.update_layout(legend_title_text="Personne")
            gauche.plotly_chart(camembert)
            g = resume(["categorie", "personne"])
            droite.plotly_chart(axe_duree(px.bar(g, x="categorie", y="minutes", barmode="group",
                                                 custom_data=["duree"], title="Temps par catégorie", **commun),
                                          g["minutes"].max()))

            d = d.assign(semaine=d["jour"].dt.to_period("W").dt.start_time)
            g = resume(["semaine", "personne"])
            fig = axe_duree(px.bar(g, x="semaine", y="minutes", barmode="group", custom_data=["duree"],
                                   title="Évolution par semaine", **commun), g["minutes"].max())
            fig.update_xaxes(tickformat="%d/%m", title="Semaine du")
            st.plotly_chart(fig)

            st.subheader("Durée moyenne par tâche")
            g = resume(["tache", "personne"], "mean")
            st.plotly_chart(axe_duree(px.bar(g, x="minutes", y="tache", orientation="h", barmode="group",
                                             custom_data=["duree"], height=200 + 45 * g["tache"].nunique(),
                                             **commun), g["minutes"].max(), "x"))
            tableau = d.pivot_table(index="tache", columns="personne", values="minutes", aggfunc="mean")
            tableau["Estimation"] = d.groupby("tache")["estime"].mean()
            affichage = tableau.apply(lambda c: c.map(hm))
            if reel:
                ecarts = d.assign(ecart=d["minutes"] - d["estime"]).groupby("tache")["ecart"].mean()
                affichage["Écart moyen"] = ecarts.map(lambda v: ("+" if v >= 0.5 else "") + hm(v))
            else:
                affichage = affichage[["Estimation"]]
            st.dataframe(affichage)

def projection(jours):
    """Simule le planning : chaque tâche est supposée faite à son échéance."""
    lignes, debut = [], date.today()
    for t in planning():
        jour, qui = max(t["echeance"], debut), t["tour"]
        while jour < debut + timedelta(days=jours):
            lignes.append({"tache": t["nom"], "categorie": t["categorie"], "personne": noms[qui],
                           "minutes": t["estime"], "points": t["estime"] * (1 + (t["penibilite"] - 1) / 2),
                           "semaine": jour - timedelta(days=jour.weekday()),
                           "mode": "En alternance" if not t["responsable"] else "Attribuée"})
            jour += timedelta(days=max(int(t["frequence"]), 1))
            qui = t["responsable"] or 3 - qui
    return pd.DataFrame(lignes)


with futur:
    horizons = {"7 prochains jours": 7, "30 prochains jours": 30, "90 prochains jours": 90}
    p = projection(horizons[st.selectbox("Horizon", list(horizons), index=1)])
    if p.empty:
        st.info("Aucune tâche prévue. Ajoutez des tâches dans l'onglet Planning.")
    else:
        ordre = [noms[1], noms[2]]
        couleurs = {noms[1]: "#0F766E", noms[2]: "#E0A100"}
        commun = {"color": "personne", "color_discrete_map": couleurs,
                  "category_orders": {"personne": ordre},
                  "labels": {"personne": "Personne", "categorie": "Catégorie"}}
        par_pers = p.groupby("personne")[["minutes", "points"]].sum().reindex(ordre, fill_value=0)
        parts = par_pers["points"] / par_pers["points"].sum()
        for col, n in zip(st.columns(2), ordre):
            col.metric(n, hm(par_pers.loc[n, "minutes"]), border=True)
            col.write(f"{(p['personne'] == n).sum()} tâches, {par_pers.loc[n, 'points']:.0f} points, "
                      f"{parts[n]:.0%} de la charge")
        st.markdown('<div style="display:flex;height:.8rem;border-radius:.4rem;overflow:hidden">' + "".join(
            f'<div style="width:{parts[n]:.2%};background:{couleurs[n]}"></div>' for n in ordre) + "</div>",
            unsafe_allow_html=True)

        lourd = parts.idxmax()
        if parts.max() <= 0.55:
            st.success(f"Planification équitable : {parts.max():.0%} / {parts.min():.0%} des points.")
        else:
            ecart = par_pers["points"].max() - par_pers["points"].min()
            st.warning(f"Planification déséquilibrée : {lourd} a {ecart:.0f} points de plus.")
            fixes = p[(p["personne"] == lourd) & (p["mode"] == "Attribuée")]
            if not fixes.empty:
                top = fixes.groupby("tache")["points"].sum().nlargest(3).index
                st.write(f"Pistes : confier à l'autre, ou mettre en alternance : {', '.join(top)}.")
        st.caption("Projection en temps estimés, en supposant chaque tâche faite à la date prévue. "
                   "Les retards comptent à partir d'aujourd'hui. Équitable : au plus 55 % des points pour une personne.")

        def cumul(cles):
            g = p.groupby(cles, as_index=False)["minutes"].sum()
            g["duree"] = g["minutes"].map(hm)
            return g

        for cles, x, titre in ((["categorie", "personne"], "categorie", "Charge prévue par catégorie"),
                               (["semaine", "personne"], "semaine", "Charge prévue par semaine")):
            g = cumul(cles)
            fig = axe_duree(px.bar(g, x=x, y="minutes", barmode="group", custom_data=["duree"],
                                   title=titre, **commun), g["minutes"].max())
            if x == "semaine":
                fig.update_xaxes(tickformat="%d/%m", title="Semaine du")
            st.plotly_chart(fig)

        st.subheader("Détail par tâche")
        detail = p.pivot_table(index=["tache", "mode"], columns="personne", values="minutes",
                               aggfunc="sum", fill_value=0).reindex(columns=ordre, fill_value=0)
        st.dataframe(detail.apply(lambda c: c.map(hm)).reset_index(), hide_index=True,
                     column_config={"tache": "Tâche", "mode": "Attribution"})

with onglet_histo:
    if histo.empty:
        st.info("Aucune tâche enregistrée pour le moment.")
    else:
        vue = histo[["id", "jour", "tache", "categorie", "personne", "minutes", "estime", "points"]]
        vue = vue.assign(duree=vue["minutes"].map(hm), prevu=vue["estime"].map(hm))
        st.dataframe(vue, hide_index=True,
                     column_order=["id", "jour", "tache", "categorie", "personne", "duree", "prevu", "points"],
                     column_config={"jour": st.column_config.DateColumn("Date", format="DD/MM/YYYY"),
                                    "tache": "Tâche", "categorie": "Catégorie", "personne": "Personne",
                                    "duree": "Durée", "prevu": "Estimé", "points": "Points"})
        st.download_button("Télécharger en CSV", vue.to_csv(index=False).encode("utf-8-sig"),
                           "historique_menage.csv", "text/csv")
        a_supprimer = st.selectbox("Corriger une erreur : saisie à supprimer (id)", histo["id"])
        if st.button("Supprimer la saisie"):
            sql("DELETE FROM realisations WHERE id=?", (int(a_supprimer),))
            st.rerun()
