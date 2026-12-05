"""
Contrôle de l'archive avant le tag jalon-3 — SAÉ 3.01 « Climat & Cultures »

Lancer, depuis n'importe où dans le dépôt :   python scripts/verifier_archive.py
Option :                                       --historique   (cherche aussi un .env déjà versionné dans l'historique Git)

Ce que le script contrôle, sur les fichiers suivis par Git (ce qui part dans l'archive) :
  1. aucun fichier .env (seuls .env.example et .env.example.txt sont admis) ;
  2. aucun secret : pas de mot de passe, de clé ou de jeton écrit en clair (les valeurs factices et les lectures
     de variables d'environnement sont admises) ;
  3. aucun « utm_ » (traceur d'adresses web), y compris dans les liens cachés des .docx, .xlsx et .odt ;
  4. les fichiers cités dans les documents (docs/*.md, .docx, .txt) existent dans le dépôt
     (sauf ceux du dossier cache/, créé à l'exécution et exclu de Git).

Code de sortie : 0 si rien n'est signalé, 1 sinon.
"""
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


def git(*args, cwd=None):
    return subprocess.run(["git", *args], capture_output=True, text=True, cwd=cwd)


def racine_depot():
    r = git("rev-parse", "--show-toplevel", cwd=Path(__file__).resolve().parent)
    if r.returncode != 0:
        sys.exit("Ce script doit être lancé dans un dépôt Git.")
    return Path(r.stdout.strip())


def lire_texte(chemin):
    """Texte d'un fichier suivi : texte brut, ou contenu XML des .docx/.xlsx/.odt (liens cachés compris)."""
    suffixe = chemin.suffix.lower()
    try:
        if suffixe in EXTENSIONS_ZIP:
            with zipfile.ZipFile(chemin) as z:
                parties = [z.read(n).decode("utf-8", "ignore") for n in z.namelist() if n.endswith((".xml", ".rels"))]
            return "\n".join(parties)
        if suffixe in EXTENSIONS_TEXTE:
            return chemin.read_text(encoding="utf-8", errors="ignore")
    except (OSError, zipfile.BadZipFile):
        return ""
    return ""


def texte_visible(chemin):
    """Texte lisible d'un document, pour y chercher les fichiers cités."""
    t = lire_texte(chemin)
    if chemin.suffix.lower() in EXTENSIONS_ZIP:
        t = re.sub(r"</w:p>|</text:p>", "\n", t)
        t = re.sub(r"<[^>]+>", "", t)
    return t


def main():
    racine = racine_depot()
    suivis = [racine / f for f in git("ls-files", cwd=racine).stdout.split("\n") if f]
    problemes = []

    # 1. fichiers .env
    for f in suivis:
        if (f.name == ".env" or f.name.startswith(".env.")) and f.name not in ENV_ADMIS:
            problemes.append(f"SECRET   fichier d'environnement suivi par Git : {f.relative_to(racine)}")
    if "--historique" in sys.argv:
        ajoutes = git("log", "--all", "--diff-filter=A", "--name-only", "--format=", cwd=racine).stdout.split("\n")
        for nom in sorted(set(ajoutes)):
            n = nom.split("/")[-1]
            if nom and (n == ".env" or n.startswith(".env.")) and n not in ENV_ADMIS:
                problemes.append(f"SECRET   {nom} a déjà été versionné (historique) : changer le mot de passe correspondant")

    # 2 et 3. secrets et utm_
    for f in suivis:
        if f.resolve() == Path(__file__).resolve():
            continue                                   # ce script décrit les motifs qu'il cherche : on ne le contrôle pas
        texte = lire_texte(f)
        nom = f.relative_to(racine)
        if "utm_" in texte:
            problemes.append(f"UTM      « utm_ » trouvé dans {nom}")
        if f.suffix.lower() in EXTENSIONS_ZIP:
            continue                                   # le XML des documents ne contient pas de secrets lisibles
        for numero, ligne in enumerate(texte.split("\n"), 1):
            if MOTIF_JETON.search(ligne):
                problemes.append(f"SECRET   jeton probable dans {nom}, ligne {numero}")
                continue
            m = MOTIF_SECRET.search(ligne)
            if not m:
                continue
            valeur = m.group("val").strip("\"'")
            if valeur.lower() in VALEURS_FACTICES or any(x in ligne for x in ("environ", "getenv", "cls.", "self.", "Config.")):
                continue
            if ligne.lstrip().startswith(("#", "//", "-", "*", ">")) or " " in valeur:
                continue
            problemes.append(f"SECRET   valeur écrite en clair dans {nom}, ligne {numero} : {ligne.strip()[:60].split(m.group('val'))[0]}***")

    # 4. fichiers cités
    chemins = {str(f.relative_to(racine)).replace("\\", "/") for f in suivis}
    noms = {c.split("/")[-1] for c in chemins}
    for f in suivis:
        rel = str(f.relative_to(racine)).replace("\\", "/")
        if not (rel.startswith("docs/") and f.suffix.lower() in {".md", ".docx", ".txt"}):
            continue
        cites = sorted({m.group(1) for m in MOTIF_FICHIER.finditer(texte_visible(f))})
        for c in cites:
            if c.lower() in IGNORER_CITES or c.startswith(("www", "http", "cache/")):
                continue
            if c not in chemins and c.split("/")[-1] not in noms:
                problemes.append(f"CITÉ     {rel} cite « {c} », absent du dépôt")

    print(f"Dépôt : {racine}  ({len(suivis)} fichiers suivis)\n")
    if problemes:
        for p in problemes:
            print(" ✗", p)
        print(f"\n{len(problemes)} problème(s) à régler avant le tag.")
        return 1
    print("Rien à signaler : pas de secret, pas de « utm_ », fichiers cités présents.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
