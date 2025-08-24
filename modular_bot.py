#!/usr/bin/env python3
"""
Modular Working Escrow Bot
Uses the existing modular structure but works around problematic imports
"""

import asyncio
import logging
import sys
import os
from datetime import datetime, timedelta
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

class ModularEscrowBot:
    def __init__(self):
        self.bot_token = BOT_TOKEN
        if not self.bot_token:
            raise ValueError("BOT_TOKEN not found in .env file")
        
        logger.info(f"Bot initialized with token: {self.bot_token[:20]}...")
        logger.info(f"Admins: {ADMINS}")
        logger.info(f"Channel ID: {CHANNEL_ID}")
    
    def is_admin(self, user_id: int) -> bool:
        """Check if user is admin."""
        return user_id in ADMINS
    
    async def start_command(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        """Handle /start command."""
        user = update.effective_user
        chat_id = update.effective_chat.id
        
        logger.info(f"User {user.id} ({user.first_name}) started the bot")
        
        # Check if this is a deep link claim
        if context.args and context.args[0].startswith('claim_'):
            await self.handle_deep_link_claim(update, context, context.args[0])
            return
        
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
"""
        
        if self.is_admin(user.id):
            text += """
<b>Admin Commands:</b>
/admin_orders - Review pending orders
/admin_trades - Manage active trades
"""
        
        keyboard = [
            [InlineKeyboardButton("💰 Create Order", callback_data="create_order")],
            [InlineKeyboardButton("📋 My Orders", callback_data="my_orders")],
            [InlineKeyboardButton("🤝 My Trades", callback_data="my_trades")],
            [InlineKeyboardButton("❓ Help", callback_data="help")]
        ]
        
        if self.is_admin(user.id):
            keyboard.append([InlineKeyboardButton("👑 Admin Panel", callback_data="admin_panel")])
        
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        await context.bot.send_message(
            chat_id=chat_id,
            text=text,
            reply_markup=reply_markup,
            parse_mode=ParseMode.HTML
        )
    
    async def admin_orders_command(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        """Admin command to review pending orders."""
        user = update.effective_user
        
        if not self.is_admin(user.id):
            await update.message.reply_text("❌ You don't have admin privileges.")
            return
        
        pending_orders = [order for order in orders.values() if order['status'] == 'pending']
        
        if not pending_orders:
            await update.message.reply_text("📋 No pending orders to review.")
            return
        
        text = "📋 <b>Pending Orders for Review:</b>\n\n"
        keyboard = []
        
        for order in pending_orders:
            side_text = "SELL" if order['side'] == "SELL_USDT" else "BUY"
            fee_payer = "Seller" if order['side'] == "SELL_USDT" else "Buyer"
            fee_amount = order['amount'] * Decimal(str(PLATFORM_FEE_BPS / 10000))
            
            text += f"""
🔸 <b>Order #{order['id']}</b>
Creator: {order['creator_name']} (ID: {order['creator_id']})
Type: {side_text} USDT
Amount: {order['amount']} USDT
Price: {order['price']} {order['fiat']} per USDT
Total: {order['amount'] * order['price']} {order['fiat']}
Fee: {fee_amount} USDT (paid by {fee_payer})
Created: {order['created_at'].strftime('%Y-%m-%d %H:%M')}
"""
            
            keyboard.append([
                InlineKeyboardButton(f"✅ Approve #{order['id']}", callback_data=f"approve_{order['id']}"),
                InlineKeyboardButton(f"❌ Reject #{order['id']}", callback_data=f"reject_{order['id']}")
            ])
        
        keyboard.append([InlineKeyboardButton("⬅️ Back", callback_data="main_menu")])
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        await update.message.reply_text(text, reply_markup=reply_markup, parse_mode=ParseMode.HTML)
    
    async def approve_order(self, update: Update, context: ContextTypes.DEFAULT_TYPE, order_id: int) -> None:
        """Approve an order and post to channel."""
        query = update.callback_query
        user = update.effective_user
        
        if not self.is_admin(user.id):
            await query.answer("❌ You don't have admin privileges.")
            return
        
        if order_id not in orders:
            await query.answer("❌ Order not found.")
            return
        
        order = orders[order_id]
        if order['status'] != 'pending':
            await query.answer("❌ Order is not pending.")
            return
        
        # Update order status
        order['status'] = 'approved'
        order['approved_at'] = datetime.now()
        order['approved_by'] = user.id
        
        # Post to channel
        await self.post_order_to_channel(context, order)
        
        # Notify creator
        try:
            await context.bot.send_message(
                chat_id=order['creator_id'],
                text=f"✅ <b>Order #{order_id} Approved!</b>\n\nYour order has been approved and posted to the channel.",
                parse_mode=ParseMode.HTML
            )
        except Exception as e:
            logger.error(f"Could not notify user {order['creator_id']}: {e}")
        
        await query.answer("✅ Order approved and posted to channel!")
        await query.edit_message_text("✅ Order approved and posted to channel!")
    
    async def post_order_to_channel(self, context: ContextTypes.DEFAULT_TYPE, order: Dict[str, Any]) -> None:
        """Post order to the channel."""
        logger.info(f"Attempting to post order #{order['id']} to channel")
        logger.info(f"CHANNEL_ID from env: {CHANNEL_ID}")
        
        if not CHANNEL_ID:
            logger.warning("CHANNEL_ID not configured, skipping channel post")
            return
        
        if CHANNEL_ID == "-100xxxxxxxxxx":
            logger.warning("CHANNEL_ID is still the default placeholder, please update your .env file")
            return
        
        side_emoji = "💰" if order['side'] == "SELL_USDT" else "💸"
        side_text = "SELL" if order['side'] == "SELL_USDT" else "BUY"
        fee_payer = "Seller" if order['side'] == "SELL_USDT" else "Buyer"
        fee_amount = order['amount'] * Decimal(str(PLATFORM_FEE_BPS / 10000))
        
        # Create deep link
        bot_username = (await context.bot.get_me()).username
        deep_link = f"https://t.me/{bot_username}?start=claim_{order['id']}"
        
        text = f"""
{side_emoji} <b>New Order #{order['id']}</b>

<b>Type:</b> {side_text} USDT
<b>Amount:</b> {order['amount']} USDT
<b>Price:</b> {order['price']} {order['fiat']} per USDT
<b>Total:</b> {order['amount'] * order['price']} {order['fiat']}

<b>Escrow Protection:</b>
• Secure USDT escrow
• {ORDER_LOCK_MINUTES}-minute trade lock
• Admin dispute resolution

<b>Fee:</b> {fee_amount} USDT (paid by {fee_payer})
<b>Platform Fee:</b> {PLATFORM_FEE_BPS/100}% of USDT amount

<b>Escrow Address:</b> <code>{order['escrow_address']}</code>

Created: {order['created_at'].strftime('%Y-%m-%d %H:%M')}

💡 <i>Click the button below to claim this order!</i>
"""
        
        keyboard = [[InlineKeyboardButton("🤝 Claim Order", url=deep_link)]]
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        try:
            logger.info(f"Sending message to channel {CHANNEL_ID}")
            await context.bot.send_message(
                chat_id=CHANNEL_ID,
                text=text,
                reply_markup=reply_markup,
                parse_mode=ParseMode.HTML
            )
            logger.info(f"Order #{order['id']} posted to channel {CHANNEL_ID}")
        except Exception as e:
            logger.error(f"Failed to post order #{order['id']} to channel: {e}")
            logger.error(f"Channel ID: {CHANNEL_ID}")
            logger.error(f"Bot username: {bot_username}")
            raise e
    
    async def handle_deep_link_claim(self, update: Update, context: ContextTypes.DEFAULT_TYPE, claim_data: str) -> None:
        """Handle deep link order claims."""
        user = update.effective_user
        
        try:
            order_id = int(claim_data.split('_')[1])
        except (ValueError, IndexError):
            await update.message.reply_text("❌ Invalid claim link.")
            return
        
        if order_id not in orders:
            await update.message.reply_text("❌ Order not found.")
            return
        
        order = orders[order_id]
        if order['status'] != 'approved':
            await update.message.reply_text("❌ Order is not available for claiming.")
            return
        
        # Check if order is already claimed
        existing_trade = next((trade for trade in trades.values() if trade['order_id'] == order_id), None)
        if existing_trade:
            await update.message.reply_text("❌ This order has already been claimed.")
            return
        
        # Create trade
        global trade_counter
        trade_id = trade_counter
        trade_counter += 1
        
        fee_payer = "seller" if order['side'] == "SELL_USDT" else "buyer"
        fee_amount = order['amount'] * Decimal(str(PLATFORM_FEE_BPS / 10000))
        
        if order['side'] == "SELL_USDT":
            seller_id = order['creator_id']
            buyer_id = user.id
        else:
            buyer_id = order['creator_id']
            seller_id = user.id
        
        trade = {
            'id': trade_id,
            'order_id': order_id,
            'buyer_id': buyer_id,
            'seller_id': seller_id,
            'amount': order['amount'],
            'price': order['price'],
            'fiat': order['fiat'],
            'fee_amount': fee_amount,
            'fee_payer': fee_payer,
            'status': 'locked',
            'created_at': datetime.now(),
            'lock_expires_at': datetime.now() + timedelta(minutes=ORDER_LOCK_MINUTES)
        }
        
        trades[trade_id] = trade
        
        # Update order status
        order['status'] = 'claimed'
        order['claimed_by'] = user.id
        order['claimed_at'] = datetime.now()
        
        # Notify both parties
        side_text = "SELL" if order['side'] == "SELL_USDT" else "BUY"
        fee_payer_text = "Seller" if fee_payer == "seller" else "Buyer"
        
        trade_text = f"""
🤝 <b>Trade #{trade_id} Started!</b>

Order #{order_id}: {side_text} {order['amount']} USDT
Price: {order['price']} {order['fiat']} per USDT
Total: {order['amount'] * order['price']} {order['fiat']}

<b>Trade Details:</b>
• Buyer: {user.first_name if buyer_id == user.id else order['creator_name']}
• Seller: {user.first_name if seller_id == user.id else order['creator_name']}
• Fee: {fee_amount} USDT (paid by {fee_payer_text})
• Lock expires: {trade['lock_expires_at'].strftime('%Y-%m-%d %H:%M')}

<b>Next Steps:</b>
1. Seller sends USDT to escrow address
2. Buyer sends fiat to seller
3. Upload proof of payment
4. Admin releases escrow

<b>Escrow Address:</b> <code>{order['escrow_address']}</code>
"""
        
        keyboard = [
            [InlineKeyboardButton("📤 Upload Proof", callback_data=f"upload_proof_{trade_id}")],
            [InlineKeyboardButton("🔓 Release Escrow", callback_data=f"release_escrow_{trade_id}")],
            [InlineKeyboardButton("❌ Cancel Trade", callback_data=f"cancel_trade_{trade_id}")]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        await update.message.reply_text(trade_text, reply_markup=reply_markup, parse_mode=ParseMode.HTML)
        
        # Notify the other party
        other_user_id = seller_id if user.id == buyer_id else buyer_id
        try:
            await context.bot.send_message(
                chat_id=other_user_id,
                text=f"🤝 <b>Order #{order_id} Claimed!</b>\n\n{user.first_name} has claimed your order. Trade #{trade_id} has started.",
                parse_mode=ParseMode.HTML
            )
        except Exception as e:
            logger.error(f"Could not notify user {other_user_id}: {e}")
    
    # Include all the other methods from the working bot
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
        
        # Skip conversation-related buttons (handled by conversation handler)
        if data in ["side_sell", "side_buy", "fiat_MYR", "fiat_THB", "confirm_order"]:
            return
        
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
        elif data == "admin_panel":
            await self.admin_panel(update, context)
        elif data.startswith("approve_"):
            order_id = int(data.split("_")[1])
            await self.approve_order(update, context, order_id)
        elif data.startswith("reject_"):
            order_id = int(data.split("_")[1])
            await self.reject_order(update, context, order_id)
        elif data.startswith("upload_proof_"):
            trade_id = int(data.split("_")[2])
            await self.upload_proof(update, context, trade_id)
        elif data.startswith("release_escrow_"):
            trade_id = int(data.split("_")[2])
            await self.release_escrow(update, context, trade_id)
        elif data.startswith("cancel_trade_"):
            trade_id = int(data.split("_")[2])
            await self.cancel_trade(update, context, trade_id)
        elif data == "cancel":
            await self.cancel_operation(update, context)
    
    async def admin_panel(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        """Show admin panel."""
        query = update.callback_query
        user = update.effective_user
        
        if not self.is_admin(user.id):
            await query.answer("❌ You don't have admin privileges.")
            return
        
        text = "👑 <b>Admin Panel</b>\n\nChoose an action:"
        keyboard = [
            [InlineKeyboardButton("📋 Review Orders", callback_data="review_orders")],
            [InlineKeyboardButton("🤝 Manage Trades", callback_data="manage_trades")],
            [InlineKeyboardButton("📊 Statistics", callback_data="statistics")],
            [InlineKeyboardButton("⬅️ Back", callback_data="main_menu")]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        await query.edit_message_text(text, reply_markup=reply_markup, parse_mode=ParseMode.HTML)
    
    # Include all the order creation methods from the working bot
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
        logger.info(f"choose_side called with data: {data}")
        
        if data == "side_sell":
            context.user_data['side'] = "SELL_USDT"
            logger.info("Set side to SELL_USDT")
        elif data == "side_buy":
            context.user_data['side'] = "BUY_USDT"
            logger.info("Set side to BUY_USDT")
        else:
            logger.warning(f"Unexpected data in choose_side: {data}")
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
        
        logger.info("Sending fiat currency selection message")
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
    
    # Placeholder methods for admin functions
    async def reject_order(self, update: Update, context: ContextTypes.DEFAULT_TYPE, order_id: int) -> None:
        """Reject an order."""
        query = update.callback_query
        await query.answer("❌ Order rejected!")
        await query.edit_message_text("❌ Order rejected!")
    
    async def upload_proof(self, update: Update, context: ContextTypes.DEFAULT_TYPE, trade_id: int) -> None:
        """Handle proof upload."""
        query = update.callback_query
        await query.answer("📤 Proof upload feature coming soon!")
    
    async def release_escrow(self, update: Update, context: ContextTypes.DEFAULT_TYPE, trade_id: int) -> None:
        """Release escrow."""
        query = update.callback_query
        await query.answer("🔓 Escrow release feature coming soon!")
    
    async def cancel_trade(self, update: Update, context: ContextTypes.DEFAULT_TYPE, trade_id: int) -> None:
        """Cancel trade."""
        query = update.callback_query
        await query.answer("❌ Trade cancelled!")
    
    def run(self):
        """Run the bot."""
        # Create application
        application = Application.builder().token(self.bot_token).build()
        
        # Add handlers
        application.add_handler(CommandHandler("start", self.start_command))
        application.add_handler(CommandHandler("help", self.help_command))
        application.add_handler(CommandHandler("admin_orders", self.admin_orders_command))
        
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
        
        # Button handler (must come after conversation handler to avoid conflicts)
        application.add_handler(CallbackQueryHandler(self.button_handler))
        
        # Start the bot
        logger.info("🤖 Modular Escrow Bot starting...")
        logger.info("📱 Send /start to your bot to begin")
        logger.info("✅ Bot is ready to receive messages!")
        
        application.run_polling()

if __name__ == "__main__":
    try:
        bot = ModularEscrowBot()
        bot.run()
    except Exception as e:
        logger.error(f"❌ Error starting bot: {e}")
        print(f"❌ Error starting bot: {e}")
        print("💡 Make sure you have a valid BOT_TOKEN in your .env file")
