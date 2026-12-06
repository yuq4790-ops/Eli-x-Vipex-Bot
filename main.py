from os.path import join
import os
import sqlite3
import discord
from discord.ext import commands, tasks
from TikTokLive import TikTokLiveClient
from TikTokLive.events import ConnectEvent
import asyncio
from datetime import timedelta
from discord import app_commands
from TikTokLive.client.errors import UserOfflineError
import TikTokLive

TOKEN = os.getenv("TOKEN")

LIVE_CHANNEL_ID = 1564335456718688427
GUILD_ID = 1535780243703472220

TIKTOK_USERS = [
    "calli_eh",
    "vipexak"
]

PING_ROLE = "@everyone"

WELCOME_CHANNEL_ID = 1564334940408258683
VOICE_CHANNEL_ID = 1566120649053708368
TRUSTED_ROLE_ID = 1564750335430369300

VERIFY_CHANNEL_ID = 1579158785539182702
UNVERIFIED_ROLE_ID = 1565023051689623762
VERIFIED_ROLE_ID = 1564751044045705418

VERIFY_BUTTON_ID = "server_verify_button"

intents = discord.Intents.default()
intents.members = True
intents.message_content = True

bot = commands.Bot(command_prefix="$", intents=intents)

live_sent = {}
live_tasks_started = False

verify_db = sqlite3.connect("verify.db")
verify_db.execute(
    "CREATE TABLE IF NOT EXISTS stats (id INTEGER PRIMARY KEY, verified_count INTEGER)"
)
verify_db.execute(
    "INSERT OR IGNORE INTO stats (id, verified_count) VALUES (1, 0)"
)
verify_db.commit()

verify_lock = asyncio.Lock()


def get_verify_count():
    result = verify_db.execute(
        "SELECT verified_count FROM stats WHERE id = 1"
    ).fetchone()
    return result[0]


def increase_verify_count():
    verify_db.execute(
        "UPDATE stats SET verified_count = verified_count + 1 WHERE id = 1"
    )
    verify_db.commit()


def is_allowed():
    async def predicate(ctx):
        return ctx.author.id in ALLOWED_USERS

    return commands.check(predicate)


async def start_live_client(username):
    client = TikTokLiveClient(unique_id=username)

    while True:
        try:
            is_live = await client.is_live()

            if is_live:
                if not live_sent.get(username, False):
                    live_sent[username] = True

                    channel = bot.get_channel(LIVE_CHANNEL_ID)

                    await channel.send(
                        f"{PING_ROLE}\n"
                        f" **{username}** ist jetzt LIVE!\n"
                        f"https://www.tiktok.com/@{username}/live"
                    )

                    print(f"{username} ist LIVE")

            else:
                if live_sent.get(username, False):
                    print(f"{username} ist offline")

                live_sent[username] = False

        except Exception as e:
            print(f"{username}: {e}")

        await asyncio.sleep(30)


@bot.command()
@commands.has_permissions(manage_channels=True)
async def lock(ctx, channel: discord.TextChannel = None, *, note=None):
    if channel is None:
        channel = ctx.channel

    overwrite = channel.overwrites_for(ctx.guild.default_role)
    overwrite.send_messages = False

    await channel.set_permissions(
        ctx.guild.default_role,
        overwrite=overwrite
    )

    embed = discord.Embed(
        title="Channel locked",
        color=discord.Color.dark_purple()
    )

    embed.add_field(
        name="Channel",
        value=channel.mention,
        inline=False
    )

    embed.add_field(
        name="locked from",
        value=ctx.author.mention,
        inline=False
    )

    embed.add_field(
        name="Notice",
        value=note if note else "No Notice.",
        inline=False
    )

    if ctx.guild.icon:
        embed.set_thumbnail(url=ctx.guild.icon.url)

    if ctx.guild.banner:
        embed.set_image(url=ctx.guild.banner.url)

    embed.set_footer(
        text=f"{ctx.guild.name}"
    )

    await ctx.send(embed=embed)


