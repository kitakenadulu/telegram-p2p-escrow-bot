"""Simple bot using alternative approach for Python 3.13 compatibility."""

import asyncio
import logging
import sys
from telegram import Bot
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
    
    # Start the bot using a different approach
    logger.info("Starting simple bot...")
    
    # Initialize the application
    await application.initialize()
    
    # Start the updater
    await application.updater.start_polling()
    
    try:
        # Keep the bot running
        while True:
            await asyncio.sleep(1)
    except KeyboardInterrupt:
        logger.info("Stopping bot...")
        await application.updater.stop()
        await application.shutdown()

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nBot stopped by user.")
    except Exception as e:
        print(f"Error: {e}")
