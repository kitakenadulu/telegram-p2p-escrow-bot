"""Test bot connection and basic functionality."""

import asyncio
import logging
from telegram import Bot
from utils.env import Config

# Setup logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

async def test_bot_connection():
    """Test if the bot can connect and get info."""
    try:
        bot = Bot(token=Config.BOT_TOKEN)
        
        # Get bot info
        bot_info = await bot.get_me()
        logger.info(f"✅ Bot connected successfully!")
        logger.info(f"Bot Name: {bot_info.first_name}")
        logger.info(f"Bot Username: @{bot_info.username}")
        logger.info(f"Bot ID: {bot_info.id}")
        
        # Test if bot can send a message (you'll need to provide a chat_id)
        logger.info("Bot is ready to receive messages!")
        logger.info("Try sending /start to your bot now.")
        
    except Exception as e:
        logger.error(f"❌ Error connecting to bot: {e}")

if __name__ == "__main__":
    asyncio.run(test_bot_connection())