@bot.event
async def on_member_join(member):
    channel = bot.get_channel(WELCOME_CHANNEL_ID)

    if channel is None:
        return

    container = discord.ui.Container(
        discord.ui.TextDisplay(
            "# Willkommen!\n"
            f"**Hey {member.mention}. Schön das du hier bist!**\n"
        ),
        discord.ui.Separator(),
        discord.ui.Section(
            discord.ui.TextDisplay(
                "- **Info:**\n"
                "> Mit der Verifizierung stimmst du unserem Regelwerk zu.\n"
                "> Du kannst dieses jederzeit unter <#1564891463081402448> einsehen.\n\n"
                "- **Verifizierung:**\n"
                "> Bevor du richtig loslegen kannst, musst du dich noch freischalten\n"
                "> um Zugriff auf alle Kanäle zu erhalten."
            ),
            accessory=discord.ui.Thumbnail(
                media="https://cdn.discordapp.com/attachments/1436787199206096959/1566121294100045864/8c92b7a5-f167-45de-b258-6b885fdaf242.jpg?ex=6aea069d&is=6ae8b51d&hm=85225251c988f18b6d92616a2766aa6f6c0ca9e72400263408b9058f9537bc91&animated=true"
            )
        ),
        discord.ui.Separator(),
        discord.ui.ActionRow(
            discord.ui.Button(
                label="Vipex TikTok",
                style=discord.ButtonStyle.link,
                url="https://www.tiktok.com/@vipexak"
            ),
            discord.ui.Button(
                label="Calluci TikTok",
                style=discord.ButtonStyle.link,
                url="https://www.tiktok.com/@calli_eh"
            ),
            discord.ui.Button(
                label="Zum Regelwerk",
                style=discord.ButtonStyle.link,
                url="https://discord.gg/ScURUHSkgZ"
            )
        )
    )

    view = discord.ui.LayoutView()
    view.add_item(container)

    await channel.send(view=view)


class VerifyButton(discord.ui.Button):
    def __init__(self):
        super().__init__(
            label="Verify",
            style=discord.ButtonStyle.success,
            custom_id=VERIFY_BUTTON_ID
        )

    async def callback(self, interaction: discord.Interaction):
        if interaction.guild is None:
            await interaction.response.send_message(
                "This button works only on this server.",
                ephemeral=True
            )
            return

        member = interaction.user
        guild = interaction.guild

        unverified_role = guild.get_role(UNVERIFIED_ROLE_ID)
        verified_role = guild.get_role(VERIFIED_ROLE_ID)

        if unverified_role is None or verified_role is None:
            await interaction.response.send_message(
                "The verify Roles was not founded.",
                ephemeral=True
            )
            return

        async with verify_lock:
            if verified_role in member.roles:
                await interaction.response.send_message(
                    "You are still verified.",
                    ephemeral=True
                )
                return

            try:
                if unverified_role in member.roles:
                    await member.remove_roles(
                        unverified_role,
                        reason="Successful verification"
                    )

                await member.add_roles(
                    verified_role,
                    reason="Successful verification"
                )

            except discord.Forbidden:
                await interaction.response.send_message(
                    "not enough perms.",
                    ephemeral=True
                )
                return

            except discord.HTTPException:
                await interaction.response.send_message(
                    "verify failed.",
                    ephemeral=True
                )
                return

            increase_verify_count()

        await interaction.response.send_message(
            "Du bist jetzt erfolgreich verifiziert.",
            ephemeral=True
        )

        try:
            await interaction.message.edit(
                view=VerifyView()
            )
        except discord.HTTPException:
            pass


class VerifyView(discord.ui.LayoutView):
    def __init__(self):
        super().__init__(timeout=None)

        self.add_item(
            discord.ui.Container(
                discord.ui.Section(
                    discord.ui.TextDisplay(
                        "# Server Verifizierung\n"
                        "> Willkommen auf unserem Discord Server\n\n"
                        "> Um Zugriff auf alle Kanäle zu erhalten "
                        "> musst du dich erst verifizieren.\n\n"
                        "**Verifizierung**\n"
                        "> Klicke auf den Button um deine Verifizierung abzuschließen.\n\n"
                        f"**Verifizierungen:** {get_verify_count()}"
                    ),
                    accessory=discord.ui.Thumbnail(
                        media="https://cdn.discordapp.com/attachments/1436787199206096959/1566121294100045864/8c92b7a5-f167-45de-b258-6b885fdaf242.jpg?ex=6aea069d&is=6ae8b51d&hm=85225251c988f18b6d92616a2766aa6f6c0ca9e72400263408b9058f9537bc91&animated=true"
                    )
                ),
                discord.ui.Separator(),
                discord.ui.ActionRow(
                    VerifyButton()
                )
            )
        )


