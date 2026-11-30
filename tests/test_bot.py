"""The Discord layer, run against a small stand-in for discord.py.

CI doesn't install discord.py, so this loads bot.py with a fake `discord`
module that has just what bot.py touches. That's enough to check that DMs go
to the right team, that each team's messages land in its own server's
channels, and that the approval buttons answer the right night.
"""

import asyncio
import contextlib
import importlib
import io
import sys
import types
import unittest


def fake_discord():
    d = types.ModuleType("discord")

    class HTTPException(Exception):
        pass

    class Forbidden(HTTPException):
        pass

    class Intents:
        @staticmethod
        def default():
            return Intents()

    class Embed:
        def __init__(self, title="", description="", color=None):
            self.title, self.description, self.fields = title, description, []

        def add_field(self, name, value, inline=True):
            self.fields.append((name, value))

    class Client:
        def __init__(self, intents=None):
            self.guilds, self.users, self.views = [], {}, []

        def get_user(self, uid):
            return self.users.setdefault(uid, User(uid))

        async def fetch_user(self, uid):
            return self.get_user(uid)

        def add_view(self, view):
            self.views.append(view)

    class User:
        def __init__(self, uid):
            self.id, self.bot, self.sent = uid, False, []

        async def send(self, text, embed=None, view=None):
            self.sent.append((text, view))

    class Channel:
        def __init__(self, name):
            self.name, self.sent = name, []

        async def send(self, text, embed=None):
            self.sent.append(text)

    class Guild:
        def __init__(self, gid, name):
            self.id, self.name, self.text_channels = gid, name, []

        async def create_text_channel(self, name):
            channel = Channel(name)
            self.text_channels.append(channel)
            return channel

    class View:
        def __init__(self, timeout=None):
            self.children = []

        def add_item(self, item):
            self.children.append(item)

    class Button:
        def __init__(self, label, style=None, custom_id=None):
            self.label, self.style, self.custom_id, self.disabled = label, style, custom_id, False

    d.HTTPException, d.Forbidden, d.Intents, d.Embed, d.Client = HTTPException, Forbidden, Intents, Embed, Client
    d.Guild, d.TextChannel, d.Message, d.Interaction = Guild, Channel, object, object
    d.ButtonStyle = types.SimpleNamespace(primary="primary", success="success")
    d.ui = types.SimpleNamespace(View=View, Button=Button)
    d.utils = types.SimpleNamespace(get=lambda items, name: next((i for i in items if i.name == name), None))
    d.User = User
    return d


class Message:
    def __init__(self, author, content):
        self.author, self.content, self.guild = author, content, None
        self.channel = author  # a DM channel sends to the person


class Interaction:
    def __init__(self, user, content):
        self.user = user
        self.message = types.SimpleNamespace(content=content)
        self.edited = None
        self.response = types.SimpleNamespace(defer=self._defer)

    async def _defer(self):
        pass

    async def edit_original_response(self, content=None, view=None):
        self.edited = content


