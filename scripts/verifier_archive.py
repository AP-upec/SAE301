"""
Contrôle de l'archive à déposer — SAÉ 3.01 « Climat & Cultures »

Pourquoi cette version : la première version ne regardait que les fichiers suivis par Git. Or un .gitignore protège
le dépôt, pas un zip fabriqué à la main avec tout le contenu du dossier (le fichier .env y entre). Le contrôle doit
porter sur L'ARCHIVE ELLE-MÊME, celle qu'on dépose sur Eprel.

Lancer, depuis n'importe où dans le dépôt :
    python scripts/verifier_archive.py --fabriquer ../sae301-sprint2.zip   FABRIQUE l'archive à partir de Git (seuls les
                                                                           fichiers enregistrés par commit y entrent : jamais
                                                                           de .env) puis la contrôle. C'est la voie conseillée.
    python scripts/verifier_archive.py mon_archive.zip                     contrôle un zip déjà fait (même fait à la main)
    python scripts/verifier_archive.py                                     contrôle les fichiers suivis par Git (comme avant)
    option --historique                                                    cherche aussi un .env déjà versionné dans l'historique

Ce que le script contrôle :
  1. aucun fichier .env (seuls .env.example et .env.example.txt sont admis), ni clé privée, ni dossier .git, cache, venv ;
  2. aucun secret : pas de mot de passe, de clé ou de jeton écrit en clair (les valeurs factices et les lectures de
     variables d'environnement sont admises) ;
  3. archive seulement : les VRAIES valeurs de ton .env local (mot de passe, clé secrète) ne se trouvent dans aucun
     fichier de l'archive. Les valeurs ne sont jamais affichées ;
  4. aucun « utm_ » (traceur d'adresses web), y compris dans les liens cachés des .docx, .xlsx et .odt ;
  5. les fichiers cités dans les documents (docs/*.md, .docx, .txt) existent dans l'archive ;
  6. archive seulement : l'adresse de l'application déployée (docs/url-site.txt) et la fiche de revue du sprint
     (docs/REVUE-SPRINT-2...) sont présentes ;
  7. archive seulement : les .zip placés DANS l'archive sont ouverts et contrôlés de la même façon (consigne du retour J3 :
     « y compris dans les archives qu'elle contient »). Une archive qu'on ne sait pas ouvrir (.7z, .rar, .tar, .gz, zip
     protégé par mot de passe ou abîmé) est signalée : il faut l'ouvrir soi-même.

Code de sortie : 0 si rien n'est signalé, 1 sinon.
"""
import io
import re
import subprocess
import sys
import zipfile
from pathlib import Path

EXTENSIONS_TEXTE = {".py", ".md", ".txt", ".sql", ".json", ".html", ".css", ".js", ".yml", ".yaml", ".toml", ".cfg", ".ini", ".example", ""}
EXTENSIONS_ZIP = {".docx", ".xlsx", ".odt", ".pptx"}
ENV_ADMIS = {".env.example", ".env.example.txt"}
VALEURS_FACTICES = {"", "mot_de_passe", "motdepasse", "xxx", "xxxx", "changeme", "password", "secret", "test", "dev-secret",
                    "votre_mot_de_passe", "your_password", "none", "null", "true", "false"}
MOTIF_SECRET = re.compile(
    r"""(?ix)
    (password|passwd|pwd|secret_key|secret|api[_-]?key|token)\w*      # nom suspect
    \s*[=:]\s*
    (?P<val>["']?[^\s"'<>{}$()#,]{3,})                                 # valeur écrite en clair""")
MOTIF_JETON = re.compile(r"\b(ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|AKIA[0-9A-Z]{16}|sk-[A-Za-z0-9]{20,})\b")
MOTIF_FICHIER = re.compile(r"(?<![\w/.\-])((?:[\w.\-]+/)*[\w.\-]+\.(?:py|sql|json|md|html|css|xlsx|odt|png))\b")
IGNORER_CITES = {"open-meteo.com"}
# Ces fichiers décrivent les motifs cherchés : on ne cherche pas de secret dedans.
FICHIERS_NON_CONTROLES = {"scripts/verifier_archive.py", "tests/test_verifier_archive.py"}
DOSSIERS_INUTILES = {"cache", "__pycache__", "venv", ".venv", ".vscode", "cache_test"}
FICHIERS_INUTILES = {"desktop.ini", ".DS_Store", "Thumbs.db"}
MOTS_DES_VALEURS_SECRETES = ("PASS", "SECRET", "KEY", "TOKEN", "PWD")
ARCHIVES_NON_LISIBLES = {".7z", ".rar", ".tar", ".tgz", ".gz", ".bz2", ".xz"}   # on ne sait pas les ouvrir : à signaler
PROFONDEUR_MAX_ARCHIVES = 3                  # un zip dans un zip dans un zip... : au-delà, on le signale au lieu de continuer


