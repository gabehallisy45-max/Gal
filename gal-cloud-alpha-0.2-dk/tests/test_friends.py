import unittest

from fastapi import FastAPI
from fastapi.testclient import TestClient

from gal_web.friends import friend_router


class FriendTests(unittest.TestCase):
    def setUp(self):
        app = FastAPI()
        app.include_router(friend_router())
        self.client = TestClient(app)
        self.host = self.client.post("/api/friends/create", json={}).json()
        self.path = "/api/friends/" + self.host["game"]["id"]
        self.code = self.host["game"]["invite"]

    def call(self, action, seat, **payload):
        return self.client.post(self.path + "/" + action, json={"token": seat["token"], **payload})

    def test_private_two_player_game(self):
        self.assertEqual(self.call("move", self.host, revision=0, uci="e2e4").status_code, 409)
        guest = self.client.post("/api/friends/join", json={"code": self.code}).json()
        self.assertEqual(guest["game"]["color"], "black")
        self.assertIsNone(guest["game"]["invite"])
        self.assertEqual(self.client.post("/api/friends/join", json={"code": self.code}).status_code, 404)
        self.assertEqual(self.call("state", {"token": "a" * 43}).status_code, 403)
        self.assertEqual(self.call("move", guest, revision=1, uci="e7e5").status_code, 409)
        self.assertEqual(self.call("move", self.host, revision=1, uci="e2e6").status_code, 422)
        white = self.call("move", self.host, revision=1, uci="e2e4")
        self.assertEqual(white.status_code, 200)
        self.assertEqual(self.call("move", guest, revision=1, uci="e7e5").status_code, 409)
        black = self.call("move", guest, revision=2, uci="e7e5").json()
        self.assertEqual(len(black["history"]), 2)
        self.assertEqual(self.call("state", self.host).json()["fen"], black["fen"])
        self.assertEqual(self.call("resign", guest, revision=3).json()["result"], "1-0")
        self.assertEqual(self.call("move", self.host, revision=4, uci="g1f3").status_code, 409)
