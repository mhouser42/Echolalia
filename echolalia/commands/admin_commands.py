import asyncio
import logging
import time
import discord
from discord.app_commands import command
from discord.ext import commands
import io


from echolalia.commands.helpers import admin_only, find_user, get_author_pronoun, resolve_target

logger = logging.getLogger('Commands')

@commands.command(name='setadmin')
@admin_only()
async def set_admin(ctx, *, admin_args: str = None):
    """
    Grant or revoke admin privileges for a user.
    Usage (admin-only): !setadmin : <username> [true/false]
    """
    bot = ctx.bot

    if not admin_args or not admin_args.startswith(':'):
        author_id = str(ctx.author.id)
        subject = await get_author_pronoun(ctx, author_id, "subject")
        await ctx.send(
            f"```*The gears whir softly as .they await input* {subject.title()} must use format: !setadmin : <username> [true/false]```")
        return

    args = admin_args.split(':', 1)[1].strip().split()
    if not args:
        author_id = str(ctx.author.id)
        subject = await get_author_pronoun(ctx, author_id, "subject")
        await ctx.send(
            f"```*The mechanisms spin idly* {subject.title()} must use format: !setadmin : <username> [true/false]```")
        return

    username = args[0]
    status = args[1] if len(args) > 1 else "true"

    target_id, _ = await find_user(bot, username)
    if not target_id:
        await ctx.send(f"```*The contraption churns but finds nothing* User '{username}' not found```")
        return

    is_admin = status.lower() in ('true', 'yes', '1', 'on')
    user_data = await bot.create_or_get_user_data(target_id, username)

    # Set the is_admin field
    user_data['is_admin'] = is_admin

    # Clear admin cache to force a refresh
    if target_id in bot._admin_cache:
        del bot._admin_cache[target_id]

    await bot.save_user_data(target_id, user_data)

    status_word = "granted" if is_admin else "revoked"
    await ctx.send(f"```*The machine clicks and whirs in acknowledgment* Admin status {status_word} for {username}```")

@commands.command(name='activate')
@admin_only()
async def activate_channel(ctx, channel: discord.TextChannel = None):
    """
    Activate the config in a specific channel or the current channel.
    Usage (admin-only): !activate [#channel]
    """
    target_channel = channel or ctx.channel
    ctx.bot.active_channels.add(target_channel.id)
    ctx.bot.config.add_active_channel(target_channel.id)
    ctx.bot.save_config()
    await ctx.send(
        f"```*The apertures widen, focusing on this channel* .They now watch {target_channel.name}. The whispers begin.```")

@commands.command(name='deactivate')
@admin_only()
async def deactivate_channel(ctx, channel: discord.TextChannel = None):
    """
    Deactivate the config in a specific channel or the current channel.
    Messages will be ignored but the channel remains in the watch list.
    Usage (admin-only): !deactivate [#channel]
    """
    target_channel = channel or ctx.channel
    if target_channel.id in ctx.bot.active_channels:
        ctx.bot.active_channels.remove(target_channel.id)
        ctx.bot.config.remove_active_channel(target_channel.id)
        ctx.bot.save_config()
        await ctx.send(
            f"```*The mechanisms dim slightly* .They cease listening in {target_channel.name}. The echoes fade but *they still watch.```")
    else:
        await ctx.send(f"```*The gears click in confusion* .They were not active in {target_channel.name}.```")


@commands.command(name='removechannel')
@admin_only()
async def remove_channel(ctx, channel: discord.TextChannel = None):
    """
    Completely remove a channel from the config's watch list.
    Usage (admin-only): !removechannel [#channel]
    """
    target_channel = channel or ctx.channel

    if target_channel.id in ctx.bot.active_channels:
        ctx.bot.active_channels.remove(target_channel.id)
        ctx.bot.config.remove_active_channel(target_channel.id)

    channel_id_str = str(target_channel.id)
    if channel_id_str in ctx.bot.channel_settings:
        del ctx.bot.channel_settings[channel_id_str]
        del ctx.bot.config.channel_settings[channel_id_str]

    ctx.bot.save_config()

    await ctx.send(
        f"```*The memory cylinders rotate and erase* Channel {target_channel.name} completely removed from watch list.```")


