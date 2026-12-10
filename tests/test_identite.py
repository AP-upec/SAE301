import unittest

from app import app


class IdentiteSessionTests(unittest.TestCase):
    def setUp(self):
        app.config["TESTING"] = True
        self.client = app.test_client()

    def test_premiere_visite_cree_un_identifiant_de_32_caracteres(self):
        response = self.client.get("/a-propos")

        self.assertEqual(response.status_code, 200)
        with self.client.session_transaction() as session:
            id_session = session.get("id_session")
            self.assertTrue(session.permanent)

        self.assertIsNotNone(id_session)
        self.assertRegex(id_session, r"^[0-9a-fA-F]{32}$")

    def test_le_meme_visiteur_conserve_son_identifiant_entre_les_pages(self):
        self.client.get("/a-propos")
        with self.client.session_transaction() as session:
            premier_id = session.get("id_session")

        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        with self.client.session_transaction() as session:
            second_id = session.get("id_session")

        self.assertEqual(second_id, premier_id)

    def test_deux_visiteurs_ont_des_identifiants_differents(self):
        premier_client = app.test_client()
        second_client = app.test_client()

        premier_client.get("/a-propos")
        second_client.get("/a-propos")

        with premier_client.session_transaction() as session:
            premier_id = session.get("id_session")
        with second_client.session_transaction() as session:
            second_id = session.get("id_session")

        self.assertNotEqual(premier_id, second_id)

    def test_cookie_de_session_est_securise_et_expire_apres_30_jours(self):
        response = self.client.get("/a-propos")
        cookie = response.headers.get("Set-Cookie", "")

        self.assertIn("HttpOnly", cookie)
        self.assertIn("SameSite=Lax", cookie)
        self.assertEqual(app.config["PERMANENT_SESSION_LIFETIME"].days, 30)


if __name__ == "__main__":
    unittest.main()