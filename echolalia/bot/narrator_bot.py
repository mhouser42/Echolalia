import discord
from discord.ext import commands
import logging
import json
from typing import Dict, Optional, Tuple, Any, List
import asyncio
from collections import defaultdict
import time
import random
import os
import re
from io import BytesIO

from echolalia.bot.message_queue import MessageQueue
from echolalia.llm import create_llm_client
from echolalia.llm.langgraph_client import LangGraphClient
from echolalia.image import create_img_client

from echolalia.commands import setup_commands
from echolalia.db import MongoDBClient, UserModel
from echolalia.utils.fears import expand_fears

logger = logging.getLogger('NarratorBot')


class NarratorBot(commands.Bot):
    def __init__(self, config, discord_token: str, mongo_connection_string: str = None):
        intents = discord.Intents.all()

        self.config = config

        super().__init__(
            command_prefix=config.command_prefix,
            intents=intents,
            case_insensitive=True
        )

        self.discord_token = discord_token
        self.mongo_connection_string = mongo_connection_string

        self.name_to_user_id = {}

        self.valid_fears = config.fear_entities
        self._initialize_fears()
        self.global_hunger = config.global_hunger
        self.hunger_rate = config.hunger_rate
        self._last_checked_hunger = 0
        self.channel_settings = config.channel_settings
        self.narrative_context = {"active_users": {}}

        discord_rate_limit = config.discord_rate_limit
        api_rate_limit = config.api_rate_limit

        self.active_channels = set(config.active_channels)

        def is_channel_active(channel_id: int) -> bool:
            return channel_id in self.active_channels

        self.message_queues = defaultdict(lambda: MessageQueue(
            discord_rate_limit=discord_rate_limit,
            api_rate_limit=api_rate_limit,
            active_channels_checker=is_channel_active
        ))

        self.initial_channel_names = config.initial_channels
        self.typing_timeout = config.typing_timeout
        self.max_batch_wait = config.max_batch_wait
        self.send_startup_message = config.send_startup_message
        self.send_shutdown_message = config.send_shutdown_message
        self.remember_users_by_default = config.remember_users_by_default
        self.remove_command('help')

        setup_commands(self)

        self.pending_creatures = {}

        self._admin_cache = {}

        self.mongo_db = self._initialize_mongodb()

        self.llm_client = create_llm_client(
            provider=config.llm.provider,
            llm_config=config.llm,
            fear_entities=config.fear_entities,
            mongo_db=self.mongo_db
        )

        self.img_client = None
        if getattr(config, "use_img", False) and getattr(config, "img", None) is not None and getattr(config.img, "provider", None):
            try:
                self.img_client = create_img_client(
                    provider=config.img.provider,
                    img_config=config.img
                )
            except Exception as exc:
                logger.error(f"Failed to initialize img client: {str(exc)}", exc_info=True)

        self.langgraph_handler = LangGraphClient()

        logger.info(f"NarratorBot initialized (provider={config.llm.provider})")

    def _initialize_mongodb(self) -> MongoDBClient:
        """Initialize the MongoDB connection handler."""
        connection_string = self.mongo_connection_string or self.config.mongo_connection
        logger.info(f"Connecting to MongoDB at: {connection_string}")
        return MongoDBClient(connection_string)

    def _initialize_fears(self):
        """Initialize fear data from config."""
        self.all_fears = set()
        self.valid_fears = self.config.fear_entities

        for entity_data in self.valid_fears.values():
            if 'fears' in entity_data:
                self.all_fears.update(fear.lower() for fear in entity_data['fears'])

        logger.info(f"Loaded {len(self.all_fears)} unique fears from {len(self.valid_fears)} entities")

    async def on_command_error(self, ctx, error):
        """
        Handle command errors globally.
        :param ctx: The command context
        :param error: The error that was raised
        :return: None, sends an error message to the channel
        """
        if isinstance(error, commands.MissingRequiredArgument):
            param = error.param.name
            logger.error(f"Missing required argument: {param}")
            await ctx.send(f'`*Its mechanisms grind to a halt, awaiting {param}*`')
        elif isinstance(error, commands.CommandNotFound):
            logger.error(f"Command not found: {ctx.message.content}")
            await ctx.send('`.They tilts .their head in confusion, gears clicking uncertainly*`')
        else:
            logger.error(f"Unhandled command error: {str(error)}", exc_info=True)
            await ctx.send('`*A horrible grinding sound emanates from its mechanisms*`')

    def save_config(self):
        """Save config to files using structured config methods."""
        try:
            self.config.global_hunger = self.global_hunger
            self.config.active_channels = list(self.active_channels)
            self.config.channel_settings = self.channel_settings

            self.config.save()

            logger.info("Configuration saved successfully")
        except Exception as error:
            logger.error(f"Failed to save configuration: {str(error)}")

    async def load_fears_from_db(self):
        """Load fear data from the database."""
        try:
            fear_entities = await self.mongo_db.get_fear_entities()

            self.valid_fears = {}
            for entity in fear_entities:
                entity_name = entity.get('name')
                if entity_name:
                    self.valid_fears[entity_name] = entity

            self.all_fears = set()
            for entity_data in self.valid_fears.values():
                if 'fears' in entity_data:
                    self.all_fears.update(fear.lower() for fear in entity_data['fears'])

            logger.info(f"Loaded {len(self.all_fears)} unique fears from {len(self.valid_fears)} entities in database")
        except Exception as e:
            logger.error(f"Error loading fears from database: {str(e)}")

    async def setup_hook(self):
        """Set up the config and load necessary data."""
        logger.info("Setting up the config...")

        try:
            await self.mongo_db.create_indexes()
            logger.info("MongoDB indexes created")

            await self.load_fears_from_db()

            await self.llm_client.initialize()

        except Exception as e:
            logger.error(f"Failed to create MongoDB indexes: {str(e)}", exc_info=True)
            raise

        try:
            users = await self.mongo_db.get_users()

            self.name_to_user_id.clear()
            self._admin_cache.clear()

            for user in users:
                user_id = user['user_id']

                for name in user.get('names', []):
                    self.name_to_user_id[name.lower()] = user_id

                is_admin = user.get('is_admin', False)
                self._admin_cache[user_id] = is_admin
                if is_admin:
                    logger.info(f"User {user_id} loaded with admin privileges")

            logger.info(f"Built name index and admin cache for {len(users)} users")
        except Exception as e:
            logger.error(f"Error building caches from MongoDB: {str(e)}", exc_info=True)
            raise

        self.bg_task = self.loop.create_task(self.message_sender())

    async def build_name_index(self):
        """Build name index from MongoDB data."""
        try:
            users = await self.mongo_db.get_users()
            self.name_to_user_id.clear()

            for user in users:
                user_id = user['user_id']
                for name in user.get('names', []):
                    self.name_to_user_id[name.lower()] = user_id

            logger.info(f"Built name index for {len(users)} users")
        except Exception as e:
            logger.error(f"Error building name index from MongoDB: {str(e)}")
            self.name_to_user_id = {}

    async def get_user_data(self, user_id: str) -> Optional[Dict[str, Any]]:
        """
        Get user data directly from MongoDB.

        Args:
            user_id: The Discord user ID

        Returns:
            User data dictionary or None if not found
        """
        try:
            user_data = await self.mongo_db.get_user(user_id)
            if user_data:
                return UserModel.from_db_model(user_data)
            return None
        except Exception as e:
            logger.error(f"Error retrieving user {user_id} from MongoDB: {str(e)}")
            return None

    def is_admin(self, user_id: str) -> bool:
        """
        Check if a user has admin privileges.
        Uses caching to avoid frequent database calls.

        Args:
            user_id: The Discord user ID as a string

        Returns:
            True if the user is an admin, False otherwise
        """
        if user_id in self._admin_cache:
            admin_status = self._admin_cache[user_id]
            logger.debug(f"Admin check for {user_id} from cache: {admin_status}")
            return admin_status

        if user_id == "436517390100987916":
            self._admin_cache[user_id] = True
            logger.info(f"Auto-granting admin access to owner: {user_id}")
            return True

        logger.warning(f"Admin check for uncached user {user_id} - defaulting to False")
        return False

    async def update_admin_cache(self):
        """
        Force-update the admin cache from MongoDB.
        """
        try:
            users = await self.mongo_db.get_users()

            updated_count = 0
            for user in users:
                user_id = user['user_id']
                is_admin = user.get('is_admin', False)

                if user_id not in self._admin_cache or self._admin_cache[user_id] != is_admin:
                    self._admin_cache[user_id] = is_admin
                    updated_count += 1

            logger.info(f"Admin cache updated for {updated_count} users")
            return True
        except Exception as e:
            logger.error(f"Error updating admin cache: {str(e)}", exc_info=True)
            return False

    async def create_or_get_user_data(self, user_id: str, display_name: str) -> dict:
        """
        Get user data for a user ID, creating it if it doesn't exist.

        Args:
            user_id: The Discord user ID
            display_name: The user's current display name

        Returns:
            The user's data dictionary
        """
        user_data = await self.get_user_data(user_id)

        if not user_data:
            user_data = UserModel.create_default_user(
                user_id,
                display_name,
                remember_by_default=self.remember_users_by_default
            )
            user_data.pop("user_id")

            mongo_data = UserModel.to_db_model(user_data, user_id)
            await self.mongo_db.save_user(mongo_data)

            for name in user_data.get('names', []):
                self.name_to_user_id[name.lower()] = user_id

            logger.info(
                f"Created new user: {user_id} ({display_name}), remember setting: {not user_data.get('forget_on_shutdown', False)}")
        else:
            for guild in self.guilds:
                member = guild.get_member(int(user_id))
                if member and display_name in (member.name, member.display_name):
                    if display_name not in user_data.get('aliases', []):
                        user_data['aliases'].append(display_name)

                        mongo_data = UserModel.to_db_model(user_data, user_id)
                        await self.mongo_db.save_user(mongo_data)
                    break

        return user_data

    async def save_user_data(self, user_id: str, user_data: Dict[str, Any]) -> bool:
        """
        Save user data to MongoDB.

        Args:
            user_id: The Discord user ID
            user_data: The user data to save

        Returns:
            True if successful
        """
        try:
            mongo_data = UserModel.to_db_model(user_data, user_id)
            success = await self.mongo_db.save_user(mongo_data)

            if success:
                for name in user_data.get('names', []):
                    self.name_to_user_id[name.lower()] = user_id

                if 'is_admin' in user_data:
                    self._admin_cache[user_id] = user_data['is_admin']
                    logger.info(f"Updated admin cache for user {user_id}: {user_data['is_admin']}")

                return success
            else:
                logger.error(f"Failed to save user data for {user_id}")
                return False
        except Exception as e:
            logger.error(f"Error saving user {user_id} to MongoDB: {str(e)}")
            return False

    async def update_user_field(self, user_id: str, field: str, value: Any) -> bool:
        """
        Update a single field in user data.

        Args:
            user_id: The Discord user ID
            field: The field to update
            value: The new value

        Returns:
            True if successful
        """
        user_data = await self.get_user_data(user_id)
        if not user_data:
            return False

        user_data[field] = value
        return await self.save_user_data(user_id, user_data)

    async def initialize_echolalia_profile(self):
        """
        Initialize Echolalia's own user profile on startup.
        This ensures the config has its own identity with appropriate bio and pronouns.
        """
        bot_id = str(self.user.id)
        bot_display_name = "Echolalia"

        profile_data = await self.get_user_data(bot_id)
        if not profile_data:
            profile_data = await self.create_or_get_user_data(bot_id, bot_display_name)

            profile_data['bio'] = (
                "A strange, many-limbed automaton. "
                "Its head and arms are a porcelain-white plastic, resembling that of a mannequin's. "
                "Its gnarled, many jointed limbs end in delicate, fully articulated hands. "
                "Its face is a giant megaphone, which repeats your words in a pitch perfect micmicry of your own voice. "
                "The entire side of its head is exposed, revealing a complex "
                "interconnection of gears, tubes, and wires. A large central cog has a aperture-like eye "
                "which dilates and contracts as it twists its neck stare at you. "
                "On its back is a large glass funnel full of golden coins, "
                "which disappear into the torso of the machine as it listens and speaks"
            )

            profile_data['pronouns'] = {
                'subject': 'it/they',
                'object': 'it/them',
                'possessive': 'theirs'
            }

            if 'names' not in profile_data or not profile_data['names']:
                profile_data['names'] = ["Echolalia"]

            await self.save_user_data(bot_id, profile_data)
            logger.info(f"Created Echolalia profile for config ID: {bot_id}")
        else:
            logger.info(f"Echolalia profile exists for config ID: {bot_id}")

    def generate_user_info_message(self, user_data: dict, info_type: str = 'all') -> str:
        """Generate a formatted info message about a user."""
        parts = []

        if info_type in ('all', 'names'):
            if user_data.get('names'):
                parts.append(f"Preferred Name: {user_data['names'][0].title()}")
                if len(user_data['names']) > 1:
                    parts.append(f"Other Names: {', '.join(n.title() for n in user_data['names'][1:])}")

            if user_data.get('aliases'):
                if not user_data.get('names'):
                    parts.append(f"Name: {user_data['aliases'][-1]}")
                parts.append(f"Aliases: {', '.join(user_data['aliases'])}")

        if info_type in ('all', 'bio'):
            bio = user_data.get('bio', 'No bio set.')
            parts.append(f"Bio: {bio}")

        if info_type in ('all', 'fears'):
            fears = user_data.get('fears', [])
            fears_text = ", ".join(fears) if fears else "None registered"
            parts.append(f"Fears: {fears_text}")

        if info_type in ('all', 'pronouns'):
            pronouns = user_data.get('pronouns', {'subject': 'N/A', 'object': 'N/A', 'possessive': 'N/A'})
            parts.append(f"Pronouns: {pronouns['subject']}/{pronouns['object']}/{pronouns['possessive']}")

        if not parts:
            parts.append(f"No information available for type: {info_type}")

        result = "```" + "\n".join(parts) + "```"

        if len(result) > 1900:
            return "```" + "\n".join(parts)[:1900] + "...```"

        return result

    async def get_channel_setting(self, ctx):
        """
        Send the current narrative setting for the channel, and optionally generate an image
        of the setting if img generation is enabled and an img_client is available.
        """
        channel_id = str(ctx.channel.id)
        setting = self.config.get_channel_setting(channel_id)

        message_text = f"```Current setting for this channel: {setting}```"

        img_enabled = bool(getattr(self.config, "use_img", False))
        img_client = getattr(self, "img_client", None)

        if not img_enabled or img_client is None:
            await ctx.send(message_text)
            return

        try:
            imgs = await img_client.generate_txt2img(setting)
        except Exception as e:
            logger.error(f"Error generating setting img: {str(e)}", exc_info=True)
            await ctx.send(message_text)
            return

        if not imgs:
            await ctx.send(message_text)
            return

        img_bytes = imgs[0]
        file = discord.File(BytesIO(img_bytes), filename="setting.png")
        await ctx.send(content=message_text, file=file)

    async def set_channel_setting(self, ctx, *, setting: str):
        """
        Update the narrative setting for the channel, wrapped in triple backticks.
        """
        channel_id = str(ctx.channel.id)
        self.config.set_channel_setting(channel_id, setting)
        self.channel_settings = self.config.channel_settings
        self.save_config()
        await ctx.send(f"```Channel setting updated to: {setting}```")

    async def list_active_channels(self, ctx):
        """
        Send a list of all currently active channels, wrapped in triple backticks.
        """
        active_info = []
        for channel_id in self.active_channels:
            channel = self.get_channel(channel_id)
            if channel:
                active_info.append(f"{channel.guild.name}: #{channel.name} (ID: {channel.id})")
        if active_info:
            await ctx.send("```Active Channels:\n" + "\n".join(active_info) + "```")
        else:
            await ctx.send("```There are no active channels.```")

    async def cmd_list_channels(self, ctx):
        """
        Send a list of all channels from all guilds that the config can see, wrapped in triple backticks.
        """
        channels_info = []
        for guild in self.guilds:
            channels_info.append(f"Channels in {guild.name}:")
            for channel in guild.text_channels:
                channels_info.append(f"- #{channel.name} (ID: {channel.id})")
        if channels_info:
            await ctx.send("```" + "\n".join(channels_info) + "```")
        else:
            await ctx.send("```No channels found.```")

    async def on_ready(self):
        """Called when the config is ready and connected."""
        logger.info(f'{self.user} is now online and ready!')
        logger.info(f'Bot process ID: {os.getpid()}')
        logger.info(f'Connected to {len(self.guilds)} channel(s):')
        for guild in self.guilds:
            logger.info(f'  - {guild.name} (ID: {guild.id})')
        await self.list_all_channels()
        await self.initialize_echolalia_profile()
        await self.activate_initial_channels()

    async def on_typing(self, channel, user, when):
        """Handle user typing events."""
        if channel.id not in self.active_channels or user == self.user:
            return

        queue = self.message_queues[channel.id]
        async with queue.processing_lock:
            queue.typing_users.add(user.id)
            queue.last_typing_time = time.time()

            if queue.typing_check_task and not queue.typing_check_task.done():
                queue.typing_check_task.cancel()

            queue.typing_check_task = asyncio.create_task(self.monitor_typing_status(channel.id, user.id))
            logger.debug(f"User {user.id} now typing in channel {channel.id}. Total typing: {len(queue.typing_users)}")

    async def monitor_typing_status(self, channel_id: int, user_id: int):
        """Monitor typing status for batch processing."""
        queue = self.message_queues[channel_id]
        try:
            await asyncio.sleep(3)
            async with queue.processing_lock:
                queue.typing_users.discard(user_id)
                if not queue.typing_users:
                    queue.last_typing_time = time.time()
                    logger.debug(f"No users typing in channel {channel_id}, starting batch timer")
                    if len(queue.messages) > 0 and (queue.batch_task is None or queue.batch_task.done()):
                        queue.batch_task = asyncio.create_task(self.batch_processor(channel_id))
        except asyncio.CancelledError:
            logger.debug(f"Typing monitor for user {user_id} in channel {channel_id} was cancelled")

    async def batch_processor(self, channel_id: int):
        """Process message batches with timing controls."""
        queue = self.message_queues[channel_id]
        start_time = time.time()

        try:
            while True:
                current_time = time.time()

                if not queue.typing_users and current_time - queue.last_typing_time >= self.typing_timeout:
                    if queue.messages:
                        await self.process_message_batch(channel_id)
                    break

                if current_time - start_time >= self.max_batch_wait:
                    logger.debug(f"Max batch wait time reached for channel {channel_id}")
                    if queue.messages:
                        await self.process_message_batch(channel_id)
                    break

                await asyncio.sleep(0.5)
        except asyncio.CancelledError:
            logger.debug(f"Batch processor for channel {channel_id} was cancelled")
        except Exception as e:
            logger.error(f"Error in batch processor for channel {channel_id}: {str(e)}", exc_info=True)

    def extract_mentions(self, content: str, message_object=None) -> list:
        """
        Extract mentions from a Discord message and return a list of user IDs.

        Args:
            content: The message content string
            message_object: Optional Discord message object that contains mentions

        Returns:
            List of user IDs that were mentioned
        """
        mentioned_ids = []

        if message_object and hasattr(message_object, 'mentions'):
            mentioned_ids = [str(user.id) for user in message_object.mentions]

        else:
            mention_pattern = r'<@!?(\d+)>'
            import re

            matches = re.findall(mention_pattern, content)
            for user_id in matches:
                if user_id not in mentioned_ids:
                    mentioned_ids.append(user_id)

        return mentioned_ids

    async def on_message(self, message) -> None:
        """Process incoming messages."""
        if message.author == self.user:
            return
        if message.content.startswith(self.command_prefix):
            await self.process_commands(message)
            return
        if message.channel.id not in self.active_channels:
            return

        user_id = str(message.author.id)
        user_data = await self.get_user_data(user_id)

        if user_data and user_data.get('consumed', False):
            logger.info(f"Ignoring message from consumed user {user_id}")
            return

        channel_id = message.channel.id
        queue = self.message_queues[channel_id]

        self.global_hunger += self.hunger_rate
        if user_data:
            user_data['hunger'] = user_data.get('hunger', 0.0) + self.hunger_rate
            await self.save_user_data(user_id, user_data)

        logger.info(f"Message from {message.author.name} ({user_id}) in channel {channel_id}: {message.content}")

        async with queue.processing_lock:
            MAX_CHAR_LIMIT = 2048

            queue.messages.append((user_id, message.content, message))
            queue.char_count += len(message.content)
            queue.last_message_time = time.time()

            if len(queue.messages) == 1 and (queue.batch_task is None or queue.batch_task.done()):
                queue.batch_task = asyncio.create_task(self.batch_processor(channel_id))
                logger.debug(f"Started new batch processor for channel {channel_id}")

            if queue.char_count >= MAX_CHAR_LIMIT:
                logger.debug(f"Character limit reached in channel {channel_id}, processing immediately")
                if queue.batch_task and not queue.batch_task.done():
                    queue.batch_task.cancel()
                queue.batch_task = asyncio.create_task(self.process_message_batch(channel_id))

    async def process_message_batch(self, channel_id: int) -> None:
        """
        Process and send a batch of messages.

        Args:
            channel_id: The channel ID to process messages for
        """
        queue = self.message_queues[channel_id]
        channel = self.get_channel(channel_id)

        if not channel:
            return

        async with queue.processing_lock:
            if not queue.messages or queue.is_processing:
                return

            queue.is_processing = True
            messages_to_process = queue.messages.copy()
            queue.messages = []
            queue.char_count = 0

        try:
            processed_messages = defaultdict(list)
            self.narrative_context["active_users"] = {}
            self.narrative_context["mentioned_users"] = {}
            all_mentioned_users = set()

            for author_id, content, raw_message in messages_to_process:
                author = self.get_user(int(author_id))
                if not author:
                    continue

                await queue.execute_api_task(
                    self.langgraph_handler.store_message,
                    str(channel_id),
                    author_id,
                    content,
                    author.display_name
                )

                user_data = await self.get_user_data(author_id)
                if user_data and user_data.get('consumed', False):
                    continue

                if not user_data:
                    user_data = await self.create_or_get_user_data(author_id, author.display_name)

                if user_data and user_data.get('fears'):
                    logger.debug(f"User {author_id} has fears: {user_data.get('fears')}")

                preferred_name = user_data.get('names', [author.display_name])[0] if user_data and user_data.get(
                    'names') else author.display_name

                self.narrative_context["active_users"][author_id] = {
                    "preferred_name": preferred_name,
                    "pronouns": user_data.get('pronouns', {'subject': 'it', 'object': 'it',
                                                           'possessive': 'its'}) if user_data else {'subject': 'it',
                                                                                                    'object': 'it',
                                                                                                    'possessive': 'its'},
                    "fears": user_data.get('fears', []) if user_data else [],
                    "bio": user_data.get('bio', '') if user_data else ''
                }

                mentioned_ids = self.extract_mentions(content, raw_message)
                for mentioned_id in mentioned_ids:
                    all_mentioned_users.add(mentioned_id)

                processed_messages[author_id].append((content, mentioned_ids))

            for mentioned_id in all_mentioned_users:
                mentioned_user = self.get_user(int(mentioned_id))
                if not mentioned_user:
                    continue

                mentioned_data = await self.get_user_data(mentioned_id)
                if mentioned_data and mentioned_data.get('consumed', False):
                    continue

                mentioned_name = mentioned_data.get('names', [mentioned_user.display_name])[
                    0] if mentioned_data and mentioned_data.get(
                    'names') else mentioned_user.display_name

                self.narrative_context["mentioned_users"][mentioned_id] = {
                    "preferred_name": mentioned_name,
                    "pronouns": mentioned_data.get('pronouns', {'subject': 'they', 'object': 'them',
                                                                'possessive': 'their'}) if mentioned_data else {
                        'subject': 'they', 'object': 'them', 'possessive': 'their'},
                    "fears": mentioned_data.get('fears', []) if mentioned_data else [],
                    "bio": mentioned_data.get('bio', '') if mentioned_data else ''
                }

            combined_input = []
            for author_id, messages_with_mentions in processed_messages.items():
                author_name = self.narrative_context["active_users"][author_id]["preferred_name"]

                for content, mentioned_ids in messages_with_mentions:
                    message_text = f"{author_name}: {content}"

                    if mentioned_ids:
                        mention_names = []
                        for m_id in mentioned_ids:
                            if m_id in self.narrative_context["mentioned_users"]:
                                mention_names.append(self.narrative_context["mentioned_users"][m_id]["preferred_name"])

                        if mention_names:
                            message_text += f" [Mentioning: {', '.join(mention_names)}]"

                    combined_input.append(message_text)

            full_input = "\n".join(combined_input)
            if not combined_input:
                logger.warning(f"No valid messages to process in channel {channel_id}")
                return

            logger.debug(
                f"Processing batch of {len(messages_to_process)} messages with mentions: {full_input[:100]}...")

            try:
                chat_history = await queue.execute_api_task(
                    self.langgraph_handler.get_chat_history,
                    str(channel_id)
                )

                self.narrative_context["channel_settings"] = self.channel_settings

                response = await queue.execute_api_task(
                    self.llm_client.generate_response,
                    full_input,
                    str(channel_id),
                    self.narrative_context,
                    chat_history
                )

                if "</think>" in response:
                    response = response.split("</think>", 1)[1].strip()

                await queue.put(response)

                if hasattr(self.langgraph_handler, 'doppelgangers') and self.langgraph_handler.doppelgangers:
                    doppelganger_id = await queue.execute_api_task(
                        self.langgraph_handler.should_doppelganger_respond,
                        str(channel_id),
                        chat_history
                    )
                    if doppelganger_id:
                        await self.process_doppelganger_message(channel, doppelganger_id)

                await self.check_hunger_levels(channel)
            except Exception as e:
                logger.error(f"Error generating or sending response: {str(e)}", exc_info=True)
                await queue.put("It writhes, as if in agony, as the exposed gears whir faster in its skull.")
        finally:
            async with queue.processing_lock:
                queue.is_processing = False

    async def message_sender(self):
        """Background task to send messages from queues."""
        await self.wait_until_ready()
        while not self.is_closed():
            for channel_id, queue in self.message_queues.items():
                channel = self.get_channel(channel_id)
                if channel and not queue.queue.empty():
                    await queue.send_message(channel)
            await asyncio.sleep(0.1)

    async def check_hunger_levels(self, channel):
        """Check and handle hunger levels."""
        current_global_hunger = int(self.global_hunger)
        previous_global_hunger = getattr(self, '_last_checked_hunger', 0)

        logger.info(f"Checking hunger levels. Current global hunger: {self.global_hunger:.2f}")

        if current_global_hunger > previous_global_hunger:
            if previous_global_hunger == 0:
                self._last_checked_hunger = current_global_hunger
                logger.info(f"Initial hunger level set to {current_global_hunger} without announcement")
            else:
                logger.info(f"Hunger level reached {current_global_hunger}. Announcing hunger.")
                await self.announce_hunger(channel, current_global_hunger)

                if await self.should_trigger_feeding_event(current_global_hunger):
                    logger.info("Triggering feeding event.")
                    await self.trigger_feeding_event(channel)
                else:
                    logger.info("Feeding event not triggered.")

                self._last_checked_hunger = current_global_hunger

    async def announce_hunger(self, channel, hunger_level: int):
        """Announce the current hunger level."""
        hunger_messages = [
            "The coins in the glass funnel clink as they slowly drain downward.",
            "The phonograph spins faster, its needle desperate for new sounds as coins disappear into its depths.",
            "Brass gears grind loudly as more coins vanish from the funnel, lost to the creature's growing hunger.",
            "The glass funnel empties rapidly, coins cascading down into the machine's insatiable depths.",
            "The contraption shudders violently, its phonograph emitting a distorted screech as the last coins teeter at the edge of the empty funnel."
        ]
        message = hunger_messages[min(hunger_level - 1, len(hunger_messages) - 1)]
        await self.message_queues[channel.id].put(f"*{message}* `HUNGER_LEVEL: {hunger_level}`")

    async def should_trigger_feeding_event(self, hunger_level: int) -> bool:
        """Determine if a feeding event should trigger."""
        base_chance = 0.2
        chance = base_chance * hunger_level
        trigger = random.random() < chance
        logger.info(f"Feeding event chance: {chance:.2f}, Triggered: {trigger}")
        return trigger

    async def generate_creature(
        self,
        channel,
        user_id: str,
        include_img: bool = False,
    ) -> Tuple[str, str, Optional[bytes]]:
        user_data = await self.get_user_data(user_id)
        entity = await self.select_entity_for_user(user_data)

        feeding_context = {
            "entity": entity,
            "setting": self.channel_settings.get(str(channel.id), "A mysterious room"),
            "user_data": user_data,
            "global_hunger": self.global_hunger,
            "event_type": "creature_creation",
        }

        matching_statement = None
        if self.mongo_db:
            try:
                user_fears = user_data.get('fears', [])
                expanded_fears = expand_fears(user_fears)

                statements = await self.mongo_db.db.statements.find(
                    {"fears": {"$in": expanded_fears}}
                ).to_list(length=None)

                if statements:
                    scored_matches = []
                    for statement in statements:
                        statement_fears = statement.get('fears', [])
                        exact_matches = len(
                            set(expanded_fears).intersection(set(statement_fears))
                        )
                        partial_matches = 0
                        for user_fear in expanded_fears:
                            for statement_fear in statement_fears:
                                if user_fear == statement_fear:
                                    continue
                                if user_fear in statement_fear or statement_fear in user_fear:
                                    partial_matches += 1
                        score = (exact_matches * 2) + partial_matches
                        scored_matches.append((statement, score))

                    scored_matches.sort(key=lambda x: x[1], reverse=True)
                    max_score = scored_matches[0][1] if scored_matches else 0
                    best_matches = [item[0] for item in scored_matches if item[1] == max_score]

                    if best_matches:
                        matching_statement = random.choice(best_matches)
                        feeding_context["magnus_statement"] = matching_statement.get('statement', '')
                        feeding_context["statement_of"] = matching_statement.get('statement_of', 'Unknown')

                should_use_ligotti = False
                if 'echolalia' in user_fears or self.global_hunger >= 4.0:
                    should_use_ligotti = True

                if should_use_ligotti:
                    ligotti_paragraphs = await self.mongo_db.db["ligotti_paragraphs"].find(
                        {"fear_entities": {"$in": expanded_fears}}
                    ).limit(3).to_list(length=3)

                    if len(ligotti_paragraphs) < 2:
                        random_paragraphs = await self.mongo_db.db["ligotti_paragraphs"].aggregate([
                            {"$sample": {"size": 2 - len(ligotti_paragraphs)}}
                        ]).to_list(length=2)
                        ligotti_paragraphs.extend(random_paragraphs)

                    if ligotti_paragraphs:
                        ligotti_references = "\n\n".join(
                            paragraph.get('content', '') for paragraph in ligotti_paragraphs
                        )
                        feeding_context["ligotti_references"] = ligotti_references

            except Exception as e:
                logger.error(f"Error enriching creature context: {str(e)}", exc_info=True)

        creature_desc = await self.llm_client.generate_event_response(feeding_context)

        img_bytes: Optional[bytes] = None
        if include_img and getattr(self, "img_client", None) is not None:
            try:
                imgs = await self.img_client.generate_txt2img(creature_desc)
                if imgs:
                    img_bytes = imgs[0]
            except Exception as e:
                logger.error(f"Error generating creature img: {str(e)}", exc_info=True)

        return entity, creature_desc, img_bytes

    async def trigger_feeding_event(self, channel, target_user_id: str = None):
        """
        Trigger a feeding event in the specified channel.
        Args:
            channel: The Discord channel where the event occurs
            target_user_id: Optional specific user ID to target. If None, selects randomly.
        """
        if target_user_id is None:
            target_user = await self.select_target_user()
        else:
            target_user = target_user_id

        if target_user:
            if target_user in self.pending_creatures:
                entity, creature_desc = self.pending_creatures[target_user]
            else:
                entity, creature_desc = await self.generate_creature(channel, target_user)

            success, _ = await self.attempt_feeding(channel, target_user, entity, creature_desc)

            if success:
                await self.consume_user(channel, target_user, entity, creature_desc)
            else:
                user_data = await self.get_user_data(target_user)
                feeding_context = {
                    "entity": entity,
                    "entity_data": self.llm_client.get_entity_data(entity),
                    "setting": self.channel_settings.get(str(channel.id), "A mysterious room"),
                    "user_data": user_data,
                    "global_hunger": self.global_hunger,
                    "event_type": "feeding_fail",
                    "creature_desc": creature_desc
                }
                fail_desc = await self.llm_client.generate_event_response(feeding_context)
                await self.message_queues[channel.id].put(f"*{fail_desc}*")

            if target_user in self.pending_creatures:
                del self.pending_creatures[target_user]
        else:
            logger.warning("No target user found for feeding event.")
            await self.message_queues[channel.id].put("*The hunger remains unsatisfied, finding no suitable prey.*")

    async def select_target_user(self) -> Optional[str]:
        """Select a user to target for feeding."""
        users = await self.mongo_db.get_users()
        valid_users = []

        bot_id = str(self.user.id)

        for user in users:
            if not user.get('consumed', False) and user['user_id'] != bot_id:
                valid_users.append(user)

        if not valid_users:
            return None

        target = max(valid_users, key=lambda x: x.get('hunger', 0.0))
        logger.info(f"Selected target user: {target['user_id']}")
        return target['user_id']

    async def calculate_emphasized_fears(self, user_data: dict) -> Tuple[str, list]:
        """
        Calculate which fears to emphasize based on primary and adjacent entities.

        Args:
            user_data: The user's data dictionary containing their fears

        Returns:
            Tuple containing (primary entity name, list of emphasized fears)
        """
        user_fears = set(fear.lower() for fear in user_data.get('fears', []))

        if not user_fears:
            return "The Stranger", []

        entity_matches = {}
        fear_to_entities = {}

        for entity_name, entity_data in self.valid_fears.items():
            if 'fears' not in entity_data:
                continue

            entity_fears = set(fear.lower() for fear in entity_data.get('fears', []))
            matches = user_fears.intersection(entity_fears)

            if matches:
                entity_matches[entity_name] = len(matches)

                for fear in matches:
                    if fear not in fear_to_entities:
                        fear_to_entities[fear] = []
                    fear_to_entities[fear].append(entity_name)

        if not entity_matches:
            return "The Stranger", []

        primary_entity = max(entity_matches.items(), key=lambda x: x[1])[0]

        max_match_count = entity_matches[primary_entity]
        tied_entities = [entity for entity, count in entity_matches.items() if count == max_match_count]

        if len(tied_entities) > 1:
            max_specific_fears = 0
            for entity in tied_entities:
                num_fears = len(self.valid_fears[entity].get('fears', []))
                if num_fears > max_specific_fears:
                    max_specific_fears = num_fears
                    primary_entity = entity

        adjacent_entities = set(self.valid_fears[primary_entity].get('adjacent', []))

        primary_entity_fears = set(fear.lower() for fear in self.valid_fears[primary_entity].get('fears', []))
        emphasized_fears = []

        for fear in user_fears:
            entities_with_fear = fear_to_entities.get(fear, [])

            if fear in primary_entity_fears:
                emphasized_fears.append(fear)
                continue

            for entity in entities_with_fear:
                if entity in adjacent_entities:
                    emphasized_fears.append(fear)
                    break

        logger.info(f"Primary entity for fears: {primary_entity}, Emphasized fears: {emphasized_fears}")
        return primary_entity, emphasized_fears

    async def select_entity_for_user(self, user_data: dict) -> str:
        """
        Select an appropriate entity based on user's fears.

        Args:
            user_data: The user's data dictionary containing their fears

        Returns:
            The name of the selected entity
        """

        primary_entity, emphasized_fears = await self.calculate_emphasized_fears(user_data)
        user_fears = user_data.get('fears', [])

        if 'echolalia' in user_fears:
            expanded_fears = expand_fears(user_fears)

            for fear in expanded_fears:
                if fear not in emphasized_fears and fear not in user_fears:
                    emphasized_fears.append(fear)

            logger.info(f"Enhanced emphasized fears with echolalia-related fears: {emphasized_fears}")

        user_data['emphasized_fears'] = emphasized_fears
        logger.info(f"Selected entity {primary_entity} with emphasized fears: {emphasized_fears}")
        return primary_entity

    async def attempt_feeding(self, channel, target_user: str, entity: str, creature_desc: str) -> Tuple[bool, str]:
        """
        Attempt to feed on a target user.

        Args:
            channel: The Discord channel where the feeding occurs
            target_user: The ID of the target user
            entity: The name of the entity attempting to feed
            creature_desc: The description of the creature attempting to feed

        Returns:
            Tuple of (success boolean, message)
        """
        user_data = await self.get_user_data(target_user)
        if not user_data:
            return False, "The target user could not be found."

        global_hunger = self.global_hunger
        personal_hunger = user_data.get('hunger', 0.0)
        base_chance = 0.3
        success_chance = min(base_chance + (global_hunger + personal_hunger) * 0.1, 0.9)
        if random.random() < success_chance:
            return True, "Feeding succeeded. The target has been consumed."
        else:
            entity_data = await self.llm_client.get_entity_data_async(entity)
            failure_context = {
                "entity": entity,
                "entity_data": entity_data,
                "setting": self.channel_settings.get(str(channel.id), "A mysterious room"),
                "user_data": user_data,
                "global_hunger": global_hunger,
                "event_type": "feeding_fail",
                "creature_desc": creature_desc
            }
            queue = self.message_queues[channel.id]
            failure_response = await queue.execute_api_task(self.llm_client.generate_event_response, failure_context)
            return False, failure_response

    async def consume_user(self, channel, target_id: str, entity: str, creature_desc: str) -> None:
        """
        Consume a user after a successful feeding attempt.

        Args:
            channel: The Discord channel where the consumption occurs
            target_id: The ID of the user being consumed
            entity: The name of the entity doing the consuming
            creature_desc: The description of the creature that was used in the attempt
        """
        queue = self.message_queues[channel.id]
        target_data = await self.get_user_data(target_id)
        if not target_data:
            await queue.put("The ritual faltered as the target could not be found.")
            return

        chat_history = await self.langgraph_handler.get_chat_history(str(channel.id), 50)

        feeding_context = {
            "entity": entity,
            "setting": self.channel_settings.get(str(channel.id), "A mysterious room"),
            "user_data": target_data,
            "global_hunger": self.global_hunger,
            "event_type": "feeding_success",
            "creature_desc": creature_desc,
        }

        success_desc = await queue.execute_api_task(
            self.llm_client.generate_event_response,
            feeding_context,
            chat_history,
        )

        is_admin = self.is_admin(target_id)

        if not is_admin:
            target_data["consumed"] = True

        target_data["hunger"] = 0.0
        await self.save_user_data(target_id, target_data)

        self.global_hunger = max(0.0, self.global_hunger - 1.0)

        await queue.put(f"*{success_desc}*")

        if not is_admin:
            try:
                await asyncio.create_task(
                    self.schedule_doppelganger_creation(
                        channel,
                        target_id,
                        target_data,
                        entity,
                    )
                )
                logger.info(
                    f"Scheduled automatic doppelganger creation for user {target_id} "
                    f"in channel {channel.id} after successful consumption"
                )
            except Exception as e:
                logger.error(
                    f"Error scheduling doppelganger creation for {target_id}: {str(e)}",
                    exc_info=True,
                )

    async def regurgitate_user(self, channel, user_id: str):
        """
        Regurgitate a previously consumed user, restoring them to the narrative.

        Args:
            channel: The Discord channel where the regurgitation occurs
            user_id: The user ID to regurgitate
        """
        user_data = await self.get_user_data(user_id)
        if not user_data:
            await self.message_queues[channel.id].put("The ritual faltered as the user could not be found.")
            return

        entity = await self.select_entity_for_user(user_data)

        feeding_context = {
            "entity": entity,
            "setting": self.channel_settings.get(str(channel.id), "A mysterious room"),
            "user_data": user_data,
            "global_hunger": self.global_hunger,
            "event_type": "regurgitation"
        }

        queue = self.message_queues[channel.id]
        regurgitate_desc = await queue.execute_api_task(
            self.llm_client.generate_event_response,
            feeding_context
        )
        await queue.put(f"*{regurgitate_desc}*")

        user_data['consumed'] = False
        await self.save_user_data(user_id, user_data)

        username = user_data['names'][0] if user_data['names'] else user_data['aliases'][-1]
        logger.info(f"User {username} (ID: {user_id}) has been regurgitated")

    async def activate_initial_channels(self):
        """Activate channels from config.active_channels (and optional initial_channels by name)."""
        logger.info("Activating active channels")
        activated_channels = []

        target_ids = set(self.active_channels)

        for guild in self.guilds:
            for channel in guild.text_channels:
                if channel.id in target_ids or channel.name in self.initial_channel_names:
                    self.active_channels.add(channel.id)
                    self.config.add_active_channel(channel.id)

                    if not self.config.get_channel_setting(str(channel.id)):
                        self.config.set_channel_setting(
                            str(channel.id),
                            "A mysterious, dimly lit room"
                        )

                    activated_channels.append(f"{guild.name}: #{channel.name}")
                    logger.info(f"Activated channel: #{channel.name} in {guild.name}")

                    if self.send_startup_message:
                        try:
                            await self.message_queues[channel.id].put(self.config.startup_message)
                            logger.info(
                                f"Sent startup message to activated channel: #{channel.name}"
                            )
                        except Exception as e:
                            logger.error(
                                f"Error sending startup message to {channel.name}: {e}"
                            )

        if activated_channels:
            logger.info("Successfully activated channels:\n" + "\n".join(activated_channels))
        else:
            logger.warning("No active channels found on startup.")

        # Warn if someone configured initial_channels badly (optional)
        not_found = set(self.initial_channel_names) - {c.split('#')[-1] for c in activated_channels}
        for channel in not_found:
            logger.warning(f"Initial channel '#{channel}' not found in any guild.")

        self.channel_settings = self.config.channel_settings

    async def schedule_doppelganger_creation(self, channel, user_id: str, user_data: dict, entity: str):
        """
        Schedule the creation and reveal of a doppelganger after a delay.
        """
        try:
            import random
            delay = random.randint(900, 1800)
            logger.info(f"Scheduling doppelganger for {user_id} in {delay} seconds")

            await asyncio.sleep(delay)

            queue = self.message_queues[channel.id]

            async def create_doppelganger_task():
                try:
                    current_user_data = await self.get_user_data(user_id)
                    if not current_user_data:
                        current_user_data = user_data

                    summary = await queue.execute_api_task(
                        self.langgraph_handler.summarize_user,
                        self.llm_client,
                        user_id,
                        current_user_data
                    )

                    doppelganger_profile = await queue.execute_api_task(
                        self.langgraph_handler.create_doppelganger,
                        self.llm_client,
                        user_id,
                        current_user_data,
                        summary
                    )

                    reveal_context = {
                        "entity": entity,
                        "setting": self.channel_settings.get(str(channel.id), "A mysterious room"),
                        "user_data": current_user_data,
                        "global_hunger": self.global_hunger,
                        "event_type": "doppelganger_reveal",
                        "user_id": user_id
                    }

                    reveal_desc = await queue.execute_api_task(
                        self.llm_client.generate_event_response,
                        reveal_context
                    )

                    return f"*{reveal_desc}*"
                except Exception as e:
                    logger.error(f"Error in doppelganger creation task: {str(e)}", exc_info=True)
                    return "It writhes, as if in agony, as the exposed gears whir faster in its skull."

            await queue.put(create_doppelganger_task)
            logger.info(f"Doppelganger creation task queued for {user_id}")

        except Exception as e:
            logger.error(f"Error scheduling doppelganger creation: {str(e)}", exc_info=True)

    async def process_doppelganger_message(self, channel, doppelganger_id: str):
        """
        Process and send a message from a doppelganger.
        Always incorporates Ligotti content.

        Args:
            channel: The Discord channel to send the message to
            doppelganger_id: The user ID of the doppelganger
        """
        queue = self.message_queues[channel.id]

        async def doppelganger_task():
            try:
                chat_history = await queue.execute_api_task(
                    self.langgraph_handler.get_chat_history,
                    str(channel.id),
                    10
                )

                recent_context = ""
                for msg in chat_history:
                    username = msg.get("username", "Unknown")
                    message = msg.get("message", "")
                    recent_context += f"{username}: {message}\n"

                doppelganger = self.langgraph_handler.doppelgangers[doppelganger_id]
                original_user_data = doppelganger["original_user_data"]

                doppelganger_context = {
                    "user_id": doppelganger_id,
                    "user_data": original_user_data,
                    "global_hunger": self.global_hunger,
                    "recent_context": recent_context,
                    "channel_id": str(channel.id)
                }

                doppelganger_message = await queue.execute_api_task(
                    self.langgraph_handler.generate_doppelganger_message,
                    self.llm_client,
                    doppelganger_context
                )

                if doppelganger_message:
                    original_name = original_user_data.get('names', ['Unknown'])[0]
                    return f"{original_name}: {doppelganger_message}"
                return None
            except Exception as e:
                logger.error(f"Error processing doppelganger message: {str(e)}", exc_info=True)
                return None

        await queue.put(doppelganger_task)

    async def list_all_channels(self):
        """List all available channels for logging."""
        logger.info("Listing all available channels:")
        for guild in self.guilds:
            logger.info(f"Channels in {guild.name}:")
            for channel in guild.text_channels:
                logger.info(f"  - #{channel.name} (ID: {channel.id})")

    async def close(self) -> None:
        self.save_config()

        if self.send_shutdown_message:
            shutdown_message = self.config.shutdown_message
            shutdown_tasks = []
            for channel_id in self.active_channels:
                channel = self.get_channel(channel_id)
                if channel is not None:
                    shutdown_tasks.append(channel.send(shutdown_message))
            if shutdown_tasks:
                try:
                    await asyncio.wait_for(asyncio.gather(*shutdown_tasks), timeout=5.0)
                except asyncio.TimeoutError:
                    logger.warning("Timeout waiting for shutdown messages to be sent")
        else:
            logger.info("send_shut_down_message is False; skipping shutdown announcement.")

        users = await self.mongo_db.get_users()
        for user in users:
            if user.get('forget_on_shutdown', False):
                await self.mongo_db.delete_user(user['user_id'])
                logger.info(f"Forgetting user {user['user_id']} on shutdown")

        await self.llm_client.cleanup()
        if getattr(self, "image_client", None) is not None:
            await self.img_client.close()
        await super().close()
