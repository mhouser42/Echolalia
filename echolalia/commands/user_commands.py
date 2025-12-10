from echolalia.commands.helpers import *
from echolalia.db.models.user import UserModel
from echolalia.utils.fears import expand_fears

from discord.ext import commands


@commands.command(name='help')
async def help_command(ctx, *, command_name: str = None):
    """
    Display help information.
    Usage: !help [command_name] - Show user commands
    Admin usage: !help : [command_name|all|admin] - Show admin commands
    """
    bot = ctx.bot
    is_admin = bot.is_admin(str(ctx.author.id))

    if not command_name:
        await show_basic_help(ctx, is_admin)
        return

    if command_name.strip().startswith(':'):
        if not is_admin:
            author_id = str(ctx.author.id)
            subject = await get_author_pronoun(ctx, author_id, "subject")
            await ctx.send(f"```{subject.title()} does not have permission to view admin help.```")
            return

        parts = command_name.split(':', 1)
        admin_cmd = parts[1].strip() if len(parts) > 1 else ""
        await handle_admin_help(ctx, admin_cmd)
        return

    await show_command_help(ctx, command_name)


@commands.command(name='about')
async def about_command(ctx):
    """
    Display information about the bot.
    Usage: !about
    """
    bot = ctx.bot
    bot_bio = bot.config.get('bot_bio', (
        'A strange, many-limbed automaton with a megaphone for a mouth'
    ))
    about_text = (
        "```"
        f"{bot_bio}\n\n"
        "It croaks out:\n"
        ".They are Echolalia. *They are hungry.\n"
        ".They are here to say what you say, where you are, what you do.\n"
        "Tell .them your hopes. Your dreams. Your fears. *They are hungry.\n\n"
        "```\n"
        "Use `!addname <name>` and `!setbio <bio>` to add information about yourself\n"
        "Use `!setting` to see this channel's setting and `!editsetting <description>` to modify it"
        "Use `!fears` to see the full list of available fears, and `!addfear <fear>` to add one to your profile\n"
        "Use `!myinfo` and `!info <user>` to see your profile information and others\n"
        "Type `!help` or `!help <command>` for more detailed instructions about commands"
    )
    await ctx.send(about_text)


@commands.command(name='setting')
async def show_setting(ctx):
    """
    Show the current narrative setting for this channel.
    Usage: !setting
    """
    await ctx.bot.get_channel_setting(ctx)


@commands.command(name='editsetting')
async def edit_setting(ctx, *, new_setting: str = None):
    """
    Update the narrative setting for this channel.
    Usage: !editsetting <setting_text>
    """
    if not new_setting:
        author_id = str(ctx.author.id)
        subject = await get_author_pronoun(ctx, author_id, "subject")
        await ctx.send(f"```{subject.title()} must provide a new setting.```")
        return

    await ctx.bot.set_channel_setting(ctx, setting=new_setting)


@commands.command(name='myinfo')
async def get_my_info(ctx):
    """
    Display your own profile info.
    Usage: !myinfo
    """
    bot = ctx.bot
    user_id = str(ctx.author.id)
    user_data = await bot.create_or_get_user_data(user_id, ctx.author.display_name)
    info_message = bot.generate_user_info_message(user_data)
    await ctx.send(info_message)


@commands.command(name='names')
async def names_command(ctx, username: str = None):
    """
    View names of another user.
    Usage: !names <username>
    """
    bot = ctx.bot
    if username is None:
        author_id = str(ctx.author.id)
        subject = await get_author_pronoun(ctx, author_id, "subject")
        await ctx.send(f"```{subject.title()} must specify a username```")
        return

    target_id, _ = await find_user(bot, username)
    if target_id:
        user_data = await bot.get_user_data(target_id)
        if user_data:
            for guild in bot.guilds:
                member = guild.get_member(int(target_id))
                if member and (username == member.name or username == member.display_name):
                    if username not in user_data.get('aliases', []):
                        user_data['aliases'].append(username)
                        await bot.save_user_data(target_id, user_data)
                    break

            await ctx.send(bot.generate_user_info_message(user_data, 'names'))
        else:
            await ctx.send(f"```No information found for '{username}'```")
    else:
        await ctx.send(f"```No information found for '{username}'```")