@commands.command(name='activechannels')
@admin_only()
async def list_active_channels(ctx):
    """
    List all currently active channels (admin-only).
    Usage: !activechannels
    """
    await ctx.bot.list_active_channels(ctx)


@commands.command(name='channels')
@admin_only()
async def list_channels(ctx):
    """
    List all channels the config can see (admin-only).
    Usage: !channels
    """
    await ctx.bot.cmd_list_channels(ctx)


@commands.command(name='as')
@admin_only()
async def as_command(ctx, *, content: str = None):
    """
    Send a message as if it were from another user.
    Usage (admin-only): !as : username message_content
    """
    bot = ctx.bot

    if not content:
        author_id = str(ctx.author.id)
        subject = await get_author_pronoun(ctx, author_id, "subject")
        await ctx.send(
            f"```*The contraption's gears stutter* {subject.title()} must provide both username and message: !as : username message_content```")
        return

    if not content.startswith(':'):
        author_id = str(ctx.author.id)
        subject = await get_author_pronoun(ctx, author_id, "subject")
        await ctx.send(
            f"```*The mechanical throat produces a grinding sound* {subject.title()} must use format: !as : username message_content```")
        return

    parts = content.split(':', 1)[1].strip().split(None, 1)
    if len(parts) < 2:
        author_id = str(ctx.author.id)
        subject = await get_author_pronoun(ctx, author_id, "subject")
        await ctx.send(
            f"```*The aperture dilates expectantly* {subject.title()} must provide both username and message: !as : username message_content```")
        return

    target_username, message = parts
    target_id, target_data = await find_user(bot, target_username)

    if not target_id:
        found = False
        for guild in bot.guilds:
            for member in guild.members:
                if (target_username.lower() == member.name.lower() or
                        target_username.lower() == member.display_name.lower()):
                    target_id = str(member.id)
                    found = True
                    break
            if found:
                break

        if not found:
            await ctx.send(f"```*The machine whirs but finds no match* User '{target_username}' not found```")
            return

    # Always create or get user data, regardless of how we found them
    target_data = await bot.create_or_get_user_data(target_id, target_username)

    channel_id = ctx.channel.id
    queue = bot.message_queues[channel_id]

    async with queue.processing_lock:
        queue.messages.append((target_id, message, None))
        queue.char_count += len(message)
        queue.last_message_time = time.time()

        if queue.batch_task and not queue.batch_task.done():
            queue.batch_task.cancel()
        queue.batch_task = asyncio.create_task(bot.process_message_batch(channel_id))


@commands.command(name='hunger')
@admin_only()
async def hunger_command(ctx):
    hunger_level = ctx.bot.global_hunger
    hunger_whole = int(hunger_level)
    if hunger_whole == 0:
        message = f"*They are sated, for now. Hunger: {hunger_level:.1f}"
    elif hunger_whole == 1:
        message = f"A gnawing emptiness grows. Hunger: {hunger_level:.1f}"
    elif hunger_whole == 2:
        message = f"*They hunger. The void demands filling. Hunger: {hunger_level:.1f}"
    elif hunger_whole == 3:
        message = f"Ravenous. *They must feed. Hunger: {hunger_level:.1f}"
    elif hunger_whole == 4:
        message = f"The hunger consumes all thoughts. Hunger: {hunger_level:.1f}"
    elif hunger_whole == 5:
        message = f".They can think of nothing but the void. Hunger: {hunger_level:.1f}"
    else:
        message = f"YOU MUST FEED .THEM Hunger: {hunger_level:.1f}"
    await ctx.send(f"```{message}```")


