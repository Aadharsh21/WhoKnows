"""WhoKnows on Discord.

Runs the demo team as live agents in Discord. Each server the bot is in is its
own team with its own night. Each person DMs the bot, takes a seat ("seat
nina"), and from then on talks to their own agent. Seats nobody takes are
played by simulated teammates. Three channels in each server show the rest:

  #backchannel   every message between agents, and everything a gate blocked
  #team-board    the team board after each check
  #teammates     what the simulated teammates see on their phones

    pip install -r requirements-bot.txt
    DISCORD_BOT_TOKEN=...  python3 -m whoknows.bot

Optional: ANTHROPIC_API_KEY lets agents understand free-form messages and draft
changes the demo has no recipe for. WHOKNOWS_DB (a file path) keeps every
team's night across restarts. WHOKNOWS_GUILD_ID limits the bot to one server.
WHOKNOWS_TIME_ZONE (like America/Phoenix) runs every team on the real time of
day instead of the demo's story time: people fall asleep and wake up on the
real clock, and their morning summaries arrive on their own.
Someone in more than one server with the bot picks their team in a DM:
"team <server name>".
"""

from __future__ import annotations

import asyncio
import os
import sys
import time

import discord

from .clock import RealClock
from .live import Out
from .teams import Teams

CHANNELS = ("backchannel", "team-board", "teammates")
LAMP = 0xFFC46B
MAX_MESSAGE = 600     # characters of one DM the agent reads; the website's demo uses the same cap
MODEL_TIMEOUT = 45.0  # seconds before a model call gives up and the rules answer instead
MODEL_RETRIES = 2


class RateLimit:
    """A small token bucket per person: a burst of `burst` messages, then one every `every` seconds.
    The bot is public, so one person typing fast (or a script) can't hog a team or the model budget."""

    def __init__(self, burst: int = 5, every: float = 6.0, clock=time.monotonic):
        self.burst, self.every, self.clock = burst, every, clock
        self.buckets: dict[object, tuple[float, float]] = {}  # who -> (tokens, when counted)

    def allow(self, who) -> bool:
        now = self.clock()
        tokens, then = self.buckets.get(who, (float(self.burst), now))
        tokens = min(float(self.burst), tokens + (now - then) / self.every)
        if tokens < 1.0:
            self.buckets[who] = (tokens, now)
            return False
        self.buckets[who] = (tokens - 1.0, now)
        return True

    def wait(self, who) -> int:
        """Whole seconds until this person can send again."""
        tokens, _ = self.buckets.get(who, (float(self.burst), 0.0))
        return max(1, int((1.0 - tokens) * self.every + 0.999))


def _clip(text: str, limit: int = 1900) -> str:
    return text if len(text) <= limit else text[: limit - 3] + "..."


class Choices(discord.ui.View):
    def __init__(self, bot: "WhoKnowsBot", team: str, qid: str, options: list):
        super().__init__(timeout=None)
        self.bot, self.team, self.qid = bot, team, qid
        for value, label in options:
            button = discord.ui.Button(label=label[:80], style=discord.ButtonStyle.primary,
                                       custom_id=f"{team}:{qid}:{value}")
            button.callback = self._pick(value)
            self.add_item(button)

    def _pick(self, value: str):
        async def callback(interaction: discord.Interaction):
            # Discord wants an answer within 3 seconds; drafting a change can take longer than that.
            await interaction.response.defer()
            result = await self.bot.call(self.team, "answer", interaction.user.id, self.qid, value)
            for child in self.children:
                child.disabled = True
                if getattr(child, "custom_id", "") == f"{self.team}:{self.qid}:{value}":
                    child.style = discord.ButtonStyle.success
            await interaction.edit_original_response(
                content=_clip(f"{interaction.message.content}\n> {result}"), view=self)
        return callback


