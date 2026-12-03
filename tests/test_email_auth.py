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
                with self.assertRaises(ActionError): auth.verify(token, "wrong password")
                actor = auth.verify(token, PASSWORD)
                self.assertEqual(game.names[actor], "Knight_123")
                with self.assertRaises(ActionError): auth.verify(token, PASSWORD)
                session, csrf = game.login("knight@example.com", PASSWORD)
                self.assertIsNotNone(game.identity(session))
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
                with self.assertRaises(ActionError): auth.verify(token, PASSWORD)
                self.assertEqual(len(game.names),0)
            finally: game.close()
