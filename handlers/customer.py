"""Customer command and conversation handlers."""

import logging
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Optional

from telegram import Update, InlineKeyboardMarkup, InlineKeyboardButton
from telegram.ext import ContextTypes, ConversationHandler, CommandHandler, CallbackQueryHandler, MessageHandler, filters
from telegram.constants import ParseMode

from core.orders import create_order, get_user_orders
from core.trades import start_from_order, get_user_trades
from core.hygiene import format_order_card, format_trade_card
from utils.env import Config
from utils.logging import log_error
from data.repo import order_repo, trade_repo

logger = logging.getLogger(__name__)

# Conversation states
CHOOSING_SIDE, CHOOSING_FIAT, ENTERING_AMOUNT, ENTERING_PRICE, UPLOADING_PROOF, CONFIRMING_ORDER = range(6)

async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle /start command."""
    user = update.effective_user
    chat_id = update.effective_chat.id
    
    logger.info(f"User {user.id} ({user.first_name}) started the bot")
    
    # Check if this is a deep link claim
    if context.args and context.args[0].startswith('claim_'):
        await handle_deep_link_claim(update, context, context.args[0])
        return
    
    text = f"""
🤖 <b>Welcome to P2P Escrow Bot!</b>

Hi {user.first_name}! I help you trade USDT for MYR/THB with secure escrow protection.

<b>How it works:</b>
1. Create a buy/sell order
2. Admin reviews and approves
3. Order is listed in channel
4. First claimer gets {Config.ORDER_LOCK_MINUTES}-minute lock
5. Complete trade with escrow protection

<b>Platform Fee:</b> {Config.PLATFORM_FEE_BPS/100}% of USDT amount

<b>Available commands:</b>
/start - Start the bot
/create_order - Create new order
/my_orders - View your orders
/my_trades - View your trades
/help - Show help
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