class WhoKnowsBot(discord.Client):
    def __init__(self, teams: Teams, guild_id: int | None = None):
        super().__init__(intents=discord.Intents.default())
        self.teams = teams
        self.guild_id = guild_id
        self.channels: dict[str, dict[str, discord.TextChannel]] = {}  # team -> channel name -> channel
        self.locks: dict[str, asyncio.Lock] = {}  # one per team, so teams don't wait on each other
        self.limit = RateLimit()

    TICK = 30  # seconds between bringing real-time teams up to the minute

    async def setup_hook(self):
        if self.teams.real_time is not None:
            self.loop.create_task(self._ticking())

    async def _ticking(self):
        while not self.is_closed():
            for team in self.teams.loaded():
                try:
                    await self.call(team, "tick")
                except Exception as e:  # one team's bad minute shouldn't stop the clock for the rest
                    print(f"Couldn't move {team} to the current time: {e}", file=sys.stderr)
            await asyncio.sleep(self.TICK)

    def _servers(self) -> list[discord.Guild]:
        return [g for g in self.guilds if not self.guild_id or g.id == self.guild_id]

    async def call(self, team: str, method: str, *args):
        """Run one engine call for a team on a worker thread, then send what it queued. A model call can take a
        few seconds, and on the event loop that would stall every other conversation and Discord's heartbeat."""
        lock = self.locks.setdefault(team, asyncio.Lock())
        async with lock:
            result, out = await asyncio.to_thread(self.teams.call, team, method, *args)
        await self.deliver(team, out)
        return result

    async def on_ready(self):
        servers = self._servers()
        if not servers:
            print("The bot isn't in a server yet. Invite it, then restart.", file=sys.stderr)
            return
        for guild in servers:
            await self._open(guild)
        print(f"WhoKnows is live in {', '.join(g.name for g in servers)}. DM the bot and say: seat nina")

    async def on_guild_join(self, guild: discord.Guild):
        if not self.guild_id or guild.id == self.guild_id:
            await self._open(guild)

    async def _open(self, guild: discord.Guild) -> None:
        team = str(guild.id)
        found = {}
        for name in CHANNELS:
            channel = discord.utils.get(guild.text_channels, name=name)
            if channel is None:
                try:
                    channel = await guild.create_text_channel(name)
                except discord.Forbidden:
                    print(f"No #{name} channel in {guild.name} and no permission to create it; skipping it.",
                          file=sys.stderr)
                    continue
            found[name] = channel
        self.channels[team] = found
        # Buttons sent before a restart still work: the journal brought their questions back, so listen again.
        live = await asyncio.to_thread(self.teams.get, team)
        for qid, (person, item) in list(live.pending.items()):
            self.add_view(Choices(self, team, qid, list(item.options)))

    def team_of(self, user_id) -> str | None:
        servers = self._servers()
        picked = self.teams.homes.get(user_id)
        if picked and any(str(g.id) == picked for g in servers):
            return picked
        return str(servers[0].id) if len(servers) == 1 else None

    async def on_message(self, message: discord.Message):
        if message.author.bot or message.guild is not None:
            return
        if not self.limit.allow(message.author.id):
            await message.channel.send(f"Slow down a little: your agent can take another message in "
                                       f"{self.limit.wait(message.author.id)} seconds.")
            return
        text = message.content.strip()
        if len(text) > MAX_MESSAGE:
            await message.channel.send(f"That's a long one. Your agent reads up to {MAX_MESSAGE} characters, "
                                       "so try saying it in a sentence or two.")
            return
        if text.lower().startswith("team "):
            await message.channel.send(self._pick_team(message.author.id, text[5:].strip()))
            return
        team = self.team_of(message.author.id)
        if team is None:
            names = ", ".join(g.name for g in self._servers())
            await message.channel.send(f"Which team are you playing with? Say: team <server name>. Servers: {names}")
            return
        reply = await self.call(team, "handle", message.author.id, text)
        if reply:
            await message.channel.send(_clip(reply))

    def _pick_team(self, user_id, name: str) -> str:
        guild = next((g for g in self._servers() if g.name.lower() == name.lower()), None)
        if guild is None:
            return f"No server called {name}. Servers: {', '.join(g.name for g in self._servers())}"
        self.teams.homes[user_id] = str(guild.id)
        return f"You're playing with {guild.name} now. Say: seat nina"

    def _card(self, team: str, card: dict) -> discord.Embed:
        owner = self.teams.get(team).name(card["owner"])
        embed = discord.Embed(title=f"{owner}'s {card['path']}  +{card['added']} -{card['removed']}",
                              description=_clip(card.get("message", ""), 300), color=LAMP)
        if card.get("diff"):
            embed.add_field(name="The change", value=f"```diff\n{_clip(card['diff'], 950)}\n```", inline=False)
        elif card.get("held_back"):
            embed.add_field(name="The change", value=card["held_back"], inline=False)
        return embed

    async def deliver(self, team: str, items: list[Out]):
        batches: dict[str, list[str]] = {}
        for item in items:
            try:
                if item.kind == "dm":
                    await self._dm(team, item)
                elif item.card:
                    await self._post(team, item.to, item.text, embed=self._card(team, item.card))
                else:
                    batches.setdefault(item.to, []).append(item.text)
            except discord.HTTPException as e:
                # One closed DM or missing permission shouldn't lose everything queued after it.
                print(f"Couldn't deliver a message to {item.to}: {e}", file=sys.stderr)
        for name, lines in batches.items():
            chunk = ""
            for line in lines:
                if len(chunk) + len(line) + 1 > 1900:
                    await self._post(team, name, chunk)
                    chunk = ""
                chunk += line + "\n"
            if chunk:
                await self._post(team, name, chunk)

    async def _post(self, team: str, name: str, text: str, embed=None):
        channel = self.channels.get(team, {}).get(name)
        if not channel:
            return
        try:
            await channel.send(_clip(text), embed=embed)
        except discord.HTTPException as e:
            print(f"Couldn't post in #{name}: {e}", file=sys.stderr)

    async def _dm(self, team: str, item: Out):
        user = self.get_user(item.to) or await self.fetch_user(item.to)
        text = item.text
        if item.diffs:
            blocks = "\n".join(f"```diff\n{_clip(d, 700)}\n```" for d in item.diffs.values())
            text = f"{text}\n{blocks}"
        view = Choices(self, team, item.question, item.options) if item.question else None
        embed = self._card(team, item.card) if item.card else None
        await user.send(_clip(text), embed=embed, view=view)