@bot.tree.command(
    name="setupverify",
    description="Create Verify"
)
@app_commands.guilds(discord.Object(id=GUILD_ID))
@app_commands.default_permissions(administrator=True)
async def setupverify(interaction: discord.Interaction):
    await interaction.response.defer(ephemeral=True)

    channel = bot.get_channel(VERIFY_CHANNEL_ID)

    if channel is None:
        try:
            channel = await bot.fetch_channel(VERIFY_CHANNEL_ID)
        except discord.HTTPException:
            await interaction.followup.send(
                "Der Verify-Channel wurde nicht gefunden.",
                ephemeral=True
            )
            return

    if not isinstance(channel, discord.TextChannel):
        await interaction.followup.send(
            "Der eingetragene Channel ist kein Text-Channel.",
            ephemeral=True
        )
        return

    try:
        await channel.send(
            view=VerifyView()
        )

        await interaction.followup.send(
            "Das Verify Panel wurde erfolgreich erstellt.",
            ephemeral=True
        )

    except discord.Forbidden:
        await interaction.followup.send(
            "Der Bot hat keine Berechtigung, im Verify-Channel Nachrichten zu senden.",
            ephemeral=True
        )


bot.add_view(VerifyView())


class TicketBot(commands.Bot):

    def __init__(self):
        super().__init__(
            command_prefix="!",
            intents=intents,
            status=discord.Status.online,
            activity=discord.Streaming(
                name="Aslans Assistant",
                url="https://www.twitch.tv/discord"
            )
        )


@bot.event
async def on_voice_state_update(member, before, after):
    if bot.user is None:
        return

    if member.id == bot.user.id and after.channel is None:
        try:
            guild = await bot.fetch_guild(GUILD_ID)
            channel = bot.get_channel(VOICE_CHANNEL_ID)

            if channel is None:
                channel = await bot.fetch_channel(VOICE_CHANNEL_ID)

            if channel:
                await channel.connect()
                print("Automatisch neu verbunden.")

        except Exception as e:
            print(f"Reconnect Fehler: {e}")


@bot.event
async def on_webhooks_update(channel: discord.abc.GuildChannel):
    guild = channel.guild

    webhooks = await guild.webhooks()

    for webhook in webhooks:
        if webhook.channel_id != channel.id:
            continue

        if webhook.user is None:
            continue

        member = guild.get_member(webhook.user.id)

        if member is None:
            continue

        if all(role.id != TRUSTED_ROLE_ID for role in member.roles):
            try:
                await webhook.delete(reason="Webhook forbidden")
                print(f"Webhook from {member} deleted.")

            except discord.Forbidden:
                print("No perms to delete Webhook.")


@bot.event
async def on_ready():
    global live_tasks_started

    activity = discord.Streaming(
        name="Aslans Assistant",
        url="https://www.twitch.tv/discord"
    )

    await bot.change_presence(
        status=discord.Status.online,
        activity=activity
    )

    print(f"Logged in als {bot.user}")
    print("Streaming-Status gesetzt: Lunara Luxury")

    try:
        synced = await bot.tree.sync(
            guild=discord.Object(id=GUILD_ID)
        )

        print(f"{len(synced)} Commands synchronisiert.")

    except Exception as e:
        print(f"Sync Fehler: {e}")

    if not live_tasks_started:
        for user in TIKTOK_USERS:
            print(f"Starte TikTok-Task für {user}")
            asyncio.create_task(start_live_client(user))

        live_tasks_started = True

    try:
        guild = bot.get_guild(GUILD_ID)

        if guild is None:
            print("Guild nicht gefunden.")
            return

        channel = guild.get_channel(VOICE_CHANNEL_ID)

        if channel is None:
            print("Voice Channel nicht gefunden.")
            return

        if isinstance(channel, discord.VoiceChannel):
            vc = guild.voice_client

            if vc is None:
                await channel.connect()
                print(f"Verbunden mit {channel.name}")

            elif vc.channel.id != VOICE_CHANNEL_ID:
                await vc.move_to(channel)
                print(f"In {channel.name} verschoben.")

            else:
                print("Bot ist bereits im richtigen Voice Channel.")

    except Exception as e:
        print(f"Voice Fehler: {e}")


if __name__ == "__main__":
    if not TOKEN:
        raise RuntimeError("Die Umgebungsvariable TOKEN fehlt.")

    bot.run(TOKEN)