class BotTests(unittest.TestCase):
    def setUp(self):
        self._saved = sys.modules.get("discord")
        sys.modules["discord"] = self.discord = fake_discord()
        sys.modules.pop("whoknows.bot", None)
        self.botmod = importlib.import_module("whoknows.bot")
        from whoknows.teams import Teams
        self.bot = self.botmod.WhoKnowsBot(Teams())
        self.north = self.discord.Guild(1, "North")
        self.south = self.discord.Guild(2, "South")
        self.bot.guilds = [self.north, self.south]
        with contextlib.redirect_stdout(io.StringIO()):
            self.go(self.bot.on_ready())

    def tearDown(self):
        sys.modules.pop("whoknows.bot", None)
        if self._saved is not None:
            sys.modules["discord"] = self._saved
        else:
            sys.modules.pop("discord", None)

    def go(self, coro):
        return asyncio.run(coro)

    def dm(self, uid, text):
        user = self.bot.get_user(uid)
        self.go(self.bot.on_message(Message(user, text)))
        return user.sent[-1][0] if user.sent else None

    def channel(self, guild, name):
        return next(c for c in guild.text_channels if c.name == name)

    def test_someone_in_two_servers_picks_a_team_first(self):
        self.assertIn("Which team", self.dm(10, "seat nina"))
        self.assertIn("South", self.dm(10, "team south"))
        self.assertIn("You're Nina", self.dm(10, "seat nina"))
        self.assertEqual(self.bot.teams.get("2").seats, {"nina": 10})
        self.assertEqual(self.bot.teams.get("1").seats, {})

    def test_each_team_posts_in_its_own_server(self):
        self.dm(10, "team north")
        self.dm(10, "seat nina")
        self.dm(10, "who knows the payments code?")
        self.assertTrue(self.channel(self.north, "backchannel").sent)
        self.assertFalse(self.channel(self.south, "backchannel").sent)

    def test_a_button_answers_its_own_teams_question(self):
        self.dm(10, "team north")
        self.dm(11, "team north")
        self.dm(10, "seat nina")
        self.dm(11, "seat omar")
        self.dm(10, "ask omar's agent to send the same idempotency key on every retry in charge.py")
        self.dm(10, "skip to 7:00")
        omar = self.bot.get_user(11)
        view = next(v for _, v in omar.sent if v is not None and any(
            b.custom_id.endswith(":approve") for b in v.children))
        self.assertEqual(view.team, "1")
        click = Interaction(omar, "approve?")
        button = next(b for b in view.children if b.custom_id.endswith(":approve"))
        self.go(button.callback(click))
        self.assertIn("Approve", click.edited)
        self.assertTrue(all(b.disabled for b in view.children))

    def test_one_server_needs_no_pick(self):
        self.bot.guilds = [self.north]
        self.assertIn("You're Nina", self.dm(12, "seat nina"))

    def test_a_long_message_is_turned_away_before_the_engine(self):
        self.bot.guilds = [self.north]
        self.dm(13, "seat nina")
        before = len(self.channel(self.north, "backchannel").sent)
        reply = self.dm(13, "who knows the payments code? " * 40)
        self.assertIn("reads up to", reply)
        self.assertEqual(len(self.channel(self.north, "backchannel").sent), before)

    def test_someone_typing_too_fast_is_asked_to_slow_down(self):
        self.bot.guilds = [self.north]
        now = [0.0]
        self.bot.limit = self.botmod.RateLimit(burst=3, every=10.0, clock=lambda: now[0])
        for _ in range(3):
            self.assertNotIn("Slow down", self.dm(14, "status"))
        self.assertIn("Slow down", self.dm(14, "status"))
        self.assertIn("Slow down", self.dm(14, "status"))  # still waiting
        now[0] += 10.0
        self.assertNotIn("Slow down", self.dm(14, "status"))
        self.assertNotIn("Slow down", self.dm(15, "status"))  # one person's limit isn't another's


class RateLimitTests(unittest.TestCase):
    def test_refills_over_time_up_to_the_burst(self):
        saved = sys.modules.get("discord")
        sys.modules["discord"] = fake_discord()
        self.addCleanup(lambda: sys.modules.__setitem__("discord", saved) if saved else sys.modules.pop("discord", None))
        sys.modules.pop("whoknows.bot", None)
        bot = importlib.import_module("whoknows.bot")
        now = [0.0]
        limit = bot.RateLimit(burst=2, every=5.0, clock=lambda: now[0])
        self.assertTrue(limit.allow("a") and limit.allow("a"))
        self.assertFalse(limit.allow("a"))
        self.assertEqual(limit.wait("a"), 5)
        now[0] = 1000.0
        self.assertTrue(limit.allow("a") and limit.allow("a"))
        self.assertFalse(limit.allow("a"))
        sys.modules.pop("whoknows.bot", None)


if __name__ == "__main__":
    unittest.main()
