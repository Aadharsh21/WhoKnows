# Hosting the WhoKnows API

The website is static and lives on GitHub Pages. The API is a server that has
to stay running and keep a small database, so it needs a host with a
persistent disk. These steps use Railway. The same `Dockerfile.api` runs on
any container host with a volume (Fly.io, Render's paid plans, a VPS).

It takes about 15 minutes. You'll need a Railway account and a GitHub account
that can see this repo.

## 1. Deploy the container

1. On Railway: **New Project → Deploy from GitHub repo →** pick `WhoKnows`.
2. Open the new service's **Variables** and add `RAILWAY_DOCKERFILE_PATH` =
   `Dockerfile.api`. Without it Railway builds the root `Dockerfile`, which is
   the Discord bot.
3. **Settings → Volumes → Add volume**, mounted at `/data`. That's where the
   accounts database lives (`WHOKNOWS_ACCOUNTS_DB=/data/accounts.db` is set in
   the Dockerfile). Without a volume, every redeploy forgets every account.
4. **Settings → Networking → Generate Domain.** You get an address like
   `whoknows-api-production.up.railway.app`. Copy it; the next step needs it.
5. **Settings → Deploy → Healthcheck Path:** `/api/health`.

The first deploy fails until step 3 of the next section is done. That's the
server refusing to start without a secret, which is what it should do.

## 2. Make a GitHub sign-in app

1. On GitHub: **Settings → Developer settings → OAuth Apps → New OAuth App.**
2. **Homepage URL:** `https://<your domain>`
3. **Authorization callback URL:** `https://<your domain>/auth/github/callback`
4. Create it, then **Generate a new client secret.** Copy the client ID and
   the secret. The secret is shown once.

Google and Microsoft work the same way, with callbacks at
`/auth/google/callback` and `/auth/microsoft/callback`. GitHub alone is enough
to start, and it's the one that matches people to their commits.

## 3. Set the variables

Back in the Railway service's **Variables**:

| Variable | Value |
|---|---|
| `WHOKNOWS_SECRET` | 48+ random characters: `python3 -c "import secrets; print(secrets.token_urlsafe(48))"` |
| `WHOKNOWS_BASE_URL` | `https://<your domain>` (no trailing slash) |
| `WHOKNOWS_GITHUB_CLIENT_ID` | from step 2 |
| `WHOKNOWS_GITHUB_CLIENT_SECRET` | from step 2 |
| `GITHUB_TOKEN` | a GitHub personal access token with read access to the team's repos (see below) |

Railway redeploys when variables change. Never commit any of these to the repo.

**Set `GITHUB_TOKEN`, even for public repos.** Without one, GitHub allows 60
requests an hour, and reading each commit's list of files is one request, so
a repo with more than about 60 recent commits runs out the first time a team
asks something. With a token it's 5,000 an hour. Make one at GitHub →
Settings → Developer settings → Personal access tokens (fine-grained), with
read-only Contents access to the repos teams will connect.

## 4. Check it

- `https://<your domain>/api/health` answers `{"ok": true}`.
- `https://<your domain>/api/signin` lists GitHub.
- `https://<your domain>/auth/github/start?next=/api/me` takes you to GitHub
  and back, and shows your new WhoKnows account.

There are no app screens yet, so that JSON is the whole experience for now.
The routes the app will use are at the top of `whoknows/api.py`.

## Cost

Railway bills a plan fee plus what the service uses. Check
[railway.com/pricing](https://railway.com/pricing) for the current numbers.
At the time of writing:

- **Free** ($0, no card): $1 of usage a month, one 0.5 GB volume, and the
  service sleeps after 5 to 10 minutes with no traffic and wakes on the next
  request. When the $1 runs out the service stops until next month, and the
  volume is kept. New accounts get a 30-day trial with more first.
- **Hobby** ($5 a month, $5 of usage included): no sleeping, custom domains,
  volumes at $0.15 per GB a month.

The API runs fine on Free. The catch is waking up: a team's agents live in
memory, so the first question after the service wakes rebuilds them from
GitHub, which takes a few seconds, and then it's fast again. Accounts,
teams and sessions are on the volume, so nobody is signed out by a sleep.

The Discord bot is different: it keeps a connection open to Discord, so it
never sleeps and would use up the Free plan's $1. Keep it off the Free plan.

## Backups

Everything that can't be rebuilt is in `/data/accounts.db`: accounts, teams,
invites and connected repos. Agents are rebuilt from the connected repos, so
they need no backup. Railway can snapshot the volume. Before relying on it,
download a copy now and then.