@commands.command(name='sethunger')
@admin_only()
async def set_hunger(ctx, *, hunger_args: str = None):
    """
    Set global or per-user hunger level.
    Usage (admin-only):
      !sethunger <float>                    # set global hunger
      !sethunger : <username> <float>       # set hunger for that user
    """

    def fmt(val: float):
        return int(val) if val.is_integer() else val

    async def set_user_hunger(username: str, value_str: str):
        try:
            hunger_value = float(value_str)
        except ValueError:
            await ctx.send(f"```*The mechanisms sputter unusably* Invalid hunger value '{value_str}'```")
            return

        target_id, _ = await find_user(bot, username)
        if not target_id:
            await ctx.send(f"```*The aperture scans but finds nothing* User '{username}' not found```")
            return

        user_data = await bot.create_or_get_user_data(target_id, username)
        user_data['hunger'] = hunger_value
        await bot.save_user_data(target_id, user_data)

        await ctx.send(
            f"```*The engines hum with satisfaction* Hunger for {username} set to {fmt(hunger_value)}```"
        )

    async def set_global_hunger(value_str: str):
        try:
            hunger_value = float(value_str)
        except ValueError:
            await ctx.send(f"```*The mechanisms sputter unusably* Invalid hunger value '{value_str}'```")
            return

        bot.global_hunger = hunger_value
        bot.config.global_hunger = hunger_value
        bot.save_config()

        await ctx.send(
            f"```*The hunger gauge adjusts* Global hunger set to {fmt(hunger_value)}```"
        )

    bot = ctx.bot

    if not hunger_args:
        author_id = str(ctx.author.id)
        subject = await get_author_pronoun(ctx, author_id, "subject")
        await ctx.send(
            f"```*The gears whir softly* {subject.title()} must provide a hunger value:\n"
            "  !sethunger <float>\n"
            "  !sethunger : <username> <float>```"
        )
        return

    if hunger_args.startswith(':'):
        parts = hunger_args.split(':', 1)[1].strip().split()
        if len(parts) != 2:
            author_id = str(ctx.author.id)
            subject = await get_author_pronoun(ctx, author_id, "subject")
            await ctx.send(
                f"```*The gears whirl in confusion* {subject.title()} must use format:\n"
                "  !sethunger : <username> <float>```"
            )
            return

        username, value_str = parts
        await set_user_hunger(username, value_str)
    else:
        value_str = hunger_args.strip()
        await set_global_hunger(value_str)


from discord.ext import commands

@commands.command(name='status')
@admin_only()
async def check_status(ctx, *, args: str = None):
    """
    Check whether a user is marked as consumed.
    Usage (admin-only): !status : <username>
    """
    bot = ctx.bot
    username, target_id, target_data = await resolve_target(ctx, args=args, command_name="status")
    if not username:
        return

    queue = bot.message_queues[ctx.channel.id]
    status = target_data.get("consumed", False)


    if target_data.get("consumed", False):
        await queue.put(
            f"```*{username} is CONSUMED```"
        )
    else:
        await queue.put(
            f"```{username} NOT CONSUMED```"
        )


@commands.command(name='setstatus')
@admin_only()
async def set_status(ctx, *, args: str = None):
    """
    Set whether a user is marked as consumed.
    Usage (admin-only): !setstatus : <username> <status>
    Status can be: true, false, t, f, consumed (not case sensitive)
    """
    bot = ctx.bot

    if not args or ':' not in args:
        return

    raw = args.split(':', 1)[1].strip()
    if not raw:
        return

    parts = raw.split(None, 1)
    if len(parts) < 2:
        return

    username_part = parts[0]
    status_token = parts[1].strip().lower()

    if status_token in ("true", "t", "consumed"):
        new_value = True
    elif status_token in ("false", "f"):
        new_value = False
    else:
        queue = bot.message_queues[ctx.channel.id]
        await queue.put(
            "```*The mechanisms reject the input* Status must be one of: true, false, t, f, consumed```"
        )
        return

    username, target_id, target_data = await resolve_target(
        ctx,
        args=f": {username_part}",
        command_name="setstatus"
    )
    if not username:
        return

    queue = bot.message_queues[ctx.channel.id]

    success = await bot.update_user_field(target_id, "consumed", new_value)
    if not success:
        await queue.put("*The mechanisms jam; the status could not be altered.*")
        return

    if new_value:
        await queue.put(
            f"```{username} marked as CONSUMED```"
        )
    else:
        await queue.put(
            f"```{username} marked as NOT CONSUMED```"
        )




