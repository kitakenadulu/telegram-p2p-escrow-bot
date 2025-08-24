"""Simple test bot to verify basic functionality."""

import asyncio
import logging
import sys
from telegram.ext import Application, CommandHandler

from utils.env import validate_config, Config

# Fix for Python 3.13 asyncio issues
if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

# Setup logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

async def start_command(update, context):
    """Handle /start command."""
    await update.message.reply_text("🤖 Bot is working! Hello from the escrow bot.")

async def main():
    """Main application function."""
    # Validate configuration
    validate_config()
    
    # Build application
    application = Application.builder().token(Config.BOT_TOKEN).build()
    
    # Add simple handler
    application.add_handler(CommandHandler("start", start_command))
    
    # Start the bot
    logger.info("Starting test bot...")
    await application.run_polling()

if __name__ == "__main__":
    asyncio.run(main())
