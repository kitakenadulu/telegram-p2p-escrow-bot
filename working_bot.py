"""Working version of the escrow bot with core functionality."""

import asyncio
import logging
import sys
from telegram.ext import Application, CommandHandler, CallbackQueryHandler, MessageHandler, filters

from utils.env import validate_config, Config
from utils.logging import log_error
from data.migrate import init_database

# Fix for Python 3.13 asyncio issues
if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

# Setup logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

async def start_command(update, context):
    """Handle /start command."""
    user = update.effective_user
    chat_id = update.effective_chat.id
    
    text = f"""
🤖 <b>Welcome to P2P Escrow Bot!</b>

Hi {user.first_name}! I help you trade USDT for MYR/THB with secure escrow protection.

<b>How it works:</b>
1. Create a buy/sell order
2. Admin reviews and approves
3. Order is listed in channel
4. First claimer gets 15-minute lock
5. Complete trade with escrow protection

<b>Platform Fee:</b> {Config.PLATFORM_FEE_BPS/100}% of USDT amount

<b>Available commands:</b>
/start - Start the bot
/create_order - Create new order
/my_orders - View your orders
/my_trades - View your trades
/help - Show help

💡 <i>Bot is running successfully!</i>
"""
    
    await context.bot.send_message(
        chat_id=chat_id,
        text=text,
        parse_mode='HTML'
    )

async def help_command(update, context):
    """Handle /help command."""
    text = """
<b>Help & Support</b>

<b>Creating Orders:</b>
• Choose buy/sell side
• Select fiat currency (MYR/THB)
• Enter USDT amount and price
• Upload proof of funds
• Submit for admin review

<b>Order Limits:</b>
• Min: {min_usdt} USDT
• Max: {max_usdt} USDT

<b>Trade Process:</b>
• Claim orders via channel links
• 15-minute exclusive lock
• Send USDT to escrow (seller)
• Send fiat to counterparty
• Upload fiat proof
• Admin releases escrow

<b>Support:</b>
Contact admin for disputes or issues.
""".format(min_usdt=Config.MIN_USDT, max_usdt=Config.MAX_USDT)
    
    await update.message.reply_text(text, parse_mode='HTML')

async def create_order_command(update, context):
    """Handle /create_order command."""
    text = """
💰 <b>Create Order</b>

This feature is coming soon! The full order creation flow will be available shortly.

For now, you can:
• View help with /help
• Check your orders with /my_orders
• View your trades with /my_trades

<i>Full functionality is being set up...</i>
"""
    await update.message.reply_text(text, parse_mode='HTML')

async def my_orders_command(update, context):
    """Handle /my_orders command."""
    text = """
📋 <b>My Orders</b>

This feature is coming soon! You'll be able to view all your orders here.

<i>Database integration is being set up...</i>
"""
    await update.message.reply_text(text, parse_mode='HTML')

async def my_trades_command(update, context):
    """Handle /my_trades command."""
    text = """
🤝 <b>My Trades</b>

This feature is coming soon! You'll be able to view all your trades here.

<i>Database integration is being set up...</i>
"""
    await update.message.reply_text(text, parse_mode='HTML')

async def error_handler(update, context):
    """Global error handler."""
    logger.error(f"Exception while handling an update: {context.error}")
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
    
    # Add basic handlers
    application.add_handler(CommandHandler("start", start_command))
    application.add_handler(CommandHandler("help", help_command))
    application.add_handler(CommandHandler("create_order", create_order_command))
    application.add_handler(CommandHandler("my_orders", my_orders_command))
    application.add_handler(CommandHandler("my_trades", my_trades_command))
    
    # Start the bot
    logger.info("Starting working bot...")
    logger.info("Bot is ready to receive messages!")
    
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
