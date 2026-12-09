import unittest
import time
from unittest.mock import patch
from pathlib import Path

from streamlit.testing.v1 import AppTest
from erp.core.identity import InvalidSession


class AppTests(unittest.TestCase):
    def authenticated_app(self, **claims):
        app = AppTest.from_file(str(Path(__file__).resolve().parents[2] / "app.py"))
        app.secrets["auth"] = {
            "redirect_uri":"http://localhost:8501/oauth2callback", "cookie_secret":"test-only",
            "client_id":"test-client", "client_secret":"test-secret",
            "server_metadata_url":"https://accounts.google.com/.well-known/openid-configuration",
        }
        app.secrets["access"] = {"allowed_emails":["authorized@example.invalid"]}
        app.user = {"is_logged_in":True, "iss":"https://accounts.google.com", "email_verified":True,
                    "sub":"isolated-subject", "email":"authorized@example.invalid", "exp":time.time()+300,
                    **claims}
        return app

    def test_invalid_cookie_identity_logs_out_before_database(self):
        for claims in ({"exp":0}, {"exp":"invalid"}, {"sub":None}, {"email_verified":False},
                       {"iss":"https://invalid.example"}, {"is_logged_in":"true"}):
            with self.subTest(claims=claims):
                app = self.authenticated_app(**claims)
                app.session_state["purchase_items"] = ["previous-session"]
                with patch("erp.ui.navigation.st.logout") as logout, patch("erp.ui.navigation.Database") as database:
                    app.run()
                    self.assertFalse(app.exception)
                    logout.assert_called_once()
                    database.assert_not_called()
                self.assertNotIn("purchase_items", app.session_state)
                self.assertEqual(len(app.text_input),0)
                self.assertEqual(len(app.button_group),0)
                # O navegador cria uma sessão anônima após o redirect nativo.
                app.user = {"is_logged_in":False}
                app.run()
                self.assertEqual([button.label for button in app.button],["Entrar com Google"])

    def test_unauthorized_account_can_logout_without_database(self):
        app = self.authenticated_app(email="other@example.invalid")
        with patch("erp.ui.navigation.Database") as database:
            app.run()
            database.assert_not_called()
        self.assertFalse(app.exception)
        self.assertIn("não está autorizada",app.error[0].value)
        with patch("erp.ui.navigation.st.logout") as logout:
            app.button[0].click().run()
            logout.assert_called_once()
        self.assertFalse(app.exception)

    def test_database_failure_keeps_logout_and_stops_after_click(self):
        app = self.authenticated_app()
        with patch("erp.ui.navigation.Database",side_effect=ValueError("configuration")) as database:
            app.run()
            self.assertFalse(app.exception)
            self.assertTrue(app.error)
            database.reset_mock()
            with patch("erp.ui.navigation.st.logout") as logout:
                app.button[0].click().run()
                logout.assert_called_once()
                database.assert_not_called()
        self.assertFalse(app.exception)

    def test_bad_allowlist_or_google_configuration_keeps_logout(self):
        for broken in ("access","auth"):
            with self.subTest(broken=broken):
                app = self.authenticated_app()
                app.secrets[broken] = {"allowed_emails":"invalid"} if broken == "access" else {}
                app.run()
                self.assertFalse(app.exception)
                self.assertEqual([button.label for button in app.button],["Sair"])
                with patch("erp.ui.navigation.st.logout") as logout:
                    app.button[0].click().run()
                    logout.assert_called_once()

    def test_anonymous_session_clears_previous_private_state(self):
        app = self.authenticated_app(is_logged_in=False)
        app.session_state["_erp_subject"] = "previous"
        app.session_state["sale_items"] = ["private-draft"]
        app.run()
        self.assertFalse(app.exception)
        self.assertNotIn("sale_items",app.session_state)
        self.assertEqual([button.label for button in app.button],["Entrar com Google"])

    def test_account_change_discards_previous_forms(self):
        app = self.authenticated_app()
        app.session_state["_erp_subject"] = "another-subject"
        app.session_state["sale_items"] = ["previous-account"]
        with patch("erp.ui.navigation.Database",side_effect=ValueError("configuration")):
            app.run()
        self.assertFalse(app.exception)
        self.assertNotIn("sale_items",app.session_state)
        self.assertEqual(app.session_state["_erp_subject"],"isolated-subject")

    def test_expiry_during_service_call_also_ends_session(self):
        app = self.authenticated_app()
        app.secrets["database"] = {"url":"host=localhost dbname=not-used"}
        with (patch("erp.ui.navigation.Database"),
              patch("erp.ui.navigation.render_home",side_effect=InvalidSession("expired")),
              patch("erp.ui.navigation.st.logout") as logout):
            app.run()
            self.assertFalse(app.exception)
            logout.assert_called_once()
        self.assertNotIn("_erp_subject",app.session_state)

    def test_missing_google_configuration_blocks_catalog(self):
        app = AppTest.from_file(str(Path(__file__).resolve().parents[2] / "app.py"))
        app.secrets["auth"] = {}
        app.run()
        self.assertFalse(app.exception)
        self.assertTrue(app.info)
        self.assertEqual(len(app.text_input), 0)

    def test_unauthenticated_user_gets_login_only(self):
        app = AppTest.from_file(str(Path(__file__).resolve().parents[2] / "app.py"))
        app.secrets["auth"] = {
            "redirect_uri": "http://localhost:8501/oauth2callback", "cookie_secret": "test-only",
            "client_id": "test-client", "client_secret": "test-secret",
            "server_metadata_url": "https://accounts.google.com/.well-known/openid-configuration",
        }
        app.run()
        self.assertFalse(app.exception)
        self.assertEqual([button.label for button in app.button], ["Entrar com Google"])
        self.assertEqual(len(app.text_input), 0)


if __name__ == "__main__":
    unittest.main()