def git(*args, cwd=None):
    return subprocess.run(["git", *args], capture_output=True, text=True, cwd=cwd)


def racine_depot():
    r = git("rev-parse", "--show-toplevel", cwd=Path(__file__).resolve().parent)
    if r.returncode != 0:
        sys.exit("Ce script doit être lancé dans un dépôt Git.")
    return Path(r.stdout.strip())


# --- Lecture du texte --------------------------------------------------------------------------
def texte_de_octets(nom, octets):
    """Texte d'un fichier : texte brut, ou contenu XML des .docx/.xlsx/.odt (liens cachés compris)."""
    suffixe = Path(nom).suffix.lower()
    try:
        if suffixe in EXTENSIONS_ZIP:
            with zipfile.ZipFile(io.BytesIO(octets)) as z:
                parties = [z.read(n).decode("utf-8", "ignore") for n in z.namelist() if n.endswith((".xml", ".rels"))]
            return "\n".join(parties)
        if suffixe in EXTENSIONS_TEXTE:
            return octets.decode("utf-8", errors="ignore")
    except (OSError, zipfile.BadZipFile):
        return ""
    return ""


def lire_texte(chemin):
    try:
        return texte_de_octets(chemin.name, chemin.read_bytes())
    except OSError:
        return ""


def texte_visible(nom, texte):
    """Texte lisible d'un document, pour y chercher les fichiers cités."""
    if Path(nom).suffix.lower() in EXTENSIONS_ZIP:
        texte = re.sub(r"</w:p>|</text:p>", "\n", texte)
        texte = re.sub(r"<[^>]+>", "", texte)
    return texte


# --- Les contrôles (communs au dépôt et à l'archive) ------------------------------------------
def est_un_env_interdit(nom_de_base):
    return (nom_de_base == ".env" or nom_de_base.startswith(".env.")) and nom_de_base not in ENV_ADMIS


def problemes_dans_le_texte(nom, texte):
    """Secrets écrits en clair et « utm_ » dans le texte d'un fichier."""
    problemes = []
    if "utm_" in texte:
        problemes.append(f"UTM      « utm_ » trouvé dans {nom}")
    if Path(nom).suffix.lower() in EXTENSIONS_ZIP:
        return problemes                               # le XML des documents ne contient pas de secrets lisibles
    for numero, ligne in enumerate(texte.split("\n"), 1):
        if MOTIF_JETON.search(ligne):
            problemes.append(f"SECRET   jeton probable dans {nom}, ligne {numero}")
            continue
        m = MOTIF_SECRET.search(ligne)
        if not m:
            continue
        valeur = m.group("val").strip("\"'")
        entre_guillemets = m.group("val")[:1] in "\"'"
        if Path(nom).suffix.lower() in {".py", ".js"} and not entre_guillemets:
            continue                                   # en code, un secret écrit en clair est entre guillemets ; sinon c'est une variable
        if ligne[m.end():m.end() + 1] == "(":
            continue                                   # appel de fonction (ex. lire_cle_secrete()), pas une valeur
        if valeur.lower() in VALEURS_FACTICES or any(x in ligne for x in ("environ", "getenv", "cls.", "self.", "Config.")):
            continue
        if ligne.lstrip().startswith(("#", "//", "-", "*", ">")) or " " in valeur:
            continue
        problemes.append(f"SECRET   valeur écrite en clair dans {nom}, ligne {numero} : {ligne.strip()[:60].split(m.group('val'))[0]}***")
    return problemes


def problemes_fichiers_cites(documents, chemins):
    """`documents` : {chemin du document: texte visible} (docs/*.md, .docx, .txt) ; `chemins` : tous les fichiers présents."""
    noms = {c.split("/")[-1] for c in chemins}
    problemes = []
    for rel, texte in documents.items():
        for c in sorted({m.group(1) for m in MOTIF_FICHIER.finditer(texte)}):
            if c.lower() in IGNORER_CITES or c.startswith(("www", "http", "cache/")):
                continue
            if c not in chemins and c.split("/")[-1] not in noms:
                problemes.append(f"CITÉ     {rel} cite « {c} », absent de l'archive")
    return problemes


