import html, json
from pathlib import Path
import pandas as pd
import streamlit as st

FICHIER = Path(__file__).parent / "data.json"
CLASSES = ["PE2", "CP1", "CP2", "CE1", "CE2", "CM1", "CM2"]
CHAMPS = ["id", "Nom", "Prénom", "Sexe", "Date Naissance", "Classe", "Nom Tuteur", "Téléphone Tuteur"]
TRIM = ["T1", "T2", "T3"]

st.set_page_config(page_title="École Hadja Marie", page_icon="🏫", layout="wide")

def cycle(classe):
    return "CP" if classe in ("PE2", "CP1", "CP2") else "CE" if str(classe).startswith("CE") else "CM"

def charger():
    return json.loads(FICHIER.read_text(encoding="utf-8"))

def sauver(d):
    FICHIER.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    st.session_state.version = st.session_state.get("version", 0) + 1
    st.session_state.message = "Enregistré ✅"
    st.rerun()

def moyenne(valeurs):
    v = [x for x in valeurs if x is not None]
    return sum(v) / len(v) if v else None

def moy_trim(d, eleve, t):
    notes = d["notes"].get(eleve["id"], {}).get(t, {})
    paires = [(notes[m["id"]], m["coef"]) for m in d["matieres"][cycle(eleve["Classe"])] if m["id"] in notes]
    total = sum(c for _, c in paires)
    return sum(n * c for n, c in paires) / total if total else None

def resultats(d):
    lignes = []
    for e in d["eleves"]:
        m = moyenne([moy_trim(d, e, t) for t in TRIM])
        dec = "—" if m is None else "ADMIS" if m >= d["seuils"]["admis"] - 1e-9 else "REPECHÉ" if m >= d["seuils"]["repeche"] - 1e-9 else "REDOUBLE"
        lignes.append({"ID": e["id"], "Élève": f'{e["Nom"]} {e["Prénom"]}', "Classe": e["Classe"], "Moyenne": m, "Décision": dec})
    r = pd.DataFrame(lignes, columns=["ID", "Élève", "Classe", "Moyenne", "Décision"])
    r["Moyenne"] = pd.to_numeric(r["Moyenne"])
    # Comme dans Excel : rang sur l'ensemble de l'école
    r["Rang"] = r["Moyenne"].round(6).rank(ascending=False, method="min").astype("Int64")
    return r

def tableau_de_bord(d):
    st.header("Tableau de Bord")
    r = resultats(d)
    notes = r.dropna(subset=["Moyenne"])
    c = st.columns(4)
    c[0].metric("Effectif total", len(r))
    c[1].metric("Moyenne générale", f"{notes.Moyenne.mean():.2f}" if len(notes) else "—")
    c[2].metric("Taux de réussite", f"{(notes['Décision'] == 'ADMIS').mean() * 100:.0f} %" if len(notes) else "—")
    c[3].metric("Meilleure moyenne", f"{notes.Moyenne.max():.2f}" if len(notes) else "—")
    a, b = st.columns(2)
    a.subheader("Répartition des décisions")
    a.bar_chart(notes["Décision"].value_counts())
    par_matiere = {}
    for e in d["eleves"]:
        for m in d["matieres"][cycle(e["Classe"])]:
            for t in TRIM:
                n = d["notes"].get(e["id"], {}).get(t, {}).get(m["id"])
                if n is not None:
                    par_matiere.setdefault(m["nom"], []).append(n)
    b.subheader("Moyenne par matière")
    b.bar_chart(pd.Series({k: moyenne(v) for k, v in par_matiere.items()}, dtype=float))
    st.dataframe(r.sort_values("Rang"), hide_index=True, width="stretch")

def liste_eleves(d):
    st.header("Liste des Élèves")
    st.caption("Ajoutez une ligne en bas du tableau, modifiez une cellule ou supprimez une ligne, puis enregistrez.")
    df = st.data_editor(
        pd.DataFrame(d["eleves"], columns=CHAMPS), num_rows="dynamic", hide_index=True, width="stretch",
        key=f"eleves{st.session_state.get('version', 0)}",
        column_config={"id": st.column_config.TextColumn("ID Élève", disabled=True),
                       "Sexe": st.column_config.SelectboxColumn(options=["M", "F"]),
                       "Classe": st.column_config.SelectboxColumn(options=CLASSES, required=True)})
    if st.button("💾 Enregistrer les élèves", type="primary"):
        lignes = df.fillna("").to_dict("records")
        if any(not str(e["Nom"]).strip() or not e["Classe"] for e in lignes):
            st.error("Chaque élève doit avoir un nom et une classe.")
            return
        dernier = d.get("dernier_id", 0)
        for e in lignes:
            if not e["id"]:
                dernier += 1
                e["id"] = f"ELV-{dernier:03d}"
        d["dernier_id"], d["eleves"] = dernier, lignes
        d["notes"] = {e["id"]: d["notes"].get(e["id"], {}) for e in lignes}
        sauver(d)

