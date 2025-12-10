from discord.ext import commands
from typing import Tuple, Optional, Dict, Any
import asyncio
import logging

logger = logging.getLogger('Commands')


def admin_only():
    """
    Decorator function that restricts command usage to admin users only.
    :return: A command decorator that checks for admin status
    """

    async def predicate(ctx):
        if ctx.bot.is_admin(str(ctx.author.id)):
            return True
        await ctx.send(
            "`*Its mechanisms grind to a halt, the gears refusing to turn as you are not recognized as an administrator.*`")
        return False

    return commands.check(predicate)


def optional_admin_arg():
    """
    Decorator for commands that anyone can use, but which allow an admin
    to override the target user using a colon-based syntax.
    Example usage for an admin:
      !addname : target_username new_name
    """

    async def predicate(ctx):
        content = ctx.message.content.strip()
        prefix_and_command = f"{ctx.prefix}{ctx.command.name}"
        if content.startswith(f"{prefix_and_command}:"):
            if not ctx.bot.is_admin(str(ctx.author.id)):
                await ctx.send("```You are not authorized to use the colon syntax.```")
                return False
        return True

    return commands.check(predicate)


async def get_author_attribute(bot, author_id, attribute, default=None):
    """
    Helper function to get any attribute of a user.
    Returns the specified default value if attribute is not found.

    Parameters:
    - bot: The bot instance
    - author_id: The user's ID
    - attribute: The attribute to retrieve from user data
    - default: The default value to return if attribute is not found
    """
    author_data = await bot.get_user_data(author_id)
    if author_data and attribute in author_data:
        return author_data[attribute]
    return default


async def get_author_pronoun(ctx, author_id, pronoun_type="subject"):
    """
    Get a specific pronoun for a user.

    Args:
        ctx: The command context
        author_id: The ID of the user to get the pronoun for
        pronoun_type: The type of pronoun to get (subject, object, possessive)

    Returns:
        The requested pronoun or a default value
    """
    pronouns = await get_author_attribute(
        ctx.bot, author_id, "pronouns",
        {"subject": "it", "object": "it", "possessive": "its"}
    )
    try:
        return pronouns.get(pronoun_type, "it")
    except (KeyError, TypeError):
        logger.error(f"Failed to retrieve {pronoun_type} pronoun for user {author_id}")
        await ctx.send(
            "```*The contraption twitches and shudders, the gears emitting a paining grinding noise*```"
            "\*They must know how .they refer to you. .It must be correct.\n"
            "Type `!pronouns` to configure."
        )
        return "it"


async def find_user(bot, username: str) -> Tuple[Optional[str], Optional[dict]]:
    """
    Search for a user by name in the config's user database and guild members.
    Returns (user_id, user_data) if found, otherwise (None, None).
    """
    username_lower = username.lower()
    if username_lower in bot.name_to_user_id:
        user_id = bot.name_to_user_id[username_lower]
        return user_id, await bot.get_user_data(user_id)
    users = await bot.mongo_db.get_users()
    for user in users:
        user_id = user['user_id']
        names = [n.lower() for n in user.get('names', [])]
        aliases = [a.lower() for a in user.get('aliases', [])]
        if username_lower in names or username_lower in aliases:
            from echolalia.db.models.user import UserModel
            return user_id, UserModel.from_db_model(user)
    for guild in bot.guilds:
        for member in guild.members:
            if username_lower in {member.name.lower(), member.display_name.lower(), str(member).lower()}:
                user_id = str(member.id)
                return user_id, await bot.get_user_data(user_id)
    return None, None


async def send_chunked_message(ctx, text, fenced_code_block=True):
    """
    Send a message in chunks if it's too long for Discord.
    """
    max_chunk = 1950
    if len(text) <= max_chunk:
        if fenced_code_block:
            await ctx.send(f"```{text}```")
        else:
            await ctx.send(text)
        return
    chunk = ""
    for line in text.split("\n"):
        if len(chunk) + len(line) + 1 > max_chunk:
            if fenced_code_block:
                await ctx.send(f"```{chunk}```")
            else:
                await ctx.send(chunk)
            chunk = line
        else:
            chunk = f"{chunk}\n{line}" if chunk else line
    if chunk:
        if fenced_code_block:
            await ctx.send(f"```{chunk}```")
        else:
            await ctx.send(chunk)


async def show_basic_help(ctx, is_admin: bool):
    """
    Display the basic help listing all standard user commands.
    """
    detailed = ctx.bot.config.detailed_help
    message_parts = []

    message_parts.append("Available Commands")

    lines = []
    for name, desc in detailed.items():
        if name in ['help', 'No']:
            continue
        first = desc.strip().splitlines()[0]
        if " - " in first:
            usage, text = first.split(" - ", 1)
        else:
            usage, text = first, ""
        if text:
            lines.append(f"`{usage}` - {text}")
        else:
            lines.append(f"`{usage}`")

    message_parts.append(f"```\n{chr(10).join(lines)}\n```")
    message_parts.append(f"Type `{ctx.bot.command_prefix}help <command>` for more info.")

    full_message = "\n".join(message_parts)
    await send_chunked_message(ctx, full_message, fenced_code_block=False)


