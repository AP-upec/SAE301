# point d'entrée
import os
from datetime import timedelta
from flask import Flask, render_template
from config import Config, EN_PRODUCTION
from controllers.accueil import bp_accueil
from controllers.carte import bp_carte
from controllers.tableau import bp_tableau
from controllers.aPropos import bp_apropos
from controllers.connexion import bp_connexion
from controllers.rgpd import bp_rgpd
from controllers.informations import bp_informations
from controllers.en_2050 import bp_en_2050
from models.identite import obtenir_id_session

app = Flask(__name__)
app.config.from_object(Config)
app.config["PERMANENT_SESSION_LIFETIME"] = timedelta(days=30)
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"

# Préfixe d'URL pour un futur déploiement en sous-dossier (vide en local).
app.config["BASE_URL"] = os.getenv("APP_BASE_URL", "")


@app.before_request
def initialiser_identite_visiteur():
    """Crée ou récupère l'identifiant anonyme du visiteur."""
    obtenir_id_session()

@app.after_request
def ajouter_entetes_securite(reponse):
    """Ajoute des consignes de sécurité à chaque réponse envoyée au navigateur."""
    # Le navigateur ne doit pas « deviner » le type d'un fichier (un texte ne devient pas un script)
    reponse.headers["X-Content-Type-Options"] = "nosniff"
    # Interdit d'afficher le site dans un cadre (iframe) d'un autre site : protection contre le « clickjacking »
    reponse.headers["X-Frame-Options"] = "DENY"
    # Quand on clique sur un lien externe, on n'envoie pas l'adresse de la page d'où l'on vient
    reponse.headers["Referrer-Policy"] = "same-origin"
    # Le navigateur ne charge que des fichiers venant de notre propre site (pas de script extérieur)
    reponse.headers["Content-Security-Policy"] = (
        "default-src 'self'; img-src 'self' data:; frame-ancestors 'none'; "
        "base-uri 'self'; form-action 'self'"
    )
    if EN_PRODUCTION:
        # En ligne : le navigateur utilisera toujours HTTPS pour ce site pendant un an
        reponse.headers["Strict-Transport-Security"] = "max-age=31536000"
    return reponse

@app.context_processor
def inject_base_url():
    """Rend BASE_URL disponible dans tous les templates."""
    return {"BASE_URL": app.config["BASE_URL"]}

@app.errorhandler(404)
def page_introuvable(erreur):
    """Adresse inconnue : page 404 en français."""
    return render_template(
        "erreur.html",
        titre="Page introuvable",
        message="Cette page n'existe pas. Vérifiez l'adresse ou revenez à l'accueil.",
    ), 404


@app.errorhandler(500)
def erreur_interne(erreur):
    """Plantage imprévu : on le note dans les logs et on affiche une page propre."""
    app.logger.error("Erreur interne : %s", erreur)
    return render_template(
        "erreur.html",
        titre="Erreur du serveur",
        message="Un problème inattendu est survenu. Réessayez dans quelques instants.",
    ), 500

# Enregistrement des contrôleurs (blueprints)
app.register_blueprint(bp_accueil)
app.register_blueprint(bp_carte)
app.register_blueprint(bp_tableau)
app.register_blueprint(bp_apropos)
app.register_blueprint(bp_connexion)
app.register_blueprint(bp_informations)
app.register_blueprint(bp_en_2050)
app.register_blueprint(bp_rgpd)

if __name__ == "__main__":
    app.run(debug=True)