def saisie_notes(d):
    st.header("Saisie des Notes (sur 10)")
    a, b = st.columns(2)
    classe = a.selectbox("Classe", CLASSES, index=CLASSES.index("CM2"))
    t = b.selectbox("Trimestre", TRIM)
    eleves = [e for e in d["eleves"] if e["Classe"] == classe]
    if not eleves:
        st.info("Aucun élève dans cette classe.")
        return
    mats = d["matieres"][cycle(classe)]
    df = pd.DataFrame([{"Élève": f'{e["id"]} - {e["Nom"]} {e["Prénom"]}',
                        **{m["id"]: d["notes"].get(e["id"], {}).get(t, {}).get(m["id"]) for m in mats}} for e in eleves])
    for m in mats:
        df[m["id"]] = pd.to_numeric(df[m["id"]])
    config = {m["id"]: st.column_config.NumberColumn(m["nom"], min_value=0.0, max_value=10.0, step=0.25) for m in mats}
    saisie = st.data_editor(df, column_config=config, disabled=["Élève"], hide_index=True, width="stretch",
                            key=f"notes{classe}{t}{st.session_state.get('version', 0)}")
    st.caption("Enregistrez avant de changer de classe, de trimestre ou de page.")
    if st.button("💾 Enregistrer les notes", type="primary"):
        for e, ligne in zip(eleves, saisie.to_dict("records")):
            d["notes"].setdefault(e["id"], {})[t] = {m["id"]: float(ligne[m["id"]]) for m in mats if pd.notna(ligne[m["id"]])}
        sauver(d)

def bulletin(d):
    st.header("Bulletin de Note")
    if not d["eleves"]:
        st.info("Aucun élève.")
        return
    noms = {e["id"]: f'{e["id"]} - {e["Nom"]} {e["Prénom"]}' for e in d["eleves"]}
    choix = st.selectbox("Sélectionner l'élève", list(noms), format_func=noms.get)
    e = next(x for x in d["eleves"] if x["id"] == choix)
    r = resultats(d).set_index("ID").loc[choix]
    fmt = lambda x: "—" if x is None or pd.isna(x) else f"{x:.2f}"
    lignes = []
    for m in d["matieres"][cycle(e["Classe"])]:
        n = [d["notes"].get(choix, {}).get(t, {}).get(m["id"]) for t in TRIM]
        g = moyenne(n)
        obs = "—" if g is None else "Très Bien" if g >= 7 else "Moyen" if g >= 5 else "Insuffisant"
        lignes.append([m["nom"], m["coef"], *map(fmt, n), fmt(g), obs])
    lignes.append(["Moyenne", "", *[fmt(moy_trim(d, e, t)) for t in TRIM], fmt(r["Moyenne"]), ""])
    table = pd.DataFrame(lignes, columns=["Matière", "Coef", "1er Trim.", "2e Trim.", "3e Trim.", "Moyenne", "Observation"]).astype(str)
    rang = "—" if pd.isna(r["Rang"]) else r["Rang"]
    page = f"""<!doctype html><meta charset="utf-8"><style>body{{font-family:Arial;margin:30px}}
h2,h3,p.c{{text-align:center;margin:4px}}table{{width:100%;border-collapse:collapse;margin:16px 0}}
td,th{{border:1px solid #333;padding:5px}}</style>
<p class="c">REPUBLIQUE DE GUINEE<br>Travail - Justice - Solidarité<br>MEN-A | IRE: KINDIA | DPE: DUBRÉKA | DSEE: SAMATRAN</p>
<h2>GROUPE SCOLAIRE HADJA MARIE</h2><h3>CARNET DE CORRESPONDANCE &amp; BULLETIN DE NOTES</h3>
<p><b>ID :</b> {html.escape(choix)} &nbsp; <b>Élève :</b> {html.escape(e["Nom"] + " " + e["Prénom"])} &nbsp; <b>Classe :</b> {e["Classe"]}</p>
{table.to_html(index=False)}
<p><b>Moyenne annuelle :</b> {fmt(r["Moyenne"])} / 10 &nbsp; <b>Rang :</b> {rang} &nbsp; <b>Décision :</b> {r["Décision"]}</p>
<p><br>Le Maître &emsp;&emsp;&emsp; Le Directeur &emsp;&emsp;&emsp; Le Parent</p>"""
    st.write(f'**Classe :** {e["Classe"]} | **Moyenne :** {fmt(r["Moyenne"])} | **Rang :** {rang} | **Décision :** {r["Décision"]}')
    st.dataframe(table, hide_index=True, width="stretch")
    st.download_button("🖨️ Télécharger le bulletin (ouvrir puis Ctrl+P)", page, f"bulletin_{choix}.html", "text/html")