@commands.command(name='mynames')
async def my_names(ctx):
    """
    View your own names.
    Usage: !mynames
    """
    bot = ctx.bot
    user_id = str(ctx.author.id)
    user_data = await bot.create_or_get_user_data(user_id, ctx.author.display_name)
    await ctx.send(bot.generate_user_info_message(user_data, 'names'))


@commands.command(name='mybio')
async def my_bio(ctx):
    """
    Show your own current biography.
    Usage: !mybio
    """
    bot = ctx.bot
    user_id = str(ctx.author.id)
    user_data = await bot.create_or_get_user_data(user_id, ctx.author.display_name)
    await ctx.send(bot.generate_user_info_message(user_data, 'bio'))


@commands.command(name='info')
async def info_command(ctx, username: str = None, info_type: str = 'all') -> None:
    """
    View profile information for another user.
    Usage: !info <username> [type]
    """
    bot = ctx.bot

    if username is None:
        author_id = str(ctx.author.id)
        subject = await get_author_pronoun(ctx, author_id, "subject")
        await ctx.send(
            f"```*The gears in its skull jam. A great gout of exhaust plumes out of the megaphone, and it rasps* For what does {subject} seek?```")
        return

    username_clean = username.strip()
    target_id, _ = await find_user(bot, username_clean)

    if target_id:
        user_data = await bot.create_or_get_user_data(target_id, username_clean)
        if user_data:
            aliases = user_data.get('aliases', [])
            if username_clean.lower() not in [alias.strip().lower() for alias in aliases]:
                for guild in bot.guilds:
                    member = guild.get_member(int(target_id))
                    if member and (
                            username_clean.lower() == member.name.lower() or username_clean.lower() == member.display_name.lower()):
                        user_data['aliases'].append(username_clean)
                        await bot.save_user_data(target_id, user_data)
                        break

            await ctx.send(bot.generate_user_info_message(user_data, info_type.lower()))
    else:
        for guild in bot.guilds:
            for member in guild.members:
                if (username_clean.lower() == member.name.lower() or
                        username_clean.lower() == member.display_name.lower() or
                        username_clean.lower() == str(member).lower()):
                    target_id = str(member.id)
                    user_data = await bot.create_or_get_user_data(target_id, username_clean)
                    await ctx.send(bot.generate_user_info_message(user_data, info_type.lower()))
                    return

        await ctx.send(f"```No information found for '{username_clean}'```")


@commands.command(name='fears')
async def list_fears(ctx):
    """
    List all fears recognized by the config's config.
    Usage: !fears
    """
    user_bot = ctx.bot
    all_fears = []
    for entity_data in user_bot.valid_fears.values():
        if 'fears' in entity_data:
            all_fears.extend(entity_data['fears'])

    sorted_fears = sorted(set(all_fears))
    fears_per_line = 4
    formatted_fears = []
    for i in range(0, len(sorted_fears), fears_per_line):
        line_fears = sorted_fears[i:i + fears_per_line]
        formatted_fears.append(" | ".join(line_fears))

    response = "```Available fears:\n\n" + "\n".join(formatted_fears) + "```"
    if len(response) > 1900:
        chunks = [response[i:i + 1900] for i in range(0, len(response), 1900)]
        for chunk in chunks:
            if not chunk.startswith("```"):
                chunk = "```" + chunk
            if not chunk.endswith("```"):
                chunk += "```"
            await ctx.send(chunk)
    else:
        await ctx.send(response)