async def handle_deep_link_claim(update: Update, context: ContextTypes.DEFAULT_TYPE, claim_data: str) -> None:
    """Handle deep link order claims."""
    user = update.effective_user
    
    try:
        order_id = int(claim_data.split('_')[1])
    except (ValueError, IndexError):
        await update.message.reply_text("❌ Invalid claim link.")
        return
    
    # Get the order
    order = order_repo.get_by_id(order_id)
    if not order:
        await update.message.reply_text("❌ Order not found.")
        return
    
    if order.status.value != "approved":
        await update.message.reply_text("❌ Order is not available for claiming.")
        return
    
    # Check if order is already claimed
    existing_trade = trade_repo.get_by_order_id(order_id)
    if existing_trade:
        await update.message.reply_text("❌ This order has already been claimed.")
        return
    
    # Create trade
    try:
        trade = start_from_order(order, user)
        
        # Notify both parties
        side_text = "SELL" if order.side.value == "SELL_USDT" else "BUY"
        fee_payer_text = "Seller" if trade.fee_payer == "seller" else "Buyer"
        
        trade_text = f"""
🤝 <b>Trade #{trade.id} Started!</b>

Order #{order.id}: {side_text} {order.amount_usdt} USDT
Price: {order.price_fiat} {order.fiat_currency} per USDT
Total: {order.amount_usdt * order.price_fiat} {order.fiat_currency}

<b>Trade Details:</b>
• Buyer: {user.first_name if trade.buyer_id == user.id else order.creator_name}
• Seller: {user.first_name if trade.seller_id == user.id else order.creator_name}
• Fee: {trade.fee_amount_usdt} USDT (paid by {fee_payer_text})
• Lock expires: {trade.lock_expires_at.strftime('%Y-%m-%d %H:%M')}

<b>Next Steps:</b>
1. Seller sends USDT to escrow address
2. Buyer sends fiat to seller
3. Upload proof of payment
4. Admin releases escrow

<b>Escrow Address:</b> <code>{order.escrow_address}</code>
"""
        
        keyboard = [
            [InlineKeyboardButton("📤 Upload Proof", callback_data=f"upload_proof_{trade.id}")],
            [InlineKeyboardButton("🔓 Release Escrow", callback_data=f"release_escrow_{trade.id}")],
            [InlineKeyboardButton("❌ Cancel Trade", callback_data=f"cancel_trade_{trade.id}")]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        await update.message.reply_text(trade_text, reply_markup=reply_markup, parse_mode=ParseMode.HTML)
        
        # Notify the other party
        other_user_id = trade.seller_id if user.id == trade.buyer_id else trade.buyer_id
        try:
            await context.bot.send_message(
                chat_id=other_user_id,
                text=f"🤝 <b>Order #{order.id} Claimed!</b>\n\n{user.first_name} has claimed your order. Trade #{trade.id} has started.",
                parse_mode=ParseMode.HTML
            )
        except Exception as e:
            logger.error(f"Could not notify user {other_user_id}: {e}")
            
    except Exception as e:
        logger.error(f"Error creating trade for order {order_id}: {e}")
        log_error(e, context="deep_link_claim", user_id=user.id, order_id=order_id)
        await update.message.reply_text("❌ Error claiming order. Please try again.")

async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle /help command."""
    text = f"""
<b>Help & Support</b>

<b>Creating Orders:</b>
• Choose buy/sell side
• Select fiat currency (MYR/THB)
• Enter USDT amount and price
• Upload proof of funds
• Submit for admin review

<b>Order Limits:</b>
• Min: {Config.MIN_USDT} USDT
• Max: {Config.MAX_USDT} USDT

<b>Trade Process:</b>
• Claim orders via channel links
• {Config.ORDER_LOCK_MINUTES}-minute exclusive lock
• Send USDT to escrow (seller)
• Send fiat to counterparty
• Upload fiat proof
• Admin releases escrow

<b>Fee System:</b>
• SELL orders: Seller pays {Config.PLATFORM_FEE_BPS/100}% fee
• BUY orders: Buyer pays {Config.PLATFORM_FEE_BPS/100}% fee

<b>Support:</b>
Contact admin for disputes or issues.
"""
    
    keyboard = [[InlineKeyboardButton("⬅️ Back", callback_data="main_menu")]]
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    await update.message.reply_text(text, reply_markup=reply_markup, parse_mode=ParseMode.HTML)

async def my_orders_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle /my_orders command."""
    user = update.effective_user
    
    orders = get_user_orders(user.id)
    
    if not orders:
        text = "You don't have any orders yet."
        keyboard = [[InlineKeyboardButton("💰 Create Order", callback_data="create_order")]]
        reply_markup = InlineKeyboardMarkup(keyboard)
        await update.message.reply_text(text, reply_markup=reply_markup)
        return
    
    text = "📋 <b>Your Orders:</b>\n\n"
    for order in orders:
        text += format_order_card(order) + "\n\n"
    
    keyboard = [[InlineKeyboardButton("⬅️ Back", callback_data="main_menu")]]
    reply_markup = InlineKeyboardMarkup(keyboard)
    await update.message.reply_text(text, reply_markup=reply_markup, parse_mode=ParseMode.HTML)

async def my_trades_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle /my_trades command."""
    user = update.effective_user
    
    trades = get_user_trades(user.id)
    
    if not trades:
        text = "You haven't participated in any trades yet."
        keyboard = [[InlineKeyboardButton("💰 Create Order", callback_data="create_order")]]
        reply_markup = InlineKeyboardMarkup(keyboard)
        await update.message.reply_text(text, reply_markup=reply_markup)
        return
    
    text = "🤝 <b>Your Trades:</b>\n\n"
    for trade in trades:
        text += format_trade_card(trade) + "\n\n"
    
    keyboard = [[InlineKeyboardButton("⬅️ Back", callback_data="main_menu")]]
    reply_markup = InlineKeyboardMarkup(keyboard)
    await update.message.reply_text(text, reply_markup=reply_markup, parse_mode=ParseMode.HTML)

# Order creation conversation handlers
async def start_create_order(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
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

async def choose_side(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Handle side selection."""
    query = update.callback_query
    await query.answer()
    
    data = query.data
    if data == "side_sell":
        context.user_data['side'] = "SELL_USDT"
    elif data == "side_buy":
        context.user_data['side'] = "BUY_USDT"
    else:
        return await start_create_order(update, context)
    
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

async def choose_fiat(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Handle fiat currency selection."""
    query = update.callback_query
    await query.answer()
    
    data = query.data
    if data == "fiat_MYR":
        context.user_data['fiat'] = "MYR"
    elif data == "fiat_THB":
        context.user_data['fiat'] = "THB"
    else:
        return await start_create_order(update, context)
    
    text = f"Enter USDT amount (between {Config.MIN_USDT} and {Config.MAX_USDT} USDT):\n\nExample: 100.5"
    keyboard = [[InlineKeyboardButton("❌ Cancel", callback_data="cancel")]]
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    await query.edit_message_text(text=text, reply_markup=reply_markup)
    return ENTERING_AMOUNT

async def enter_amount(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Handle USDT amount input."""
    text = update.message.text
    
    try:
        amount = Decimal(text)
        if amount < Config.MIN_USDT or amount > Config.MAX_USDT:
            await update.message.reply_text(
                f"Amount must be between {Config.MIN_USDT} and {Config.MAX_USDT} USDT. Try again:"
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
        
    except (ValueError, Decimal.InvalidOperation):
        await update.message.reply_text("Invalid amount. Please enter a valid number:")
        return ENTERING_AMOUNT

async def enter_price(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Handle price input."""
    text = update.message.text
    
    try:
        price = Decimal(text)
        if price <= 0:
            await update.message.reply_text("Price must be positive. Try again:")
            return ENTERING_PRICE
        
        context.user_data['price'] = price
        
        # Show order summary
        await confirm_order(update, context)
        return CONFIRMING_ORDER
        
    except (ValueError, Decimal.InvalidOperation):
        await update.message.reply_text("Invalid price. Please enter a valid number:")
        return ENTERING_PRICE

async def confirm_order(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Show order confirmation."""
    user_data = context.user_data
    
    side = user_data['side']
    fiat_ccy = user_data['fiat']
    amount = user_data['amount']
    price = user_data['price']
    
    side_text = "SELL" if side == "SELL_USDT" else "BUY"
    fee_payer = "Seller" if side == "SELL_USDT" else "Buyer"
    fee_amount = amount * Decimal(str(Config.PLATFORM_FEE_BPS / 10000))
    
    summary = f"""
<b>Order Summary</b>

Side: {side_text} USDT
Currency: {fiat_ccy}
Amount: {amount} USDT
Price: {price} {fiat_ccy} per USDT
Total: {amount * price} {fiat_ccy}

Fee: {fee_amount} USDT (paid by {fee_payer})
Platform Fee: {Config.PLATFORM_FEE_BPS/100}% of USDT amount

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

async def create_order_final(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Create the order."""
    query = update.callback_query
    await query.answer()
    
    user = update.effective_user
    user_data = context.user_data
    
    try:
        # Create order
        order = create_order(
            creator_id=user.id,
            creator_name=user.first_name,
            side=user_data['side'],
            fiat_currency=user_data['fiat'],
            amount_usdt=user_data['amount'],
            price_fiat=user_data['price']
        )
        
        # Show success message
        success_text = f"""
✅ <b>Order Created Successfully!</b>

Order #{order.id}
Type: {order.side.value.replace('_', ' ')}
Amount: {order.amount_usdt} USDT
Price: {order.price_fiat} {order.fiat_currency} per USDT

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
        
    except Exception as e:
        logger.error(f"Error creating order: {e}")
        log_error(e, context="create_order_final", user_id=user.id)
        await query.edit_message_text("❌ Error creating order. Please try again.")
        return ConversationHandler.END

async def cancel_operation(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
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

async def button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle inline button callbacks."""
    query = update.callback_query
    await query.answer()
    
    data = query.data
    user = update.effective_user
    
    logger.info(f"Button pressed: {data} by user {user.id}")
    
    if data == "create_order":
        await start_create_order(update, context)
    elif data == "my_orders":
        await my_orders_command(update, context)
    elif data == "my_trades":
        await my_trades_command(update, context)
    elif data == "help":
        await help_command(update, context)
    elif data == "main_menu":
        await start_command(update, context)
    elif data == "cancel":
        await cancel_operation(update, context)

def get_customer_handlers():
    """Get customer handlers."""
    return [
        CommandHandler("start", start_command),
        CommandHandler("help", help_command),
        CommandHandler("my_orders", my_orders_command),
        CommandHandler("my_trades", my_trades_command),
        
        # Conversation handler for order creation
        ConversationHandler(
            entry_points=[CallbackQueryHandler(start_create_order, pattern="^create_order$")],
            states={
                CHOOSING_SIDE: [CallbackQueryHandler(choose_side, pattern="^(side_sell|side_buy)$")],
                CHOOSING_FIAT: [CallbackQueryHandler(choose_fiat, pattern="^fiat_")],
                ENTERING_AMOUNT: [MessageHandler(filters.TEXT & ~filters.COMMAND, enter_amount)],
                ENTERING_PRICE: [MessageHandler(filters.TEXT & ~filters.COMMAND, enter_price)],
                CONFIRMING_ORDER: [CallbackQueryHandler(create_order_final, pattern="^confirm_order$")]
            },
            fallbacks=[CallbackQueryHandler(cancel_operation, pattern="^cancel$")]
        ),
        
        # Button handler
        CallbackQueryHandler(button_handler),
    ]