def main() -> int:
    token = os.environ.get("DISCORD_BOT_TOKEN")
    if not token:
        print("Set DISCORD_BOT_TOKEN first. See the README for setting up the bot.", file=sys.stderr)
        return 1
    ai = None
    if os.environ.get("ANTHROPIC_API_KEY"):
        try:
            import anthropic
            # A slow or failing model never stalls a team: calls time out, and the rules answer instead.
            ai = anthropic.Anthropic(timeout=MODEL_TIMEOUT, max_retries=MODEL_RETRIES)
        except ImportError:
            print("ANTHROPIC_API_KEY is set but the anthropic package isn't installed; using rules only.",
                  file=sys.stderr)
    journal = None
    if os.environ.get("WHOKNOWS_DB"):
        from .store import Journal
        journal = Journal(os.environ["WHOKNOWS_DB"])
        print(f"Keeping every team's night in {os.environ['WHOKNOWS_DB']}.")
    real_time = None
    if os.environ.get("WHOKNOWS_TIME_ZONE"):
        try:
            real_time = RealClock(os.environ["WHOKNOWS_TIME_ZONE"])
        except Exception:
            print(f"{os.environ['WHOKNOWS_TIME_ZONE']} isn't a time zone (try America/Phoenix).", file=sys.stderr)
            return 1
        print(f"Running on the real time in {real_time.zone}.")
    guild = os.environ.get("WHOKNOWS_GUILD_ID")
    WhoKnowsBot(Teams(ai=ai, journal=journal, real_time=real_time), guild_id=int(guild) if guild else None).run(token)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