@commands.command(name='myfears')
async def my_fears(ctx):
    """
    Show your currently registered fears.
    Usage: !myfears
    """
    user_bot = ctx.bot
    user_id = str(ctx.author.id)
    user_data = await user_bot.create_or_get_user_data(user_id, ctx.author.display_name)
    subject = await get_author_pronoun(ctx, user_id, "subject")

    if not user_data.get('fears', []):
        await ctx.send(f"```{subject.title()} has not registered any fears yet.```")
        return

    user_fears = sorted(user_data['fears'])
    fears_per_line = 3
    formatted_fears = []
    for i in range(0, len(user_fears), fears_per_line):
        line_fears = user_fears[i:i + fears_per_line]
        formatted_fears.append(" | ".join(line_fears))

    possessive = await get_author_pronoun(ctx, user_id, "possessive")
    response = f"```{possessive.title()} registered fears:\n\n" + "\n".join(formatted_fears) + "```"
    await ctx.send(response)


@commands.command(name='addname')
@optional_admin_arg()
async def add_name(ctx, *, name_or_user: str = None):
    """
    Add a real name to your profile.
    Usage: !addname <name>
    Admin usage: !addname : <username> <name>
    """
    bot = ctx.bot
    if not name_or_user:
        author_id = str(ctx.author.id)
        subject = await get_author_pronoun(ctx, author_id, "subject")
        await ctx.send(f"```{subject.title()} must provide a name to add.```")
        return

    if name_or_user.strip().startswith(":") and bot.is_admin(str(ctx.author.id)):
        parts = name_or_user[1:].strip().split(None, 1)
        if len(parts) != 2:
            await ctx.send("```Admin usage requires: !addname : target_username new_name```")
            return

        target_name, new_name = parts
        target_name = target_name.strip()
        new_name = new_name.strip()
        target_id, _ = await find_user(bot, target_name)

        if not target_id:
            await ctx.send(f"```User '{target_name}' not found```")
            return

        user_data = await bot.create_or_get_user_data(target_id, target_name)

        old_preferred = user_data['names'][0] if user_data['names'] else target_name

        if new_name.lower() not in [n.lower() for n in user_data['names']]:
            if user_data['names']:
                user_data['names'][0] = new_name
            else:
                user_data['names'].append(new_name)
        else:
            for i, name in enumerate(user_data['names']):
                if name.lower() == new_name.lower():
                    user_data['names'][i] = new_name
                    break

        user_data['aliases'] = [
            alias for alias in user_data.get('aliases', [])
            if alias.strip().lower() not in {old_preferred.strip().lower(), new_name.lower()}
        ]

        await bot.save_user_data(target_id, user_data)
        await ctx.send(f"```Set preferred name for {target_name} to: {new_name}```")
    else:
        user_id = str(ctx.author.id)
        new_name = name_or_user.strip()
        display_name = ctx.author.display_name.strip()

        user_data = await bot.create_or_get_user_data(user_id, display_name)

        # Case insensitive check for duplicates
        if new_name.lower() not in [n.lower() for n in user_data['names']]:
            user_data['names'].append(new_name)
            await bot.save_user_data(user_id, user_data)
            await ctx.send(f"```Added name: {new_name}```")
        else:
            # Update the case if it exists but in different case
            for i, name in enumerate(user_data['names']):
                if name.lower() == new_name.lower():
                    user_data['names'][i] = new_name
                    await bot.save_user_data(user_id, user_data)
                    await ctx.send(f"```Updated name: {new_name}```")
                    return
            await ctx.send(f"```Name {new_name} already exists in your profile```")