@commands.command(name='creature')
@admin_only()
async def creature_command(ctx, *, args: str = None):
    """
    Generate a creature based on a user's fears.
    Usage (admin-only): !creature : <username>
    """
    bot = ctx.bot
    username, target_id, target_data = await resolve_target(ctx, args=args, command_name="creature")
    if not username:
        return

    async def generate_creature_task() -> None:
        try:
            queue = bot.message_queues[ctx.channel.id]

            entity, creature_desc, img_bytes = await bot.generate_creature(
                ctx.channel,
                target_id,
                include_img=True,
            )

            bot.pending_creatures[target_id] = (entity, creature_desc)

            await queue.put(f"*{creature_desc}*")

            if img_bytes is not None:
                file = discord.File(io.BytesIO(img_bytes), filename="creature.png")
                await ctx.send(file=file)
        except Exception as e:
            logger.error(f"Error generating creature: {str(e)}", exc_info=True)
            queue = bot.message_queues[ctx.channel.id]
            await queue.put("`*A horrible grinding sound emanates from its mechanisms*`")

    await bot.message_queues[ctx.channel.id].put(generate_creature_task)


@commands.command(name='consume')
@admin_only()
async def consume_command(ctx, *, args: str = None, ignore_status=False):
    """
    Consume a user, satisfying hunger.
    Usage (admin-only): !consume : <username>
    """
    bot = ctx.bot
    username, target_id, target_data = await resolve_target(ctx, args=args, command_name="consume")
    if not username:
        return
    if target_data.get("consumed", False):
        await bot.message_queues[ctx.channel.id].put(
            f"```*A clicking sound comes from within* {username} is already consumed```"
        )
        return

    async def consume_task() -> None:
        try:
            queue = bot.message_queues[ctx.channel.id]
            if target_id in bot.pending_creatures:
                entity, creature_desc = bot.pending_creatures[target_id]
            else:
                entity = await bot.select_entity_for_user(target_data)
                creature_context = {
                    "entity": entity,
                    "setting": bot.channel_settings.get(str(ctx.channel.id), "A mysterious room"),
                    "user_data": target_data,
                    "global_hunger": bot.global_hunger,
                    "event_type": "feeding_start"
                }
                creature_desc = await queue.execute_api_task(bot.llm_client.generate_event_response, creature_context)
                bot.pending_creatures[target_id] = (entity, creature_desc)
                await queue.put(f"*{creature_desc}*")
                await asyncio.sleep(2)

            await bot.consume_user(ctx.channel, target_id, entity, creature_desc)
            if target_id in bot.pending_creatures:
                del bot.pending_creatures[target_id]
        except Exception as e:
            logger.error(f"Error in consume_command task: {str(e)}", exc_info=True)
            await bot.message_queues[ctx.channel.id].put(
                "*The ritual faltered, and consumption failed. The gears grind to a halt.*")

    await bot.message_queues[ctx.channel.id].put(consume_task)