def est_un_document_a_lire(rel):
    return rel.startswith("docs/") and Path(rel).suffix.lower() in {".md", ".docx", ".txt"}


# --- Contrôle du dépôt (fichiers suivis par Git) ----------------------------------------------
def controler_depot(racine, historique=False):
    suivis = [f for f in git("ls-files", cwd=racine).stdout.split("\n") if f]
    problemes = []
    for rel in suivis:
        if est_un_env_interdit(rel.split("/")[-1]):
            problemes.append(f"SECRET   fichier d'environnement suivi par Git : {rel}")
    if historique:
        ajoutes = git("log", "--all", "--diff-filter=A", "--name-only", "--format=", cwd=racine).stdout.split("\n")
        for nom in sorted(set(ajoutes)):
            if nom and est_un_env_interdit(nom.split("/")[-1]):
                problemes.append(f"SECRET   {nom} a déjà été versionné (historique) : changer le mot de passe correspondant")
    documents = {}
    for rel in suivis:
        if rel in FICHIERS_NON_CONTROLES:
            continue
        texte = lire_texte(racine / rel)
        problemes += problemes_dans_le_texte(rel, texte)
        if est_un_document_a_lire(rel):
            documents[rel] = texte_visible(rel, texte)
    problemes += problemes_fichiers_cites(documents, set(suivis))
    return problemes, len(suivis)


# --- Contrôle de l'archive elle-même ------------------------------------------------------------
def valeurs_secretes_locales(racine):
    """Les vraies valeurs secrètes du .env local : {nom: valeur}. Elles ne sont jamais affichées."""
    chemin = Path(racine) / ".env"
    valeurs = {}
    try:
        lignes = chemin.read_text(encoding="utf-8", errors="ignore").split("\n")
    except OSError:
        return valeurs
    for ligne in lignes:
        if "=" not in ligne or ligne.lstrip().startswith("#"):
            continue
        nom, valeur = ligne.split("=", 1)
        nom, valeur = nom.strip(), valeur.strip().strip("\"'")
        if any(mot in nom.upper() for mot in MOTS_DES_VALEURS_SECRETES) and len(valeur) >= 6 \
                and valeur.lower() not in VALEURS_FACTICES:
            valeurs[nom] = valeur
    return valeurs


def contenus_des_archives_imbriquees(contenus, problemes, profondeur=1):
    """Ouvre les .zip contenus dans l'archive (et ceux qu'ils contiennent) : {« archive.zip/fichier »: octets}.
    Ce qu'on ne sait pas ouvrir est ajouté à `problemes` : mieux vaut un doute signalé qu'un secret ignoré."""
    trouves = {}
    for nom, octets in contenus.items():
        suffixe = Path(nom).suffix.lower()
        if suffixe in ARCHIVES_NON_LISIBLES:
            problemes.append(f"ARCHIVE  « {nom} » est une archive que ce script ne sait pas ouvrir : ouvre-la toi-même et cherches-y un .env ou un mot de passe")
        if suffixe != ".zip":
            continue
        if profondeur > PROFONDEUR_MAX_ARCHIVES:
            problemes.append(f"ARCHIVE  « {nom} » est trop profondément rangée dans des zip : ouvre-la toi-même")
            continue
        try:
            with zipfile.ZipFile(io.BytesIO(octets)) as z:
                interieur = {f"{nom}/{n}": z.read(n) for n in z.namelist() if not n.endswith("/")}
        except (zipfile.BadZipFile, zipfile.LargeZipFile, RuntimeError, NotImplementedError, OSError):
            problemes.append(f"ARCHIVE  « {nom} » ne s'ouvre pas (abîmée ou protégée par un mot de passe) : ouvre-la toi-même")
            continue
        trouves.update(interieur)
        trouves.update(contenus_des_archives_imbriquees(interieur, problemes, profondeur + 1))
    return trouves