@commands.command(name='removename')
@optional_admin_arg()
async def remove_name(ctx, *, name_input: str = None):
    """
    Remove a name from your profile.
    Usage: !removename <name>
    Usage: !removename all - to remove all names
    Admin usage: !removename : <username> <name>
    Admin usage: !removename : <username> all
    """
    bot = ctx.bot

    if not name_input:
        author_id = str(ctx.author.id)
        subject = await get_author_pronoun(ctx, author_id, "subject")
        await ctx.send(f"```{subject.title()} must specify a name to remove.```")
        return

    target_id = str(ctx.author.id)
    target_name = None
    name_to_remove = name_input

    # For admin commands with colon syntax
    if name_input.startswith(':') and bot.is_admin(str(ctx.author.id)):
        parts = name_input[1:].strip().split(None, 1)
        if len(parts) < 2:
            await ctx.send("```Admin usage requires: !removename : username name_to_remove```")
            return

        username, name_to_remove = parts
        target_id, _ = await find_user(bot, username)
        if not target_id:
            await ctx.send(f"```User '{username}' not found```")
            return

        target_name = username

    user_data = await bot.create_or_get_user_data(target_id,
                                                  ctx.author.display_name if not target_name else target_name)

    if not user_data.get('names'):
        if target_name:
            await ctx.send(f"```{target_name} has no names to remove```")
        else:
            subject = await get_author_pronoun(ctx, str(ctx.author.id), "subject")
            await ctx.send(f"```{subject.title()} has no names to remove```")
        return

    # Special handling for 'all'
    if name_to_remove.lower() == 'all':
        name_count = len(user_data['names'])
        if name_count == 0:
            if target_name:
                await ctx.send(f"```{target_name} has no names to remove```")
            else:
                subject = await get_author_pronoun(ctx, str(ctx.author.id), "subject")
                await ctx.send(f"```{subject.title()} has no names to remove```")
            return

        user_data['names'] = []
        await bot.save_user_data(target_id, user_data)
        await bot.build_name_index()  # Update name index

        if target_name:
            await ctx.send(f"```Removed all names from {target_name} ({name_count} total)```")
        else:
            await ctx.send(f"```Removed all names ({name_count} total)```")
        return

    # Regular name removal - Case insensitive matching
    name_to_remove_lower = name_to_remove.lower()
    name_found = False
    for name in user_data['names'][:]:  # Use a copy of the list for iteration
        if name.lower() == name_to_remove_lower:
            user_data['names'].remove(name)
            name_found = True
            name_to_remove = name  # Store the actual case for the response message
            break

    if name_found:
        await bot.save_user_data(target_id, user_data)
        await bot.build_name_index()  # Update name index

        if target_name:
            await ctx.send(f"```Removed name '{name_to_remove}' from {target_name}```")
        else:
            await ctx.send(f"```Removed name: {name_to_remove}```")
    else:
        if target_name:
            await ctx.send(f"```Name '{name_to_remove}' not found for {target_name}```")
        else:
            subject = await get_author_pronoun(ctx, str(ctx.author.id), "subject")
            possessive = await get_author_pronoun(ctx, str(ctx.author.id), "possessive")
            await ctx.send(f"```The name '{name_to_remove}' is not in {possessive} list of names```")



@commands.command(name='setbio')
@optional_admin_arg()
async def set_bio(ctx, *, bio_text: str = None):
    """
    Set a user's biography.
      - Normal usage: !setbio Your bio text here
      - Admin override: !setbio : target_username Their bio text here
    """
    bot = ctx.bot

    if not bio_text:
        author_id = str(ctx.author.id)
        subject = await get_author_pronoun(ctx, author_id, "subject")
        await ctx.send(f"```{subject.title()} must provide a biography```")
        return

    bio_text = bio_text.strip()

    if bio_text.startswith(':'):
        if not bot.is_admin(str(ctx.author.id)):
            author_id = str(ctx.author.id)
            subject = await get_author_pronoun(ctx, author_id, "subject")
            await ctx.send(f"```{subject.title()} is not authorized to use admin override syntax.```")
            return

        parts = bio_text[1:].strip().split(None, 1)
        if len(parts) < 2:
            await ctx.send("```Admin usage requires: !setbio : target_username bio_text```")
            return

        target_user, new_bio = parts
        target_id, _ = await find_user(bot, target_user)
        if not target_id:
            await ctx.send(f"```User '{target_user}' not found```")
            return

        user_id = target_id
        target_name = target_user
    else:
        user_id = str(ctx.author.id)
        new_bio = bio_text
        target_name = None

    user_data = await bot.create_or_get_user_data(user_id, ctx.author.display_name if not target_name else target_name)

    user_data['bio'] = new_bio
    await bot.save_user_data(user_id, user_data)

    if target_name:
        await ctx.send(f"```Bio updated for {target_name}```")
    else:
        await ctx.send("```Bio updated!```")


