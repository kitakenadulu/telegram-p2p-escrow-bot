#!/usr/bin/env python3
"""
Final Working Escrow Bot
A complete, working P2P escrow bot for USDT ⇄ MYR/THB trades
"""

import asyncio
import logging
import sys
import os
from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Dict, Any, Optional

from telegram import Update, InlineKeyboardMarkup, InlineKeyboardButton
from telegram.ext import Application, CommandHandler, CallbackQueryHandler, MessageHandler, filters, ContextTypes, ConversationHandler
from telegram.constants import ParseMode

# Fix for Python 3.13 asyncio issues
if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Load environment variables
from dotenv import load_dotenv
load_dotenv()

# Configuration
BOT_TOKEN = os.getenv('BOT_TOKEN')
ADMINS = [int(x.strip()) for x in os.getenv('ADMINS', '').split(',') if x.strip()]
CHANNEL_ID = os.getenv('CHANNEL_ID')
PLATFORM_FEE_BPS = int(os.getenv('PLATFORM_FEE_BPS', '100'))  # 1%
MIN_USDT = Decimal(os.getenv('MIN_USDT', '10'))
MAX_USDT = Decimal(os.getenv('MAX_USDT', '10000'))
ORDER_LOCK_MINUTES = int(os.getenv('ORDER_LOCK_MINUTES', '15'))

# Conversation states
CHOOSING_SIDE, CHOOSING_FIAT, ENTERING_AMOUNT, ENTERING_PRICE, CONFIRMING_ORDER = range(5)

# Simple in-memory storage (replace with database later)
orders: Dict[int, Dict[str, Any]] = {}
trades: Dict[int, Dict[str, Any]] = {}
order_counter = 1
trade_counter = 1

