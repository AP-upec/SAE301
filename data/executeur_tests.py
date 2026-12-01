"""
Petit exécuteur de tests (sans dépendance) — SAÉ 3.01, pôle DATA.

Chaque test est une fonction dont le nom commence par « test_ ». Un test RÉUSSIT s'il se termine
sans erreur, il ÉCHOUE si un `assert` est faux. Le programme renvoie un CODE DE SORTIE :
    0 = tous les tests sont passés ;   1 = au moins un test a échoué.
(Les fichiers de tests restent compatibles avec pytest : `pytest test_calcul_indicateurs.py`.)
"""


def lancer(espace_de_noms):
    tests = [(nom, f) for nom, f in espace_de_noms.items() if nom.startswith("test_") and callable(f)]
    echecs = 0
    for nom, fonction in tests:
        try:
            fonction()
            print(f"  OK      {nom}")
        except AssertionError as erreur:
            echecs += 1
            print(f"  ÉCHEC   {nom} : {erreur}")
        except Exception as erreur:                       # une vraie erreur de programme compte aussi comme un échec
            echecs += 1
            print(f"  ERREUR  {nom} : {type(erreur).__name__} : {erreur}")
    print(f"\n{len(tests) - echecs} test(s) réussi(s) sur {len(tests)}.")
    if echecs:
        print(f"{echecs} ÉCHEC(S) -> code de sortie 1")
        return 1
    print("Tout est bon -> code de sortie 0")
    return 0
