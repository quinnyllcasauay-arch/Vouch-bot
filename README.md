# Q's Shop Vouch Bot

A Discord bot that displays a **Leave a Vouch** button, opens a popup form, creates a forum post, automatically includes the submitter's Discord identity, and updates the forum channel name to `⭐️・vouches (N)`.

## Features
- Persistent button (survives bot restarts)
- Popup form: Product Purchased + Description / Review
- Automatically includes the submitter's Discord mention, username, and user ID
- Creates one new post in the configured Discord Forum channel per successful submission
- Allows repeat submissions
- Increments the counter after each successful forum post

## 1. Create the Discord bot
1. Open the Discord Developer Portal: https://discord.com/developers/applications
2. Create an application, open **Bot**, and add a bot.
3. Copy its token and keep it private. Never paste it into GitHub or share it.
4. Under **OAuth2 > URL Generator**, select `bot` and `applications.commands`.
5. Bot permissions: **View Channels**, **Send Messages**, **Embed Links**, **Create Public Threads**, **Send Messages in Threads**, **Manage Channels**.
6. Use the generated URL to invite the bot to Q's Shop.

## 2. Upload to GitHub
Upload `main.py`, `requirements.txt`, `Procfile`, and `railway.json` to a new GitHub repository. Do not upload a real `.env` file or your bot token.

## 3. Deploy on Railway
1. Create a Railway project and deploy from your GitHub repository.
2. Add variable `DISCORD_TOKEN` with your bot token.
3. Add variable `GUILD_ID` with `1581829702358933509` (Q's Shop server ID).
4. Add variable `DB_PATH` with `/data/vouches.db`.
5. Add a Railway Volume mounted at `/data` so the vouch counter persists across redeploys/restarts.
6. Deploy and check the logs for `Logged in as ...`.

## 4. Set up in Discord
1. Create a normal text channel for the vouch panel, e.g. `#leave-a-vouch`.
2. Create a **Forum** channel for submissions.
3. Give the bot the permissions listed above in both channels. It needs **Manage Channels** to rename the forum channel.
4. In your server, run:
   `/setup_vouch panel_channel:#leave-a-vouch forum_channel:#vouching`

The bot syncs `/setup_vouch` specifically to Q's Shop, then posts the panel and renames the forum channel to `⭐️・vouches (0)`.

## Notes
- The counter starts at zero for this bot's submissions; it does not automatically count older forum posts.
- Every successful submission increments the count, including multiple submissions from the same member.
- Discord may rate-limit channel renames if many vouches arrive close together. If a rename is rate-limited, the post is still created and the next successful update can catch up.
- The bot stores its count in SQLite. A Railway Volume is important so the database is not lost when the container is replaced.