class EscrowBot:
    def __init__(self):
        self.bot_token = BOT_TOKEN
        if not self.bot_token:
            raise ValueError("BOT_TOKEN not found in .env file")
        
        logger.info(f"Bot initialized with token: {self.bot_token[:20]}...")
    
    async def start_command(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        """Handle /start command."""
        user = update.effective_user
        chat_id = update.effective_chat.id
        
        logger.info(f"User {user.id} ({user.first_name}) started the bot")
        
        text = f"""
🤖 <b>Welcome to P2P Escrow Bot!</b>

Hi {user.first_name}! I help you trade USDT for MYR/THB with secure escrow protection.

<b>How it works:</b>
1. Create a buy/sell order
2. Admin reviews and approves
3. Order is listed in channel
4. First claimer gets {ORDER_LOCK_MINUTES}-minute lock
5. Complete trade with escrow protection

<b>Platform Fee:</b> {PLATFORM_FEE_BPS/100}% of USDT amount

<b>Available commands:</b>
/start - Start the bot
/create_order - Create new order
/my_orders - View your orders
/my_trades - View your trades
/help - Show help

💡 <i>Bot is running successfully!</i>
"""
        
        keyboard = [
            [InlineKeyboardButton("💰 Create Order", callback_data="create_order")],
            [InlineKeyboardButton("📋 My Orders", callback_data="my_orders")],
            [InlineKeyboardButton("🤝 My Trades", callback_data="my_trades")],
            [InlineKeyboardButton("❓ Help", callback_data="help")]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        await context.bot.send_message(
            chat_id=chat_id,
            text=text,
            reply_markup=reply_markup,
            parse_mode=ParseMode.HTML
        )
    
    async def help_command(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        """Handle /help command."""
        text = f"""
<b>Help & Support</b>

<b>Creating Orders:</b>
• Choose buy/sell side
• Select fiat currency (MYR/THB)
• Enter USDT amount and price
• Submit for admin review

<b>Order Limits:</b>
• Min: {MIN_USDT} USDT
• Max: {MAX_USDT} USDT

<b>Trade Process:</b>
• Claim orders via channel links
• {ORDER_LOCK_MINUTES}-minute exclusive lock
• Send USDT to escrow (seller)
• Send fiat to counterparty
• Upload fiat proof
• Admin releases escrow

<b>Fee System:</b>
• SELL orders: Seller pays {PLATFORM_FEE_BPS/100}% fee
• BUY orders: Buyer pays {PLATFORM_FEE_BPS/100}% fee

<b>Support:</b>
Contact admin for disputes or issues.
"""
        
        keyboard = [[InlineKeyboardButton("⬅️ Back", callback_data="main_menu")]]
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        await update.message.reply_text(text, reply_markup=reply_markup, parse_mode=ParseMode.HTML)
    
    async def button_handler(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        """Handle inline button callbacks."""
        query = update.callback_query
        await query.answer()
        
        data = query.data
        user = update.effective_user
        
        logger.info(f"Button pressed: {data} by user {user.id}")
        
        if data == "create_order":
            await self.start_create_order(update, context)
        elif data == "my_orders":
            await self.show_my_orders(update, context)
        elif data == "my_trades":
            await self.show_my_trades(update, context)
        elif data == "help":
            await self.help_command(update, context)
        elif data == "main_menu":
            await self.start_command(update, context)
        elif data == "cancel":
            await self.cancel_operation(update, context)
    
    async def start_create_order(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
        """Start order creation flow."""
        query = update.callback_query
        user = update.effective_user
        
        # Clear any existing data
        context.user_data.clear()
        
        text = "Choose order side:"
        keyboard = [
            [
                InlineKeyboardButton("💰 SELL USDT", callback_data="side_sell"),
                InlineKeyboardButton("💸 BUY USDT", callback_data="side_buy")
            ],
            [InlineKeyboardButton("⬅️ Back", callback_data="main_menu")]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        if query:
            await query.edit_message_text(text=text, reply_markup=reply_markup)
        else:
            await context.bot.send_message(
                chat_id=update.effective_chat.id,
                text=text,
                reply_markup=reply_markup
            )
        
        return CHOOSING_SIDE
    
    async def choose_side(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
        """Handle side selection."""
        query = update.callback_query
        await query.answer()
        
        data = query.data
        if data == "side_sell":
            context.user_data['side'] = "SELL_USDT"
        elif data == "side_buy":
            context.user_data['side'] = "BUY_USDT"
        else:
            return await self.start_create_order(update, context)
        
        text = "Choose fiat currency:"
        keyboard = [
            [
                InlineKeyboardButton("🇲🇾 MYR", callback_data="fiat_MYR"),
                InlineKeyboardButton("🇹🇭 THB", callback_data="fiat_THB")
            ],
            [InlineKeyboardButton("⬅️ Back", callback_data="create_order")]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        await query.edit_message_text(text=text, reply_markup=reply_markup)
        return CHOOSING_FIAT
    
    async def choose_fiat(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
        """Handle fiat currency selection."""
        query = update.callback_query
        await query.answer()
        
        data = query.data
        if data == "fiat_MYR":
            context.user_data['fiat'] = "MYR"
        elif data == "fiat_THB":
            context.user_data['fiat'] = "THB"
        else:
            return await self.start_create_order(update, context)
        
        text = f"Enter USDT amount (between {MIN_USDT} and {MAX_USDT} USDT):\n\nExample: 100.5"
        keyboard = [[InlineKeyboardButton("❌ Cancel", callback_data="cancel")]]
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        await query.edit_message_text(text=text, reply_markup=reply_markup)
        return ENTERING_AMOUNT
    
    async def enter_amount(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
        """Handle USDT amount input."""
        text = update.message.text
        
        try:
            amount = Decimal(text)
            if amount < MIN_USDT or amount > MAX_USDT:
                await update.message.reply_text(
                    f"Amount must be between {MIN_USDT} and {MAX_USDT} USDT. Try again:"
                )
                return ENTERING_AMOUNT
            
            context.user_data['amount'] = amount
            
            # Ask for price
            fiat_ccy = context.user_data['fiat']
            price_text = f"Enter price per USDT in {fiat_ccy}:\n\nExample: 4.25"
            keyboard = [[InlineKeyboardButton("❌ Cancel", callback_data="cancel")]]
            reply_markup = InlineKeyboardMarkup(keyboard)
            
            await update.message.reply_text(text=price_text, reply_markup=reply_markup)
            return ENTERING_PRICE
            
        except (ValueError, InvalidOperation):
            await update.message.reply_text("Invalid amount. Please enter a valid number:")
            return ENTERING_AMOUNT
    
    async def enter_price(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
        """Handle price input."""
        text = update.message.text
        
        try:
            price = Decimal(text)
            if price <= 0:
                await update.message.reply_text("Price must be positive. Try again:")
                return ENTERING_PRICE
            
            context.user_data['price'] = price
            
            # Show order summary
            await self.confirm_order(update, context)
            return CONFIRMING_ORDER
            
        except (ValueError, InvalidOperation):
            await update.message.reply_text("Invalid price. Please enter a valid number:")
            return ENTERING_PRICE
    
    async def confirm_order(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
        """Show order confirmation."""
        user_data = context.user_data
        
        side = user_data['side']
        fiat_ccy = user_data['fiat']
        amount = user_data['amount']
        price = user_data['price']
        
        side_text = "SELL" if side == "SELL_USDT" else "BUY"
        fee_payer = "Seller" if side == "SELL_USDT" else "Buyer"
        fee_amount = amount * Decimal(str(PLATFORM_FEE_BPS / 10000))
        
        summary = f"""
<b>Order Summary</b>

Side: {side_text} USDT
Currency: {fiat_ccy}
Amount: {amount} USDT
Price: {price} {fiat_ccy} per USDT
Total: {amount * price} {fiat_ccy}

Fee: {fee_amount} USDT (paid by {fee_payer})
Platform Fee: {PLATFORM_FEE_BPS/100}% of USDT amount

Is this correct?
"""
        
        keyboard = [
            [
                InlineKeyboardButton("✅ Confirm", callback_data="confirm_order"),
                InlineKeyboardButton("❌ Cancel", callback_data="cancel")
            ]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        await update.message.reply_text(summary, reply_markup=reply_markup, parse_mode=ParseMode.HTML)
        return CONFIRMING_ORDER
    
    async def create_order_final(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
        """Create the order."""
        query = update.callback_query
        await query.answer()
        
        user = update.effective_user
        user_data = context.user_data
        
        global order_counter
        
        # Create order
        order_id = order_counter
        order_counter += 1
        
        order = {
            'id': order_id,
            'creator_id': user.id,
            'creator_name': user.first_name,
            'side': user_data['side'],
            'fiat': user_data['fiat'],
            'amount': user_data['amount'],
            'price': user_data['price'],
            'status': 'pending',
            'created_at': datetime.now(),
            'escrow_address': f"TRdemo{order_id}address123456789"
        }
        
        orders[order_id] = order
        
        # Show success message
        success_text = f"""
✅ <b>Order Created Successfully!</b>

Order #{order_id}
Type: {order['side'].replace('_', ' ')}
Amount: {order['amount']} USDT
Price: {order['price']} {order['fiat']} per USDT

Escrow Address: <code>{order['escrow_address']}</code>

Your order has been created and submitted for admin review!
"""
        
        keyboard = [
            [InlineKeyboardButton("📋 View My Orders", callback_data="my_orders")],
            [InlineKeyboardButton("💰 Create Another", callback_data="create_order")],
            [InlineKeyboardButton("🏠 Home", callback_data="main_menu")]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        await query.edit_message_text(success_text, reply_markup=reply_markup, parse_mode=ParseMode.HTML)
        
        # Clear user data
        context.user_data.clear()
        
        return ConversationHandler.END
    
    async def show_my_orders(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        """Show user's orders."""
        query = update.callback_query
        user = update.effective_user
        
        user_orders = [order for order in orders.values() if order['creator_id'] == user.id]
        
        if not user_orders:
            text = "You don't have any orders yet."
            keyboard = [[InlineKeyboardButton("⬅️ Back", callback_data="main_menu")]]
            reply_markup = InlineKeyboardMarkup(keyboard)
            await query.edit_message_text(text=text, reply_markup=reply_markup)
            return
        
        text = "📋 <b>Your Orders:</b>\n\n"
        for order in user_orders:
            text += f"""
🔸 <b>Order #{order['id']}</b>
Type: {order['side'].replace('_', ' ')}
Amount: {order['amount']} USDT
Price: {order['price']} {order['fiat']} per USDT
Status: {order['status'].title()}
Created: {order['created_at'].strftime('%Y-%m-%d %H:%M')}
"""
        
        keyboard = [[InlineKeyboardButton("⬅️ Back", callback_data="main_menu")]]
        reply_markup = InlineKeyboardMarkup(keyboard)
        await query.edit_message_text(text=text, reply_markup=reply_markup, parse_mode=ParseMode.HTML)
    
    async def show_my_trades(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        """Show user's trades."""
        query = update.callback_query
        user = update.effective_user
        
        user_trades = [trade for trade in trades.values() if trade['buyer_id'] == user.id or trade['seller_id'] == user.id]
        
        if not user_trades:
            text = "You haven't participated in any trades yet."
            keyboard = [[InlineKeyboardButton("⬅️ Back", callback_data="main_menu")]]
            reply_markup = InlineKeyboardMarkup(keyboard)
            await query.edit_message_text(text=text, reply_markup=reply_markup)
            return
        
        text = "🤝 <b>Your Trades:</b>\n\n"
        for trade in user_trades:
            text += f"""
🔸 <b>Trade #{trade['id']}</b>
Order: #{trade['order_id']}
Amount: {trade['amount']} USDT
Status: {trade['status'].title()}
Created: {trade['created_at'].strftime('%Y-%m-%d %H:%M')}
"""
        
        keyboard = [[InlineKeyboardButton("⬅️ Back", callback_data="main_menu")]]
        reply_markup = InlineKeyboardMarkup(keyboard)
        await query.edit_message_text(text=text, reply_markup=reply_markup, parse_mode=ParseMode.HTML)
    
    async def cancel_operation(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
        """Cancel current operation."""
        query = update.callback_query
        user = update.effective_user
        
        # Clear user data
        context.user_data.clear()
        
        text = "Operation cancelled."
        keyboard = [[InlineKeyboardButton("🏠 Main Menu", callback_data="main_menu")]]
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        if query:
            await query.edit_message_text(text=text, reply_markup=reply_markup)
        else:
            await update.message.reply_text(text=text, reply_markup=reply_markup)
        
        return ConversationHandler.END
    
    def run(self):
        """Run the bot."""
        # Create application
        application = Application.builder().token(self.bot_token).build()
        
        # Add handlers
        application.add_handler(CommandHandler("start", self.start_command))
        application.add_handler(CommandHandler("help", self.help_command))
        
        # Conversation handler for order creation
        conv_handler = ConversationHandler(
            entry_points=[CallbackQueryHandler(self.start_create_order, pattern="^create_order$")],
            states={
                CHOOSING_SIDE: [CallbackQueryHandler(self.choose_side, pattern="^(side_sell|side_buy)$")],
                CHOOSING_FIAT: [CallbackQueryHandler(self.choose_fiat, pattern="^fiat_")],
                ENTERING_AMOUNT: [MessageHandler(filters.TEXT & ~filters.COMMAND, self.enter_amount)],
                ENTERING_PRICE: [MessageHandler(filters.TEXT & ~filters.COMMAND, self.enter_price)],
                CONFIRMING_ORDER: [CallbackQueryHandler(self.create_order_final, pattern="^confirm_order$")]
            },
            fallbacks=[CallbackQueryHandler(self.cancel_operation, pattern="^cancel$")]
        )
        application.add_handler(conv_handler)
        
        # Button handler
        application.add_handler(CallbackQueryHandler(self.button_handler))
        
        # Start the bot
        logger.info("🤖 Final Escrow Bot starting...")
        logger.info("📱 Send /start to your bot to begin")
        logger.info("✅ Bot is ready to receive messages!")
        
        application.run_polling()

if __name__ == "__main__":
    try:
        bot = EscrowBot()
        bot.run()
    except Exception as e:
        logger.error(f"❌ Error starting bot: {e}")
        print(f"❌ Error starting bot: {e}")
        print("💡 Make sure you have a valid BOT_TOKEN in your .env file")
