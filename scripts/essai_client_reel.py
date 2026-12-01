"""

Lancer : python -m tests.essai_client_reel.py

"""
import time
from models.client_api import ClientAPIErreur, obtenir_serie

REIMS = lambda code_insee: (49.2583, 4.0317)

for horizon in ["2050", "reference"]:
    debut = time.time()
    try:
        serie = obtenir_serie("51454", "MRI_AGCM3_2_S", horizon, lire_coordonnees=REIMS)
        print(f"{horizon} : {len(serie)} journées en {time.time() - debut:.1f} s "
              f"(du {serie[0]['date']} au {serie[-1]['date']})")
    except ClientAPIErreur as erreur:
        print(f"{horizon} : ÉCHEC après {time.time() - debut:.1f} s -> {erreur}")
