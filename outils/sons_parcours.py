"""Sons + transcriptions à embarquer dans un parcours (appelé par Evaluator, 27/12/2026).

Pour les mots absents de la banque assets/sons/voc : le MP3 (base64) et l'API voyagent dans le
contenu du parcours enregistré dans Supabase, le jeu les lit directement -> aucun push.

    C:/Projets/Piper_TTS/.venv/Scripts/python outils/sons_parcours.py entree.json sortie.json

entree.json : ["Significant", ...] ou {"sons": [phrases...], "api": [mots...]}
sortie.json : {"significant": {"mp3": "<base64>", "api": "sɪɡˈnɪfɪkənt"}, ...}
"""
import base64, json, os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from generer_revision import synthetiser, VOIX
from generer_sons_vocab import cle_voc, a_dire, api
from piper import PiperVoice


def main():
    entree = json.load(open(sys.argv[1], encoding="utf-8"))
    # liste (mots du vocabulaire) ou {"sons": [...], "api": [...]} (31/12 : grammaire -> phrases
    # complètes avec son, mots à trouver / pièges avec la seule phonétique)
    textes = entree if isinstance(entree, list) else entree.get("sons", [])
    api_seule = [] if isinstance(entree, list) else entree.get("api", [])
    voix = PiperVoice.load(VOIX)
    sortie = {}
    for texte in api_seule:
        cle = cle_voc(str(texte))
        if cle and cle not in sortie:
            sortie[cle] = {"api": api(voix, str(texte).strip())}
    with tempfile.TemporaryDirectory() as tmp:
        for texte in textes:
            texte = str(texte).strip()
            cle = cle_voc(texte)
            if not cle or (cle in sortie and "mp3" in sortie[cle]):
                continue
            chemin = os.path.join(tmp, cle + ".mp3")
            synthetiser(voix, a_dire(texte), chemin)
            with open(chemin, "rb") as f:
                sortie[cle] = {"mp3": base64.b64encode(f.read()).decode("ascii"), "api": api(voix, texte)}
    with open(sys.argv[2], "w", encoding="utf-8") as f:
        json.dump(sortie, f, ensure_ascii=False)


if __name__ == "__main__":
    main()