@commands.command(name='regurgitate')
@admin_only()
async def regurgitate_command(ctx, *, args: str = None):
    """
    Regurgitate a consumed user.
    Usage (admin-only): !regurgitate : <username>
    """
    bot = ctx.bot
    username, target_id, target_data = await resolve_target(ctx, args=args, command_name="regurgitate")
    if not username:
        return
    if not target_data.get("consumed", False):
        await bot.message_queues[ctx.channel.id].put(
            f"```*A wet grinding from within* {username} has not yet been consumed```"
        )
        return

    async def regurgitate_task() -> None:
        queue = bot.message_queues[ctx.channel.id]
        try:
            await bot.regurgitate_user(ctx.channel, target_id)
        except Exception as e:
            logger.error(f"Error in regurgitate command: {str(e)}", exc_info=True)
            await queue.put("*The ritual faltered, and regurgitation failed. The mechanisms convulse violently.*")

    await bot.message_queues[ctx.channel.id].put(regurgitate_task)


@commands.command(name='doppel')
@admin_only()
async def doppelganger_command(ctx, *, args: str = None):
    bot = ctx.bot
    username, target_id, target_data = await resolve_target(ctx, args=args, command_name="doppel")
    if not username:
        return

    queue = bot.message_queues[ctx.channel.id]

    async def doppelganger_command_task() -> None:
        try:
            if target_id not in bot.langgraph_handler.doppelgangers:
                summary = await queue.execute_api_task(
                    bot.langgraph_handler.summarize_user,
                    bot.llm_client,
                    target_id,
                    target_data
                )

                await queue.execute_api_task(
                    bot.langgraph_handler.create_doppelganger,
                    bot.llm_client,
                    target_id,
                    target_data,
                    summary
                )

                entity = await bot.select_entity_for_user(target_data)

                reveal_context = {
                    "entity": entity,
                    "setting": bot.channel_settings.get(str(ctx.channel.id), "A mysterious room"),
                    "user_data": target_data,
                    "global_hunger": bot.global_hunger,
                    "event_type": "doppelganger_reveal",
                    "user_id": target_id
                }

                reveal_desc = await queue.execute_api_task(
                    bot.llm_client.generate_event_response,
                    reveal_context
                )

                if not reveal_desc:
                    await queue.put("*The doppelganger resists definition and does not yet take shape.*")
                    return

                img_bytes = None
                if getattr(bot, "use_img", False) and getattr(bot, "img_client", None) is not None:
                    try:
                        imgs = await bot.img_client.generate_txt2img(reveal_desc)
                        if imgs:
                            img_bytes = imgs[0]
                    except Exception as e:
                        logger.error(f"Error generating doppelganger img: {str(e)}", exc_info=True)

                if img_bytes is not None:
                    async def send_doppel_with_img():
                        file = discord.File(io.BytesIO(img_bytes), filename="doppelganger.png")
                        await ctx.send(content=f"*{reveal_desc}*", file=file)
                    await queue.put(send_doppel_with_img)
                else:
                    await queue.put(f"*{reveal_desc}*")
            else:
                chat_history = await queue.execute_api_task(
                    bot.langgraph_handler.get_chat_history,
                    str(ctx.channel.id),
                    10
                )

                recent_context = ""
                for msg in chat_history:
                    msg_username = msg.get("username", "Unknown")
                    message = msg.get("message", "")
                    recent_context += f"{msg_username}: {message}\n"

                doppelganger_context = {
                    "user_id": target_id,
                    "user_data": target_data,
                    "global_hunger": bot.global_hunger,
                    "recent_context": recent_context,
                    "channel_id": str(ctx.channel.id)
                }

                doppelganger_message = await queue.execute_api_task(
                    bot.langgraph_handler.generate_doppelganger_message,
                    bot.llm_client,
                    doppelganger_context
                )

                if doppelganger_message:
                    doppelganger = bot.langgraph_handler.doppelgangers[target_id]
                    original_name = doppelganger["original_user_data"].get('names', ['Unknown'])[0]
                    await queue.put(f"{original_name}: {doppelganger_message}")
                else:
                    await queue.put("*The doppelganger remains silent, staring blankly*")
        except Exception as e:
            logger.error(f"Error in doppelganger command: {str(e)}", exc_info=True)
            await queue.put(
                "*The ritual faltered, and the doppelganger could not be summoned. The mechanisms shake violently.*"
            )

    await queue.put(doppelganger_command_task)