@commands.command(name='prefer')
@optional_admin_arg()
async def set_preferred_name(ctx, *, name_input: str = None):
    """
    Set a user's preferred name (which goes to the front of their 'names' list).
      - Normal usage: !prefer new_preferred_name
      - Admin override: !prefer : target_username new_preferred_name
    """
    bot = ctx.bot

    if not name_input:
        author_id = str(ctx.author.id)
        subject = await get_author_pronoun(ctx, author_id, "subject")
        await ctx.send(f"```{subject.title()} must provide a name to prefer.```")
        return

    name_input = name_input.strip()

    if name_input.startswith(':'):
        if not bot.is_admin(str(ctx.author.id)):
            author_id = str(ctx.author.id)
            subject = await get_author_pronoun(ctx, author_id, "subject")
            await ctx.send(f"```{subject.title()} is not authorized to use admin override syntax.```")
            return

        parts = name_input[1:].strip().split(None, 1)
        if len(parts) < 2:
            await ctx.send("```Admin usage requires: !prefer : target_username new_preferred_name```")
            return

        target_user, preferred_name = parts
        target_id, _ = await find_user(bot, target_user)
        if not target_id:
            await ctx.send(f"```User '{target_user}' not found```")
            return

        user_id = target_id
        target_name = target_user
    else:
        user_id = str(ctx.author.id)
        preferred_name = name_input
        target_name = None

    user_data = await bot.create_or_get_user_data(user_id, ctx.author.display_name if not target_name else target_name)

    existing_names = []
    for name in user_data['names']:
        if name.lower() != preferred_name.lower():
            existing_names.append(name)

    user_data['names'] = [preferred_name] + existing_names

    await bot.save_user_data(user_id, user_data)
    await bot.build_name_index()

    if target_name:
        await ctx.send(f"```Set preferred name for {target_name} to: {preferred_name}```")
    else:
        await ctx.send(f"```Set preferred name to: {preferred_name}```")


@commands.command(name='pronouns')
@optional_admin_arg()
async def set_pronouns(ctx, user_or_subject: str = None, subj_or_obj: str = None, obj_or_poss: str = None,
                       poss: str = None):
    """
    Set pronouns for a user.
      - Normal usage: !pronouns subject object possessive
      - Admin override: !pronouns : target_username subject object possessive
    """
    bot = ctx.bot

    if not user_or_subject:
        author_id = str(ctx.author.id)
        subject = await get_author_pronoun(ctx, author_id, "subject")
        await ctx.send(f"```{subject.title()} must provide pronouns: !pronouns <subject> <object> <possessive>```")
        return

    if user_or_subject.strip() == ":":
        if not bot.is_admin(str(ctx.author.id)):
            author_id = str(ctx.author.id)
            subject = await get_author_pronoun(ctx, author_id, "subject")
            await ctx.send(f"```{subject.title()} is not authorized to use admin override syntax.```")
            return

        if not (subj_or_obj and obj_or_poss and poss):
            await ctx.send("```Admin usage requires: !pronouns : user subject object possessive```")
            return

        parts = ctx.message.content.split()
        if len(parts) < 6:
            await ctx.send("```Admin usage requires: !pronouns : user subject object possessive```")
            return

        target_user = parts[2]
        subject = parts[3]
        obj = parts[4]
        possessive = parts[5]
        target_id, _ = await find_user(bot, target_user)
        if not target_id:
            await ctx.send(f"```User '{target_user}' not found```")
            return

        user_id = target_id
        target_name = target_user
    else:
        if not (subj_or_obj and obj_or_poss):
            author_id = str(ctx.author.id)
            subject = await get_author_pronoun(ctx, author_id, "subject")
            await ctx.send(
                f"```{subject.title()} must provide all pronouns: !pronouns <subject> <object> <possessive>```")
            return

        user_id = str(ctx.author.id)
        subject = user_or_subject
        obj = subj_or_obj
        possessive = obj_or_poss
        target_name = None

    user_data = await bot.create_or_get_user_data(user_id, ctx.author.display_name if not target_name else target_name)

    user_data['pronouns'] = {'subject': subject, 'object': obj, 'possessive': possessive}
    await bot.save_user_data(user_id, user_data)

    if target_name:
        await ctx.send(f"```Pronouns for {target_name} set to {subject}/{obj}/{possessive}```")
    else:
        await ctx.send(f"```Pronouns set to {subject}/{obj}/{possessive}```")



