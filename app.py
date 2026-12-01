# point d'entrée
import os
from datetime import timedelta
from flask import Flask
from config import Config
from controllers.accueil import bp_accueil
from controllers.carte import bp_carte
from controllers.tableau import bp_tableau
from controllers.aPropos import bp_apropos
from controllers.connexion import bp_connexion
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


@app.context_processor
def inject_base_url():
    """Rend BASE_URL disponible dans tous les templates."""
    return {"BASE_URL": app.config["BASE_URL"]}

# Enregistrement des contrôleurs (blueprints)
app.register_blueprint(bp_accueil)
app.register_blueprint(bp_carte)
app.register_blueprint(bp_tableau)
app.register_blueprint(bp_apropos)
app.register_blueprint(bp_connexion)

if __name__ == "__main__":
    app.run(debug=True)