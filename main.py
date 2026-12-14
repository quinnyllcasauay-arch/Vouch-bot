
import os
import sqlite3
import discord
from discord.ext import commands
from discord import app_commands

TOKEN = os.getenv("DISCORD_TOKEN")
DB_PATH = os.getenv("DB_PATH", "vouches.db")

intents = discord.Intents.default()
bot = commands.Bot(command_prefix="!", intents=intents)


def db():
    return sqlite3.connect(DB_PATH)


def setup_database():
    with db() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS settings (
                guild_id INTEGER PRIMARY KEY,
                forum_id INTEGER NOT NULL
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS vouches (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                guild_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                rating INTEGER NOT NULL
            )
        """)


def get_rating(guild_id):
    with db() as conn:
        result = conn.execute(
            "SELECT COUNT(*), AVG(rating) FROM vouches WHERE guild_id = ?",
            (guild_id,)
        ).fetchone()

    return result[0] or 0, result[1] or 0


def get_forum(guild_id):
    with db() as conn:
        result = conn.execute(
            "SELECT forum_id FROM settings WHERE guild_id = ?",
            (guild_id,)
        ).fetchone()

    return result[0] if result else None


class VouchModal(discord.ui.Modal, title="Leave a Vouch"):
    product = discord.ui.TextInput(
        label="Product / Service",
        placeholder="What did you purchase?",
        max_length=100
    )

    review = discord.ui.TextInput(
        label="Your Review",
        placeholder="Write your experience...",
        style=discord.TextStyle.paragraph,
        max_length=1000
    )

    async def on_submit(self, interaction):
        await interaction.response.send_message(
            "Choose your star rating:",
            view=RatingView(
                interaction.guild_id,
                interaction.user.id,
                str(self.product),
                str(self.review)
            ),
            ephemeral=True
        )


class RatingView(discord.ui.View):
    def __init__(self, guild_id, user_id, product, review):
        super().__init__(timeout=300)
        self.guild_id = guild_id
        self.user_id = user_id
        self.product = product
        self.review = review

        for stars in range(1, 6):
            button = discord.ui.Button(
                label=f"{stars} ⭐",
                style=discord.ButtonStyle.primary
            )
            button.callback = self.make_callback(stars)
            self.add_item(button)

    def make_callback(self, stars):
        async def callback(interaction):
            if interaction.user.id != self.user_id:
                return await interaction.response.send_message(
                    "This rating menu isn't yours.",
                    ephemeral=True
                )

            forum_id = get_forum(self.guild_id)
            forum = interaction.guild.get_channel(forum_id) if forum_id else None

            if not isinstance(forum, discord.ForumChannel):
                return await interaction.response.send_message(
                    "Vouch forum not configured. Ask an admin to run /setup_vouch.",
                    ephemeral=True
                )

            await interaction.response.defer(ephemeral=True)

            try:
                count, average = get_rating(self.guild_id)
                new_average = ((average * count) + stars) / (count + 1)

                embed = discord.Embed(
                    title="New Vouch",
                    color=discord.Color.gold()
                )
                embed.add_field(
                    name="Product / Service",
                    value=self.product,
                    inline=False
                )
                embed.add_field(
                    name="Review",
                    value=self.review,
                    inline=False
                )
                embed.add_field(
                    name="Rating",
                    value="⭐" * stars + f" ({stars}/5)",
                    inline=False
                )
                embed.add_field(
                    name="Customer",
                    value=interaction.user.mention,
                    inline=False
                )
                embed.add_field(
                    name="Server Rating",
                    value=f"⭐ {new_average:.2f}/5\nTotal Vouches: {count + 1}",
                    inline=False
                )

                await forum.create_thread(
                    name=f"{self.product[:80]} - {stars} stars",
                    embed=embed
                )

                with db() as conn:
                    conn.execute(
                        "INSERT INTO vouches (guild_id, user_id, rating) VALUES (?, ?, ?)",
                        (self.guild_id, self.user_id, stars)
                    )

                new_count, new_average = get_rating(self.guild_id)

                try:
                    await forum.edit(name=f"⭐・vouches ({new_count})")
                except discord.HTTPException:
                    pass

                await interaction.followup.send(
                    f"Your vouch was posted!\n"
                    f"⭐ Server rating: {new_average:.2f}/5\n"
                    f"Total vouches: {new_count}",
                    ephemeral=True
                )

                self.stop()

            except discord.HTTPException:
                await interaction.followup.send(
                    "I couldn't post your vouch. Check my forum permissions.",
                    ephemeral=True
                )

        return callback


class VouchPanel(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(
        label="Leave a Vouch",
        style=discord.ButtonStyle.success,
        emoji="⭐",
        custom_id="leave_vouch_button"
    )
    async def leave_vouch(self, interaction, button):
        if not interaction.guild:
            return await interaction.response.send_message(
                "This can only be used in a server.",
                ephemeral=True
            )

        if not get_forum(interaction.guild.id):
            return await interaction.response.send_message(
                "Vouches haven't been set up yet.",
                ephemeral=True
            )

        await interaction.response.send_modal(VouchModal())


@bot.tree.command(
    name="setup_vouch",
    description="Set up the vouch and review panel."
)
@app_commands.checks.has_permissions(manage_guild=True)
async def setup_vouch(
    interaction: discord.Interaction,
    panel_channel: discord.TextChannel,
    forum_channel: discord.ForumChannel
):
    with db() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO settings (guild_id, forum_id) VALUES (?, ?)",
            (interaction.guild.id, forum_channel.id)
        )

    count, average = get_rating(interaction.guild.id)

    embed = discord.Embed(
        title="Vouches & Reviews",
        description=(
            "Purchased something or used a service?\n"
            "Click below to leave your review and rating!"
        ),
        color=discord.Color.gold()
    )
    embed.add_field(
        name="⭐ Average Rating",
        value=f"{average:.2f}/5" if count else "No ratings yet",
        inline=True
    )
    embed.add_field(
        name="📝 Total Vouches",
        value=str(count),
        inline=True
    )

    try:
        await panel_channel.send(embed=embed, view=VouchPanel())
        await interaction.response.send_message(
            "Vouch panel created successfully!",
            ephemeral=True
        )
    except discord.Forbidden:
        await interaction.response.send_message(
            "I need permission to send messages and embed links.",
            ephemeral=True
        )


@bot.tree.command(
    name="reset_vouches",
    description="Reset this server's vouch count and average."
)
@app_commands.checks.has_permissions(administrator=True)
async def reset_vouches(interaction: discord.Interaction):
    guild_id = interaction.guild.id

    with db() as conn:
        conn.execute(
            "DELETE FROM vouches WHERE guild_id = ?",
            (guild_id,)
        )

    forum_id = get_forum(guild_id)
    forum = interaction.guild.get_channel(forum_id) if forum_id else None

    if isinstance(forum, discord.ForumChannel):
        try:
            await forum.edit(name="⭐・vouches (0)")
        except discord.HTTPException:
            pass

    await interaction.response.send_message(
        "Vouch count and average rating have been reset for this server. "
        "Old forum posts were not deleted.",
        ephemeral=True
    )


@bot.event
async def on_ready():
    setup_database()
    bot.add_view(VouchPanel())

    try:
        guild_id = os.getenv("GUILD_ID")
        if guild_id:
            guild = discord.Object(id=int(guild_id))
            bot.tree.copy_global_to(guild=guild)
            await bot.tree.sync(guild=guild)
        else:
            await bot.tree.sync()
    except Exception as error:
        print("Command sync error:", error)

    print(f"Logged in as {bot.user}")


if not TOKEN:
    raise RuntimeError("Please set the DISCORD_TOKEN environment variable.")

bot.run(TOKEN)