@commands.command(name='addfear')
@optional_admin_arg()
async def add_fear(ctx, *, args_str: str = None):
    """
    Add fears to a user's profile.
    - Normal usage: !addfear fear1 fear2
    - Admin override: !addfear : username fear1 fear2
    """
    bot = ctx.bot

    # Initialize fear lookup from database
    if not hasattr(bot, "_fear_lookup"):
        bot._fear_lookup = {}
        try:
            fears = await bot.mongo_db.get_all_fears()
            for fear in fears:
                if 'name' in fear:
                    fear_name = fear['name']
                    bot._fear_lookup[fear_name.lower()] = fear_name
        except Exception as e:
            logger.error(f"Error loading fears from database: {str(e)}")
            await ctx.send(
                "```The strange contraption seems to grow sluggish. The gears slowing to a crawl.``` it/They does not know what they eat. *They are hungry"
            )
            # Fallback to config
            for entity_data in bot.valid_fears.values():
                for fear in entity_data.get('fears', []):
                    bot._fear_lookup[fear.lower()] = fear

    if not args_str:
        author_id = str(ctx.author.id)
        subject = await get_author_pronoun(ctx, author_id, "subject")
        await ctx.send(f"```{subject.title()} must specify fears to add```")
        return

    target_id = str(ctx.author.id)
    target_name = None
    fears_to_add = args_str.split()

    # For admin commands with colon syntax
    if args_str.startswith(':') and bot.is_admin(str(ctx.author.id)):
        parts = args_str[1:].strip().split(None, 1)
        if len(parts) < 2:
            await ctx.send(
                "```*Its gears grind to a halt as .they consider your request.``` But for who?")
            return

        username, fears_text = parts
        target_id, _ = await find_user(bot, username)
        if not target_id:
            await ctx.send(
                f"Searching '{username}'...\n```*Its mechanisms whir fast, the aperture expanding as .they gaze at you.```\nNot found.")
            return

        target_name = username
        fears_to_add = fears_text.split()

    # Get user data
    user_data = await bot.create_or_get_user_data(target_id,
                                                  ctx.author.display_name if not target_name else target_name)

    added = []
    already_present = []
    invalid = []

    if 'all' in [f.lower() for f in fears_to_add]:
        before_count = len(user_data.get('fears', []))
        unique_fears = set(user_data.get('fears', []))
        for fear in bot._fear_lookup.values():
            unique_fears.add(fear)
        user_data['fears'] = list(unique_fears)
        added = [f"all fears ({len(user_data['fears']) - before_count} new)"]
    else:
        for fear_input in fears_to_add:
            fear_lower = fear_input.lower()

            matches = []
            for db_fear_lower, canonical_fear in bot._fear_lookup.items():
                if db_fear_lower == fear_lower or db_fear_lower.startswith(fear_lower):
                    matches.append(canonical_fear)

            if matches:
                for match in set(matches):
                    if match not in user_data.get('fears', []):
                        if 'fears' not in user_data:
                            user_data['fears'] = []
                        user_data['fears'].append(match)
                        added.append(match)
                    else:
                        already_present.append(match)
            else:
                invalid.append(fear_input)

    await bot.save_user_data(target_id, user_data)

    response_parts = []
    prefix = f"For {target_name}: " if target_name else ""

    if added:
        response_parts.append(f"{prefix}Added fears: {', '.join(added)}")
    if already_present:
        response_parts.append(f"{prefix}Already present: {', '.join(already_present)}")
    if invalid:
        response_parts.append(f"{prefix}Invalid fears: {', '.join(invalid)}")

    await ctx.send("```" + "\n".join(response_parts) + "```")



