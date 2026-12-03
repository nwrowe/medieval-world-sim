import tempfile
from pathlib import Path
import unittest
from urllib.parse import urlsplit, parse_qs
from medieval_world_sim.web.email_auth import EmailAuth
from medieval_world_sim.web.multiplayer import MultiplayerGame, AuthError
from medieval_world_sim.errors import ActionError

PASSWORD = "correct horse battery staple"

class EmailAuthTests(unittest.TestCase):
    def test_verify_duplicate_registration_reset_and_invalidated_session(self):
        with tempfile.TemporaryDirectory() as temp:
            game = MultiplayerGame(Path(temp)/"preview.sqlite3")
            mail = []
            auth = EmailAuth(game, lambda *args: mail.append(args), "http://127.0.0.1:8766")
            try:
                auth.register("knight@example.com", PASSWORD, "Knight_123")
                self.assertEqual(len(game.names), 0)
                with self.assertRaises(AuthError):
                    game.login("knight@example.com", PASSWORD)
                token = parse_qs(urlsplit(mail[-1][2]).fragment)["verify"][0]
                row = game.db.execute("SELECT digest,password_hash FROM email_challenges").fetchone()
                self.assertNotIn(token.encode(), row)
                self.assertNotIn(PASSWORD.encode(), row)
                result = auth.verify(token)
                self.assertEqual(result["username"], "knight@example.com")
                activation = result["activation"]
                self.assertNotIn(activation.encode(), game.db.execute("SELECT digest FROM email_challenges").fetchone())
                self.assertEqual(len(game.names), 0)
                # A third party who chose the pending password still cannot
                # sign in merely because the mailbox owner clicked the link.
                with self.assertRaises(AuthError): game.login("knight@example.com", PASSWORD)
                with self.assertRaises(ActionError): auth.verify(token)
                with self.assertRaises(AuthError): auth.first_login(activation, "knight@example.com", "wrong password")
                with self.assertRaises(AuthError): auth.first_login(activation, "other@example.com", PASSWORD)
                session, csrf = auth.first_login(activation, "knight@example.com", PASSWORD)
                identity = game.identity(session)
                self.assertEqual(game.names[identity.actor_id], "Knight_123")
                with self.assertRaises(ActionError): auth.first_login(activation, "knight@example.com", PASSWORD)
                salt = game.db.execute("SELECT salt FROM accounts").fetchone()[0]
                self.assertEqual(len(salt), 17)
                self.assertEqual(salt[:1], b"\x02")
                self.assertTrue(game.login("knight@example.com", PASSWORD))
                auth.register("knight@example.com", "another password here", "Other_12")
                self.assertEqual(mail[-1][1], "reset")
                reset_token = parse_qs(urlsplit(mail[-1][2]).fragment)["reset"][0]
                auth.reset(reset_token, "new password for knight")
                self.assertIsNone(game.identity(session))
                with self.assertRaises(AuthError): game.login("knight@example.com", PASSWORD)
                self.assertTrue(game.login("knight@example.com", "new password for knight"))
                with self.assertRaises(ActionError): auth.reset(reset_token, PASSWORD)
                auth.request_reset("not-registered@example.com")
                self.assertEqual(len(mail), 2)
            finally: game.close()

    def test_expired_link_and_address_throttle(self):
        with tempfile.TemporaryDirectory() as temp:
            game = MultiplayerGame(Path(temp)/"preview.sqlite3")
            mail = []
            auth = EmailAuth(game, lambda *args: mail.append(args), "http://127.0.0.1:8766")
            try:
                auth.register("test@example.com", PASSWORD, "Test_123")
                auth.register("test@example.com", PASSWORD, "Test_123")
                self.assertEqual(len(mail), 1)
                game.db.execute("UPDATE email_challenges SET expires=0")
                token = parse_qs(urlsplit(mail[0][2]).fragment)["verify"][0]
                with self.assertRaises(ActionError): auth.verify(token)
                self.assertEqual(len(game.names),0)
            finally: game.close()

    def test_email_validation_password_length_and_activation_expiry(self):
        with tempfile.TemporaryDirectory() as temp:
            game = MultiplayerGame(Path(temp)/"preview.sqlite3")
            mail = []
            auth = EmailAuth(game, lambda *args: mail.append(args), "http://127.0.0.1:8766")
            try:
                for invalid in ("knight@", "knight", "knight@example"):
                    with self.assertRaisesRegex(ActionError, "properly formatted email"):
                        auth.register(invalid, PASSWORD, "Knight_123")
                with self.assertRaisesRegex(ActionError, "15–128"):
                    auth.register("knight@example.com", "twelve chars", "Knight_123")
                auth.register("KNIGHT@example.com", PASSWORD, "Knight_123")
                token = parse_qs(urlsplit(mail[-1][2]).fragment)["verify"][0]
                activation = auth.verify(token)["activation"]
                game.db.execute("UPDATE email_challenges SET expires=0")
                with self.assertRaises(ActionError):
                    auth.first_login(activation, "knight@example.com", PASSWORD)
                self.assertEqual(len(game.names), 0)
            finally: game.close()

    def test_http_verification_prefills_email_and_first_login_issues_session(self):
        from threading import Thread
        from medieval_world_sim.web.server import GameHTTPServer
        from test_web_client import api
        with tempfile.TemporaryDirectory() as temp:
            game = MultiplayerGame(Path(temp)/"preview.sqlite3", npc_enabled=False)
            mail = []
            server = GameHTTPServer(("127.0.0.1", 0), None, multiplayer=game,
                                    email_delivery=lambda *args: mail.append(args),
                                    onboarding_preview=True)
            thread = Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                port = server.server_port
                body = {"username": "Knight@example.com", "password": PASSWORD,
                        "display_name": "Knight_123"}
                status, result, headers = api(port, "POST", "/api/auth/register", body)
                self.assertEqual(status, 200)
                self.assertTrue(result["email_pending"])
                self.assertNotIn("Set-Cookie", headers)
                verify_token = parse_qs(urlsplit(mail[0][2]).fragment)["verify"][0]
                status, result, headers = api(port, "POST", "/api/auth/verify",
                                              {"token": verify_token})
                self.assertEqual(status, 200)
                self.assertEqual(result["username"], "knight@example.com")
                self.assertNotIn("Set-Cookie", headers)
                self.assertEqual(len(game.names), 0)
                credentials = {"username": result["username"], "password": PASSWORD}
                self.assertEqual(api(port, "POST", "/api/auth/login", credentials)[0], 401)
                status, response, headers = api(port, "POST", "/api/auth/login",
                                                {**credentials, "activation": result["activation"]})
                self.assertEqual(status, 200)
                self.assertIn("oathmere_preview_session=", headers["Set-Cookie"])
                self.assertFalse(response["state"]["player"]["lineage_selected"])
                self.assertEqual(len(game.names), 1)
            finally:
                server.shutdown()
                server.server_close()
                thread.join(timeout=5)
                game.close()
