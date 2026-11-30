"""People, teams, invites, sessions and connections for real teams."""

import unittest
from unittest import mock

from whoknows.accounts import AccountError, Accounts


class AccountsTests(unittest.TestCase):
    def setUp(self):
        self.a = Accounts(":memory:")
        self.maya = self.a.sign_in("github", "101", "Maya Chen", "maya@example.com", "MayaC")
        self.sam = self.a.sign_in("google", "g-202", "Sam Ortiz", "Sam@Example.com")

    def tearDown(self):
        self.a.close()

    def test_signing_in_again_is_the_same_person(self):
        again = self.a.sign_in("github", "101", "Maya C", "maya@example.com", "mayac")
        self.assertEqual(again["id"], self.maya["id"])

    def test_a_second_account_links_to_the_person_signed_in(self):
        linked = self.a.sign_in("github", "303", "", None, "sam-o", user_id=self.sam["id"])
        self.assertEqual(linked["id"], self.sam["id"])
        self.assertEqual(self.a.handles(self.sam["id"]), ({"sam-o"}, {"sam@example.com"}))
        with self.assertRaisesRegex(AccountError, "belongs to someone else"):
            self.a.sign_in("github", "101", "", user_id=self.sam["id"])

    def test_sessions_are_stored_only_as_a_hash(self):
        token = self.a.new_session(self.maya["id"])
        self.assertEqual(self.a.session_user(token)["id"], self.maya["id"])
        stored = self.a.db.execute("SELECT token_hash FROM sessions").fetchone()[0]
        self.assertNotIn(token, stored)
        self.a.end_session(token)
        self.assertIsNone(self.a.session_user(token))
        self.assertIsNone(self.a.session_user("made-up"))

    def test_an_expired_session_signs_nobody_in(self):
        token = self.a.new_session(self.maya["id"])
        with mock.patch("whoknows.accounts.time.time", return_value=10 ** 12):
            self.assertIsNone(self.a.session_user(token))

    def test_a_team_with_an_invite(self):
        team = self.a.create_team(self.maya["id"], "  Shop   team ")
        self.assertEqual(team["name"], "Shop team")
        with self.assertRaisesRegex(AccountError, "owners can invite"):
            self.a.invite(team["id"], self.sam["id"])
        invite = self.a.invite(team["id"], self.maya["id"])
        self.assertEqual(self.a.join(invite["code"], self.sam["id"])["id"], team["id"])
        self.assertEqual([m["role"] for m in self.a.members(team["id"])], ["owner", "member"])
        self.assertEqual([t["id"] for t in self.a.teams_of(self.sam["id"])], [team["id"]])

    def test_invites_run_out_and_expire(self):
        team = self.a.create_team(self.maya["id"], "Shop")
        one = self.a.invite(team["id"], self.maya["id"], uses=1)
        self.a.join(one["code"], self.sam["id"])
        third = self.a.sign_in("github", "404", "Lee")
        with self.assertRaisesRegex(AccountError, "doesn't work anymore"):
            self.a.join(one["code"], third["id"])
        later = self.a.invite(team["id"], self.maya["id"])
        with mock.patch("whoknows.accounts.time.time", return_value=10 ** 12):
            with self.assertRaises(AccountError):
                self.a.join(later["code"], third["id"])
        with self.assertRaises(AccountError):
            self.a.join("not-a-code", third["id"])

    def test_connections_belong_to_the_team_and_bump_its_version(self):
        team = self.a.create_team(self.maya["id"], "Shop")
        version = self.a.team(team["id"])["version"]
        conn = self.a.connect(team["id"], self.maya["id"], "github", "https://github.com/acme/shop.git")
        self.assertEqual(conn["ref"], "acme/shop")
        self.assertGreater(self.a.team(team["id"])["version"], version)
        with self.assertRaisesRegex(AccountError, "already connected"):
            self.a.connect(team["id"], self.maya["id"], "github", "acme/shop")
        with self.assertRaisesRegex(AccountError, "not on that team"):
            self.a.connect(team["id"], self.sam["id"], "github", "acme/other")
        with self.assertRaisesRegex(AccountError, "isn't a GitHub repo"):
            self.a.connect(team["id"], self.maya["id"], "github", "../../etc")

    def test_only_who_connected_it_or_an_owner_can_take_it_away(self):
        team = self.a.create_team(self.maya["id"], "Shop")
        self.a.join(self.a.invite(team["id"], self.maya["id"])["code"], self.sam["id"])
        mine = self.a.connect(team["id"], self.maya["id"], "github", "acme/shop")
        with self.assertRaisesRegex(AccountError, "Only whoever connected it"):
            self.a.disconnect(team["id"], self.sam["id"], mine["id"])
        self.a.disconnect(team["id"], self.maya["id"], mine["id"])
        self.assertEqual(self.a.connections(team["id"]), [])

    def test_the_only_owner_cant_leave_people_behind(self):
        team = self.a.create_team(self.maya["id"], "Shop")
        self.a.join(self.a.invite(team["id"], self.maya["id"])["code"], self.sam["id"])
        with self.assertRaisesRegex(AccountError, "only owner"):
            self.a.leave(team["id"], self.maya["id"])
        self.a.leave(team["id"], self.sam["id"])
        self.assertEqual(len(self.a.members(team["id"])), 1)

    def test_names_cant_be_used_to_inject_sql(self):
        team = self.a.create_team(self.maya["id"], "x'); DROP TABLE users; --")
        self.assertEqual(self.a.team(team["id"])["name"], "x'); DROP TABLE users; --")
        self.assertIsNotNone(self.a.user(self.maya["id"]))


if __name__ == "__main__":
    unittest.main()