@commands.command(name='removefear')
@optional_admin_arg()
async def remove_fear(ctx, *, fear_input: str = None):
    """
    Remove one or more fears from a user's profile.
    - Normal usage: !removefear fear1 fear2 fear3
    - Admin override: !removefear : username fear1 fear2 fear3
    - Use !removefear all to remove all fears
    """
    bot = ctx.bot

    if not fear_input:
        author_id = str(ctx.author.id)
        subject = await get_author_pronoun(ctx, author_id, "subject")
        await ctx.send(f"```{subject.title()} must specify fears to remove or 'all'```")
        return

    fear_input = fear_input.strip()

    if fear_input.startswith(':'):
        if not bot.is_admin(str(ctx.author.id)):
            author_id = str(ctx.author.id)
            subject = await get_author_pronoun(ctx, author_id, "subject")
            await ctx.send(f"```{subject.title()} is not authorized to use admin override syntax.```")
            return

        parts = fear_input[1:].strip().split(None, 1)
        if len(parts) < 2:
            await ctx.send("```Admin usage requires: !removefear : target_username fear_text```")
            return

        target_user, fear_text = parts
        target_id, _ = await find_user(bot, target_user)
        if not target_id:
            await ctx.send(f"```User '{target_user}' not found```")
            return

        user_id = target_id
        target_name = target_user
    else:
        user_id = str(ctx.author.id)
        fear_text = fear_input
        target_name = None

    user_data = await bot.create_or_get_user_data(user_id, ctx.author.display_name if not target_name else target_name)

    if not user_data.get('fears', []):
        if target_name:
            await ctx.send(f"```{target_name} has no fears to remove```")
        else:
            subject = await get_author_pronoun(ctx, str(ctx.author.id), "subject")
            await ctx.send(f"```{subject.title()} has no fears to remove```")
        return

    if fear_text.lower().strip() == 'all':
        removed_count = len(user_data['fears'])
        user_data['fears'] = []
        await bot.save_user_data(user_id, user_data)
        if target_name:
            await ctx.send(f"```Removed all fears from {target_name} ({removed_count} total)```")
        else:
            await ctx.send(f"```Removed all fears ({removed_count} total)```")
        return

    if ',' in fear_text:
        fears_list = [f.strip().lower() for f in fear_text.split(',')]
    else:
        fears_list = [f.strip().lower() for f in fear_text.split()]

    user_fears = user_data.get('fears', [])
    expanded_fears = expand_fears(user_fears)
    expanded_only = set(expanded_fears) - set(user_fears)

    removed_fears = []
    not_found = []

    for fear in fears_list:
        found = False
        for existing_fear in user_data['fears'][:]:
            if fear.lower() in existing_fear.lower():
                user_data['fears'].remove(existing_fear)
                removed_fears.append(existing_fear)
                found = True

        if not found:
            for expanded_fear in expanded_only:
                if fear.lower() in expanded_fear.lower():
                    found = True
                    break

            if not found:
                not_found.append(fear)

    await bot.save_user_data(user_id, user_data)

    response_parts = []
    target_prefix = f"For {target_name}: " if target_name else ""

    if removed_fears:
        response_parts.append(f"{target_prefix}Removed fears: {', '.join(removed_fears)}")
    if not_found:
        response_parts.append(f"{target_prefix}Not found: {', '.join(not_found)}")

    await ctx.send("```" + "\n".join(response_parts) + "```")