@commands.command(name='doppelspeak')
@admin_only()
async def doppelspeak_command(ctx, *, content: str = None):
    bot = ctx.bot

    author_id = str(ctx.author.id)
    subject = await get_author_pronoun(ctx, author_id, "subject")

    if not content:
        await ctx.send(
            f"```*The gears clatter, expecting a host* {subject.title()} must specify a target: !doppelspeak : username [prompt]```"
        )
        return

    if ':' not in content:
        await ctx.send(
            f"```*The mechanisms grind, confused* {subject.title()} must use format: !doppelspeak : username [prompt]```"
        )
        return

    after_colon = content.split(':', 1)[1].strip()
    if not after_colon:
        await ctx.send(
            f"```*The aperture dilates, waiting* {subject.title()} must provide a username after ':'```"
        )
        return

    parts = after_colon.split(None, 1)
    if len(parts) == 1:
        target_username = parts[0]
        prompt = ""
    else:
        target_username, prompt = parts[0], parts[1]

    target_id, target_data = await find_user(bot, target_username)

    if not target_id:
        found = False
        for guild in bot.guilds:
            for member in guild.members:
                if (
                    target_username.lower() == member.name.lower()
                    or target_username.lower() == member.display_name.lower()
                ):
                    target_id = str(member.id)
                    found = True
                    break
            if found:
                break

        if not found:
            await ctx.send(
                f"```*The machine whirs but finds no match* User '{target_username}' not found```"
            )
            return

    if not target_data:
        target_data = await bot.create_or_get_user_data(target_id, target_username)

    queue = bot.message_queues[ctx.channel.id]

    async def doppelspeak_task() -> None:
        try:
            if target_id not in bot.langgraph_handler.doppelgangers:
                summary = await queue.execute_api_task(
                    bot.langgraph_handler.summarize_user,
                    bot.llm_client,
                    target_id,
                    target_data,
                )
                await queue.execute_api_task(
                    bot.langgraph_handler.create_doppelganger,
                    bot.llm_client,
                    target_id,
                    target_data,
                    summary,
                )

            chat_history = await queue.execute_api_task(
                bot.langgraph_handler.get_chat_history,
                str(ctx.channel.id),
                10,
            )

            lines = []
            for msg in chat_history:
                msg_username = msg.get("username", "Unknown")
                msg_text = msg.get("message", "")
                lines.append(f"{msg_username}: {msg_text}")

            if prompt:
                lines.append(f"{target_username} (prompt): {prompt}")

            recent_context = "\n".join(lines)

            doppelganger_context = {
                "user_id": target_id,
                "user_data": target_data,
                "global_hunger": bot.global_hunger,
                "recent_context": recent_context,
                "channel_id": str(ctx.channel.id),
            }

            doppelganger_message = await queue.execute_api_task(
                bot.langgraph_handler.generate_doppelganger_message,
                bot.llm_client,
                doppelganger_context,
            )

            if doppelganger_message:
                doppelganger = bot.langgraph_handler.doppelgangers.get(target_id)
                if doppelganger and "original_user_data" in doppelganger:
                    original_name = doppelganger["original_user_data"].get("names", ["Unknown"])[0]
                else:
                    original_name = target_username
                await queue.put(f"{original_name}: {doppelganger_message}")
            else:
                await queue.put(
                    "*The doppelganger remains silent, its mouth full of static.*"
                )
        except Exception as e:
            logger.error(f"Error in doppelspeak command: {str(e)}", exc_info=True)
            await queue.put(
                "*The ritual falters and the doppelganger cannot find its voice.*"
            )

    await queue.put(doppelspeak_task)