def controler_archive(chemin_zip, racine=None, exiger_adresse_et_revue=True):
    """Contrôle le zip lui-même. Renvoie (liste de problèmes, nombre de fichiers)."""
    problemes = []
    with zipfile.ZipFile(chemin_zip) as z:
        noms = [n for n in z.namelist() if not n.endswith("/")]
        contenus = {n: z.read(n) for n in noms}
    # Les secrets se cherchent partout, y compris dans les zip rangés dans l'archive ; le reste (fichiers cités,
    # adresse, fiche de revue, nombre de fichiers) ne concerne que l'archive elle-même.
    a_controler = {**contenus, **contenus_des_archives_imbriquees(contenus, problemes)}
    secretes = valeurs_secretes_locales(racine) if racine else {}
    documents = {}
    for nom in a_controler:
        morceaux = nom.split("/")
        base, dossiers = morceaux[-1], set(morceaux[:-1])
        if est_un_env_interdit(base):
            problemes.append(f"SECRET   fichier d'environnement dans l'archive : {nom}")
        if base.endswith((".pem", ".key")) or base in {"id_rsa", "id_ed25519"}:
            problemes.append(f"SECRET   clé privée probable dans l'archive : {nom}")
        if ".git" in dossiers:
            problemes.append(f"HISTORIQUE le dossier .git est dans l'archive ({nom}) : tout l'historique y est lisible. "
                             "Ne le joins que si « python scripts/verifier_archive.py --historique » ne signale rien")
        elif dossiers & DOSSIERS_INUTILES or base in FICHIERS_INUTILES or base.startswith("~$"):
            problemes.append(f"INUTILE  fichier qui n'a rien à faire dans l'archive : {nom}")
    for nom in a_controler:
        if nom in FICHIERS_NON_CONTROLES:
            continue
        texte = texte_de_octets(nom, a_controler[nom])
        problemes += problemes_dans_le_texte(nom, texte)
        for cle, valeur in secretes.items():
            if valeur.encode("utf-8") in a_controler[nom] or valeur in texte:
                problemes.append(f"SECRET   la valeur de {cle} de ton .env local se trouve dans {nom}")
        if nom in contenus and est_un_document_a_lire(nom):
            documents[nom] = texte_visible(nom, texte)
    problemes += problemes_fichiers_cites(documents, set(noms))
    if exiger_adresse_et_revue:
        adresse = [n for n in noms if n.endswith("url-site.txt")]
        if not adresse or b"http" not in contenus[adresse[0]]:
            problemes.append("ADRESSE  docs/url-site.txt absent, ou sans adresse (http...) : le prof ouvre l'application en premier")
        if not any(n.startswith("docs/REVUE-SPRINT-2") for n in noms):
            problemes.append("REVUE    la fiche de revue de sprint (docs/REVUE-SPRINT-2...) est absente de l'archive")
    return problemes, len(noms)


def fabriquer_archive(sortie, racine):
    """Crée le zip à partir de Git : seuls les fichiers enregistrés par commit y entrent. Renvoie les avertissements."""
    avertissements = []
    branche = git("rev-parse", "--abbrev-ref", "HEAD", cwd=racine).stdout.strip()
    if branche != "main":
        avertissements.append(f"BRANCHE  tu es sur « {branche} », pas sur « main » : l'archive contient cette branche")
    if git("status", "--porcelain", cwd=racine).stdout.strip():
        avertissements.append("COMMIT   des modifications ne sont pas enregistrées par commit : elles ne seront PAS dans l'archive")
    resultat = git("archive", "--format=zip", "-o", str(Path(sortie).resolve()), "HEAD", cwd=racine)
    if resultat.returncode != 0:
        sys.exit("Impossible de fabriquer l'archive : " + resultat.stderr.strip())
    return avertissements


def afficher(problemes, titre):
    print(titre + "\n")
    if problemes:
        for p in problemes:
            print(" ✗", p)
        print(f"\n{len(problemes)} problème(s) à régler avant de déposer.")
        return 1
    print("Rien à signaler : pas de secret, pas de « utm_ », fichiers cités présents.")
    return 0


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    racine = racine_depot()
    if "--fabriquer" in argv:
        sortie = argv[argv.index("--fabriquer") + 1]
        avertissements = fabriquer_archive(sortie, racine)
        problemes, nombre = controler_archive(sortie, racine)
        return afficher(avertissements + problemes, f"Archive fabriquée : {Path(sortie).resolve()}  ({nombre} fichiers)")
    zips = [a for a in argv if a.lower().endswith(".zip")]
    if zips:
        problemes, nombre = controler_archive(zips[0], racine)
        return afficher(problemes, f"Archive : {Path(zips[0]).resolve()}  ({nombre} fichiers)")
    problemes, nombre = controler_depot(racine, historique="--historique" in argv)
    return afficher(problemes, f"Dépôt : {racine}  ({nombre} fichiers suivis)")


if __name__ == "__main__":
    sys.exit(main())