def parametres(d):
    st.header("Paramètres & Coefficients")
    v = st.session_state.get("version", 0)
    tables = {}
    for col, (c, titre) in zip(st.columns(3), [("CP", "CP1 et PE2 (et CP2)"), ("CE", "CE1 et CE2"), ("CM", "CM1 et CM2")]):
        col.subheader(titre)
        tables[c] = col.data_editor(
            pd.DataFrame(d["matieres"][c]), num_rows="dynamic", hide_index=True, key=f"{c}{v}",
            column_config={"id": None, "nom": st.column_config.TextColumn("Matière", required=True),
                           "coef": st.column_config.NumberColumn("Coef", min_value=0.5, default=1.0, required=True)})
    a, b = st.columns(2)
    admis = a.number_input("Seuil ADMIS", 0.0, 10.0, float(d["seuils"]["admis"]), 0.25)
    repeche = b.number_input("Seuil REPECHÉ", 0.0, 10.0, float(d["seuils"]["repeche"]), 0.25)
    if st.button("💾 Enregistrer les paramètres", type="primary"):
        if repeche > admis:
            st.error("Le seuil REPECHÉ doit être inférieur au seuil ADMIS.")
            return
        for c, df in tables.items():
            mats = []
            for i, m in enumerate(df.to_dict("records")):
                if pd.notna(m["nom"]) and str(m["nom"]).strip():
                    ident = m["id"] if pd.notna(m["id"]) and m["id"] else f"{c}-{v}-{i}-{pd.Timestamp.now().value}"
                    mats.append({"id": ident, "nom": str(m["nom"]).strip(), "coef": float(m["coef"]) if pd.notna(m["coef"]) else 1.0})
            d["matieres"][c] = mats
        d["seuils"] = {"admis": admis, "repeche": repeche}
        sauver(d)
    st.divider()
    st.subheader("Sauvegarde des données")
    st.download_button("⬇️ Télécharger la sauvegarde", json.dumps(d, ensure_ascii=False), "data.json")
    f = st.file_uploader("Restaurer une sauvegarde", type="json")
    if f and st.button("Restaurer"):
        try:
            nouveau = json.load(f)
            assert {"eleves", "notes", "matieres", "seuils"} <= nouveau.keys()
        except Exception:
            st.error("Fichier de sauvegarde invalide.")
        else:
            sauver(nouveau)

def mot_de_passe_ok():
    try:
        secret = st.secrets["mot_de_passe"]
    except Exception:
        return True  # aucun mot de passe configuré (usage local)
    if st.session_state.get("connecte"):
        return True
    saisi = st.text_input("Mot de passe", type="password")
    if saisi == secret:
        st.session_state.connecte = True
        st.rerun()
    elif saisi:
        st.error("Mot de passe incorrect.")
    return False

PAGES = {"Tableau de Bord": tableau_de_bord, "Liste Élèves": liste_eleves, "Saisie Notes": saisie_notes,
         "Bulletin de Note": bulletin, "Paramètres & Coefs": parametres}

st.title("🏫 Groupe Scolaire Hadja Marie")
if mot_de_passe_ok():
    st.session_state.setdefault("page", "Tableau de Bord")
    for col, nom in zip(st.columns(len(PAGES)), PAGES):
        col.button(nom, width="stretch", on_click=st.session_state.update, kwargs={"page": nom},
                   type="primary" if st.session_state.page == nom else "secondary")
    if "message" in st.session_state:
        st.success(st.session_state.pop("message"))
    PAGES[st.session_state.page](charger())
