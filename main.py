import os
import sqlite3
import logging
from pathlib import Path

import discord
from discord import app_commands
from discord.ext import commands

TOKEN = os.getenv("DISCORD_TOKEN")
GUILD_ID = os.getenv("GUILD_ID")
DB_PATH = Path(os.getenv("DB_PATH", "/data/vouches.db"))
if not DB_PATH.parent.exists():
    DB_PATH = Path("vouches.db")

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("qs-vouch-bot")

def db():
    con = sqlite3.connect(DB_PATH)
    con.execute("""CREATE TABLE IF NOT EXISTS settings (
        guild_id INTEGER PRIMARY KEY,
        forum_id INTEGER NOT NULL,
        panel_channel_id INTEGER NOT NULL,
        count INTEGER NOT NULL DEFAULT 0
    )""")
    return con

def get_settings(guild_id: int):
    with db() as con:
        return con.execute(
            "SELECT forum_id, panel_channel_id, count FROM settings WHERE guild_id=?",
            (guild_id,)
        ).fetchone()

def save_settings(guild_id: int, forum_id: int, panel_channel_id: int):
    with db() as con:
        con.execute(
            """INSERT INTO settings(guild_id, forum_id, panel_channel_id, count)
               VALUES(?,?,?,0)
               ON CONFLICT(guild_id) DO UPDATE SET
               forum_id=excluded.forum_id,
               panel_channel_id=excluded.panel_channel_id""",
            (guild_id, forum_id, panel_channel_id)
        )

def increment_count(guild_id: int) -> int:
    with db() as con:
        con.execute("UPDATE settings SET count=count+1 WHERE guild_id=?", (guild_id,))
        row = con.execute("SELECT count FROM settings WHERE guild_id=?", (guild_id,)).fetchone()
        return row[0] if row else 0

async def update_counter(bot: commands.Bot, guild: discord.Guild, count: int):
    settings = get_settings(guild.id)
    if not settings:
        return
    forum = guild.get_channel(settings[0])
    if forum is None:
        try:
            forum = await bot.fetch_channel(settings[0])
        except discord.HTTPException:
            return
    try:
        await forum.edit(name=f"⭐️・vouches ({count})")
    except discord.HTTPException as exc:
        log.warning("Could not update forum channel name: %s", exc)

class VouchModal(discord.ui.Modal, title="Leave a Vouch"):
    product = discord.ui.TextInput(
        label="Product purchased",
        placeholder="What did you purchase from Q's Shop?",
        max_length=100
    )
    description = discord.ui.TextInput(
        label="Description / Review",
        placeholder="Tell us about your purchase experience...",
        style=discord.TextStyle.paragraph,
        max_length=1000
    )

    async def on_submit(self, interaction: discord.Interaction):
        if not interaction.guild:
            return await interaction.response.send_message(
                "Please submit your vouch inside Q's Shop.", ephemeral=True
            )
        settings = get_settings(interaction.guild.id)
        if not settings:
            return await interaction.response.send_message(
                "The vouch system hasn't been set up yet. Please contact a moderator.",
                ephemeral=True
            )
        forum = interaction.guild.get_channel(settings[0])
        if not isinstance(forum, discord.ForumChannel):
            return await interaction.response.send_message(
                "The configured vouch channel is not a forum channel. Please contact a moderator.",
                ephemeral=True
            )

        embed = discord.Embed(
            title="⭐ Vouch",
            color=discord.Color.blurple()
        )
        embed.add_field(name="Product Purchased", value=str(self.product), inline=False)
        embed.add_field(name="Description", value=str(self.description), inline=False)
        embed.add_field(name="Customer", value=f"{interaction.user.mention}\n`{interaction.user}`", inline=False)
        embed.set_footer(text=f"User ID: {interaction.user.id}")

        await interaction.response.defer(ephemeral=True, thinking=True)
        try:
            thread, message = await forum.create_thread(
                name="⭐ Vouch",
                embed=embed,
                reason=f"Vouch submitted by {interaction.user}"
            )
            count = increment_count(interaction.guild.id)
            await update_counter(interaction.client, interaction.guild, count)
            await interaction.followup.send(
                "✅ Your vouch has been submitted to Q's Shop. Thank you!",
                ephemeral=True
            )
        except discord.HTTPException as exc:
            log.exception("Vouch submission failed")
            await interaction.followup.send(
                "Sorry, I couldn't publish your vouch. Please contact a moderator.",
                ephemeral=True
            )

class VouchView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(
        label="Leave a Vouch",
        emoji="⭐",
        style=discord.ButtonStyle.primary,
        custom_id="qs_shop:leave_vouch"
    )
    async def leave_vouch(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(VouchModal())

class VouchBot(commands.Bot):
    async def setup_hook(self):
        self.add_view(VouchView())
        if GUILD_ID:
            guild = discord.Object(id=int(GUILD_ID))
            self.tree.copy_global_to(guild=guild)
            synced = await self.tree.sync(guild=guild)
            log.info("Synced %s command(s) to guild %s", len(synced), GUILD_ID)
        else:
            synced = await self.tree.sync()
            log.info("Synced %s global command(s)", len(synced))

intents = discord.Intents.default()
bot = VouchBot(command_prefix="!", intents=intents)

@bot.event
async def on_ready():
    log.info("Logged in as %s", bot.user)

@bot.tree.command(name="setup_vouch", description="Set up Q's Shop vouch panel and forum counter.")
@app_commands.checks.has_permissions(manage_guild=True)
@app_commands.describe(
    panel_channel="Text channel where the Leave a Vouch button should appear",
    forum_channel="Forum channel where submitted vouches should be posted"
)
async def setup_vouch(
    interaction: discord.Interaction,
    panel_channel: discord.TextChannel,
    forum_channel: discord.ForumChannel
):
    if not interaction.guild:
        return await interaction.response.send_message("Use this command in your server.", ephemeral=True)

    save_settings(interaction.guild.id, forum_channel.id, panel_channel.id)
    settings = get_settings(interaction.guild.id)
    count = settings[2]

    embed = discord.Embed(
        title="Q's Shop | Vouch System",
        description=(
            "Purchased something from Q's Shop? We'd love to hear about your experience!\n\n"
            "Press the **⭐ Leave a Vouch** button below and fill out the form. "
            "Your Discord username will be attached automatically.\n\n"
            "**Payment method:** GCash only."
        ),
        color=discord.Color.blurple()
    )
    embed.set_footer(text="Q's Shop • Customer feedback")
    await panel_channel.send(embed=embed, view=VouchView())

    try:
        await forum_channel.edit(name=f"⭐️・vouches ({count})")
    except discord.HTTPException:
        pass

    await interaction.response.send_message(
        f"✅ Vouch panel posted in {panel_channel.mention}. "
        f"Submissions will appear in {forum_channel.mention}.",
        ephemeral=True
    )

@setup_vouch.error
async def setup_vouch_error(interaction: discord.Interaction, error: app_commands.AppCommandError):
    if isinstance(error, app_commands.MissingPermissions):
        message = "You need the **Manage Server** permission to use this command."
    else:
        message = "Setup failed. Check that the bot has permission to send messages and manage the forum channel."
        log.exception("setup_vouch error", exc_info=error)
    if interaction.response.is_done():
        await interaction.followup.send(message, ephemeral=True)
    else:
        await interaction.response.send_message(message, ephemeral=True)

if not TOKEN:
    raise RuntimeError("Missing DISCORD_TOKEN environment variable.")
bot.run(TOKEN)