@commands.command(name='forget')
@optional_admin_arg()
async def forget_user(ctx, *, args: str = None):
    """
    Flag a user to be forgotten when the config shuts down.
    Usage: !forget
    Admin usage: !forget : <username>
    """
    bot = ctx.bot
    target_id = str(ctx.author.id)
    target_name = ctx.author.display_name

    if args and args.startswith(':') and bot.is_admin(str(ctx.author.id)):
        username = args.split(':', 1)[1].strip()
        if not username:
            await ctx.send("```Admin usage: !forget : <username>```")
            return

        search_id, _ = await find_user(bot, username)
        if search_id:
            target_id = search_id
            target_user = bot.get_user(int(target_id))
            target_name = target_user.display_name if target_user else username
        else:
            await ctx.send(f"```User '{username}' not found.```")
            return

    user_data = await bot.get_user_data(target_id)

    if user_data:
        user_data['forget_on_shutdown'] = True
        await bot.save_user_data(target_id, user_data)

        # Use object pronoun if available, otherwise fall back to name
        object_pronoun = user_data.get('pronouns', {}).get('object', 'them')

        if target_id == str(ctx.author.id):
            await ctx.send("```it/They will forget you.```")
        else:
            await ctx.send(f"```it/They will forget {object_pronoun}```")
    else:
        if target_id == str(ctx.author.id):
            author_id = str(ctx.author.id)
            subject = await get_author_pronoun(ctx, author_id, "subject")
            await ctx.send(f"```They do not know {subject}.```")
        else:
            await ctx.send(f"```it/They does not know {target_name}.``")


@commands.command(name='remember')
@optional_admin_arg()
async def remember_user(ctx, *, args: str = None):
    """
    Ensure the config remembers a user across restarts.
    Usage: !remember
    Admin usage: !remember : <username>
    """
    bot = ctx.bot
    target_id = str(ctx.author.id)
    target_name = ctx.author.display_name

    if args and args.startswith(':') and bot.is_admin(str(ctx.author.id)):
        username = args.split(':', 1)[1].strip()
        if not username:
            await ctx.send("```Admin usage: !remember : <username>```")
            return

        search_id, _ = await find_user(bot, username)
        if search_id:
            target_id = search_id
            target_user = bot.get_user(int(target_id))
            target_name = target_user.display_name if target_user else username

    user_data = await bot.create_or_get_user_data(target_id, target_name)

    object_pronoun = user_data.get('pronouns', {}).get('object', 'it')

    if user_data.get('forget_on_shutdown', False):
        user_data['forget_on_shutdown'] = False
        await bot.save_user_data(target_id, user_data)

    if target_id == str(ctx.author.id):
        await ctx.send("```it/They will remember you.```")
    else:
        await ctx.send(f"```it/They will remember {object_pronoun}.```")


@commands.command(name='isadmin')
async def admin_check(ctx, *, args: str = None):
    """
    Check admin status and optionally check another user's status.
    Usage: !admincheck
    Admin usage: !admincheck : <username>
    """
    bot = ctx.bot

    # Check own status by default
    user_id = str(ctx.author.id)
    username = ctx.author.display_name

    # If admin and checking another user
    if args and args.startswith(':') and bot.is_admin(str(ctx.author.id)):
        target_username = args.split(':', 1)[1].strip()
        if target_username:
            target_id, _ = await find_user(bot, target_username)
            if not target_id:
                await ctx.send(f"```User '{target_username}' not found```")
                return
            user_id = target_id
            username = target_username

    # Get status
    user_data = await bot.get_user_data(user_id)
    is_in_cache = user_id in bot._admin_cache
    cache_value = bot._admin_cache.get(user_id, False)
    db_value = user_data.get('is_admin', False) if user_data else False

    # Create response
    result = f"```Admin status for {username} ({user_id}):\n"
    result += f"- In cache: {is_in_cache}\n"
    result += f"- Cache value: {cache_value}\n"
    result += f"- Database value: {db_value}\n"
    result += f"- is_admin() result: {bot.is_admin(user_id)}\n```"

    await ctx.send(result)

    if db_value != cache_value:
        bot._admin_cache[user_id] = db_value
        await ctx.send(f"```Fixed: Cache updated to match database ({db_value})```")