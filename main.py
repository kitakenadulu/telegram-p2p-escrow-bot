"""Main application entry point."""

import asyncio
import logging
import sys
from telegram.ext import Application, CommandHandler, CallbackQueryHandler, MessageHandler, filters

from utils.env import validate_config, Config
from utils.logging import log_error
from data.migrate import init_database
from handlers.customer import get_customer_handlers
from handlers.admin import get_admin_handlers
from handlers.channel import get_channel_handlers
from handlers.proofs import get_proof_handlers

# Fix for Python 3.13 asyncio issues
if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

# Setup logging
logger = logging.getLogger(__name__)

async def error_handler(update, context):
    """Global error handler."""
    logger.error(f"Exception while handling an update: {context.error}")
    
    # Log the error
    log_error(context.error, context="update_handler", user_id=update.effective_user.id if update and update.effective_user else None)

async def main():
    """Main application function."""
    # Validate configuration
    validate_config()
    
    # Initialize database
    init_database()
    
    # Build application
    application = Application.builder().token(Config.BOT_TOKEN).build()
    
    # Add global error handler
    application.add_error_handler(error_handler)
    
    # Add handlers
    application.add_handlers(get_customer_handlers())
    application.add_handlers(get_admin_handlers())
    application.add_handlers(get_channel_handlers())
    application.add_handlers(get_proof_handlers())
    
    # Start the bot
    logger.info("🤖 Escrow Bot starting...")
    logger.info("📱 Send /start to your bot to begin")
    logger.info("✅ Bot is ready to receive messages!")
    
    # Start transaction monitoring service in background
    try:
        from core.monitor import transaction_monitor
        asyncio.create_task(transaction_monitor.start_monitoring())
        logger.info("Transaction monitoring service started")
    except Exception as e:
        logger.warning(f"Could not start transaction monitoring: {e}")
    
    # Start the bot using alternative approach for Python 3.13
    logger.info("Starting bot...")
    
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