async def show_command_help(ctx, command_name: str):
    """
    Show help for a specific regular command.
    """
    is_admin = ctx.bot.is_admin(str(ctx.author.id))
    text = ctx.bot.config.get_help_text(command_name, is_admin)
    await send_chunked_message(ctx, text)


async def handle_admin_help(ctx, admin_cmd: str):
    """
    Handle admin help requests with various subcommands.
    """
    detailed = ctx.bot.config.detailed_help
    admin = ctx.bot.config.admin_help
    overrides = [
        "addname", "removename", "prefer", "pronouns",
        "setbio", "addfear", "removefear", "remember", "forget"
    ]
    if not admin_cmd or admin_cmd.lower() == "all":
        await show_all_commands(ctx, detailed, admin, overrides)
        return
    if admin_cmd.lower() == "admin":
        await show_admin_commands(ctx, admin, overrides)
        return
    if admin_cmd in admin:
        await send_chunked_message(ctx, admin[admin_cmd])
        return
    if admin_cmd in overrides:
        first = detailed.get(admin_cmd, "").strip().splitlines()[0]
        usage, text = (first.split(" - ", 1) + [""])[:2]
        override_msg = f"`{usage}` - {text}\n\nAdmin Override:\n"
        override_msg += f"As an admin, use `{ctx.bot.command_prefix}{admin_cmd}: username ...`"
        await send_chunked_message(ctx, override_msg)
        return
    await ctx.send(f"```Command '{admin_cmd}' not found in admin commands.```")


async def show_all_commands(
        ctx, detailed: Dict[str, str], admin: Dict[str, str], overrides: list
):
    """
    Show all commands (both user and admin).
    """
    message_parts = []

    message_parts.append("User Commands:")

    user_lines = []
    for name, desc in sorted(detailed.items()):
        if name in ['help', 'No']:
            continue
        first = desc.strip().splitlines()[0]
        if " - " in first:
            usage, text = first.split(" - ", 1)
        else:
            usage, text = first, ""
        if text:
            user_lines.append(f"`{usage}` - {text}")
        else:
            user_lines.append(f"`{usage}`")

    message_parts.append(f"```\n{chr(10).join(user_lines)}\n```")

    message_parts.append("Admin Commands:")

    admin_lines = []
    for desc in sorted(admin.values()):
        first = desc.strip().splitlines()[0]
        if " - " in first:
            usage, text = first.split(" - ", 1)
        else:
            usage, text = first, ""
        if text:
            admin_lines.append(f"`{usage}` - {text}")
        else:
            admin_lines.append(f"`{usage}`")

    message_parts.append(f"```\n{chr(10).join(admin_lines)}\n```")

    message_parts.append("Admin Overrides:")
    message_parts.append("These commands can be used with ': username' syntax to target another user:")

    override_commands = ", ".join(f"`{ctx.bot.command_prefix}{o}`" for o in overrides)
    message_parts.append(f"```\n{override_commands}\n```")

    message_parts.append(f"Type `{ctx.bot.command_prefix}help <command>` for more info.")

    full_message = "\n".join(message_parts)
    await send_chunked_message(ctx, full_message, fenced_code_block=False)


async def show_admin_commands(ctx, admin: Dict[str, str], overrides: list):
    """
    Show only admin commands.
    """
    message_parts = []

    message_parts.append("Admin Commands:")

    admin_lines = []
    for desc in sorted(admin.values()):
        first = desc.strip().splitlines()[0]
        if " - " in first:
            usage, text = first.split(" - ", 1)
        else:
            usage, text = first, ""
        if text:
            admin_lines.append(f"`{usage}` - {text}")
        else:
            admin_lines.append(f"`{usage}`")

    message_parts.append(f"```\n{chr(10).join(admin_lines)}\n```")

    message_parts.append("Admin Overrides:")
    message_parts.append("These commands can be used with ': username' syntax to target another user:")

    override_commands = ", ".join(f"`{ctx.bot.command_prefix}{o}`" for o in overrides)
    message_parts.append(f"```\n{override_commands}\n```")

    message_parts.append(f"Type `{ctx.bot.command_prefix}help <command>` for more info.")

    full_message = "\n".join(message_parts)
    await send_chunked_message(ctx, full_message, fenced_code_block=False)


async def resolve_target(ctx, *, args: Optional[str], command_name: str) -> Tuple[Optional[str], Optional[str], Optional[dict]]:
    bot = ctx.bot
    author_id = str(ctx.author.id)
    subject = await get_author_pronoun(ctx, author_id, "subject")

    if not args:
        await ctx.send(
            f"```*The gears spin hungrily* {subject.title()} must specify a target: !{command_name} : <username>```"
        )
        return None, None, None

    if ':' not in args:
        await ctx.send(
            f"```*The mechanisms grind impatiently* {subject.title()} must use format: !{command_name} : <username>```"
        )
        return None, None, None

    username = args.split(':', 1)[1].strip()
    if not username:
        await ctx.send(
            f"```*The aperture dilates in anticipation* {subject.title()} must specify a target: !{command_name} : <username>```"
        )
        return None, None, None

    target_id, target_data = await find_user(bot, username)
    if not target_id:
        await bot.message_queues[ctx.channel.id].put(
            f"```*The machine whirs but finds no match* User '{username}' not found```"
        )
        return None, None, None

    return username, target_id, target_data