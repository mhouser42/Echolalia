import logging
import asyncio
import json
import os
from dotenv import load_dotenv

from echolalia.bot import NarratorBot
from echolalia.utils.config import Config


def load_token(key: str) -> str:
    value = os.getenv(key)
    if not value:
        raise ValueError(f"Missing required environment variable: {key}")
    return value


async def main():
    logger = logging.getLogger("Main")
    logger.info("Starting the config application...")

    try:
        config = Config.get_config()

        discord_token = load_token('DISCORD')

        logger.info(f"Initial channels to activate: {', '.join(config.initial_channels)}")
        logger.info("Creating config instance...")
        bot = NarratorBot(config, discord_token)

        logger.info("Starting config...")
        async with bot:
            await bot.start(discord_token)

    except Exception as e:
        logger.error(f"An error occurred: {str(e)}", exc_info=True)
        raise


if __name__ == '__main__':
    load_dotenv()

    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S'
    )

    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logging.getLogger("Main").info("Bot shutdown requested by user.")
    except Exception as e:
        logging.getLogger("Main").error(f"Fatal error: {str(e)}", exc_info=True)