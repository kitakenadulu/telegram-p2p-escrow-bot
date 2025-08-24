"""Admin handlers for the escrow bot."""

import logging
from datetime import datetime
from decimal import Decimal
from telegram import Update, InlineKeyboardMarkup, InlineKeyboardButton
from telegram.ext import ContextTypes, ConversationHandler, CommandHandler, CallbackQueryHandler
from telegram.constants import ParseMode

from utils.env import Config
from utils.logging import log_error
from core.orders import approve_order, reject_order
from core.channel import post_order_to_channel
from data.repo import order_repo

logger = logging.getLogger(__name__)

def is_admin(user_id: int) -> bool:
    """Check if user is admin."""
    return user_id in Config.ADMINS

async def admin_orders_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Admin command to review pending orders."""
    user = update.effective_user
    
    if not is_admin(user.id):
        await update.message.reply_text("❌ You don't have admin privileges.")
        return
    
    pending_orders = order_repo.get_orders_by_status("pending")
    
    if not pending_orders:
        await update.message.reply_text("📋 No pending orders to review.")
        return
    
    text = "📋 <b>Pending Orders for Review:</b>\n\n"
    keyboard = []
    
    for order in pending_orders:
        side_text = "SELL" if order.side.value == "SELL_USDT" else "BUY"
        fee_payer = "Seller" if order.side.value == "SELL_USDT" else "Buyer"
        fee_amount = order.amount_usdt * Decimal(str(Config.PLATFORM_FEE_BPS / 10000))
        
        text += f"""
🔸 <b>Order #{order.id}</b>
Creator: {order.creator_name} (ID: {order.creator_id})
Type: {side_text} USDT
Amount: {order.amount_usdt} USDT
Price: {order.price_fiat} {order.fiat_currency} per USDT
Total: {order.amount_usdt * order.price_fiat} {order.fiat_currency}
Fee: {fee_amount} USDT (paid by {fee_payer})
Created: {order.created_at.strftime('%Y-%m-%d %H:%M')}
"""
        
        keyboard.append([
            InlineKeyboardButton(f"✅ Approve #{order.id}", callback_data=f"approve_{order.id}"),
            InlineKeyboardButton(f"❌ Reject #{order.id}", callback_data=f"reject_{order.id}")
        ])
    
    keyboard.append([InlineKeyboardButton("⬅️ Back", callback_data="main_menu")])
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    await update.message.reply_text(text, reply_markup=reply_markup, parse_mode=ParseMode.HTML)

async def admin_approve_order(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle order approval."""
    query = update.callback_query
    user = update.effective_user
    
    if not is_admin(user.id):
        await query.answer("❌ You don't have admin privileges.")
        return
    
    try:
        order_id = int(query.data.split("_")[1])
    except (ValueError, IndexError):
        await query.answer("❌ Invalid order ID.")
        return
    
    try:
        # Approve the order
        order = approve_order(order_id, user.id)
        
        # Post to channel
        await post_order_to_channel(context, order)
        
        # Notify creator
        try:
            await context.bot.send_message(
                chat_id=order.creator_id,
                text=f"✅ <b>Order #{order_id} Approved!</b>\n\nYour order has been approved and posted to the channel.",
                parse_mode=ParseMode.HTML
            )
        except Exception as e:
            logger.error(f"Could not notify user {order.creator_id}: {e}")
        
        await query.answer("✅ Order approved and posted to channel!")
        await query.edit_message_text("✅ Order approved and posted to channel!")
        
    except Exception as e:
        logger.error(f"Error approving order {order_id}: {e}")
        log_error(e, context="admin_approve_order", user_id=user.id, order_id=order_id)
        await query.answer("❌ Error approving order.")

async def admin_reject_order(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle order rejection."""
    query = update.callback_query
    user = update.effective_user
    
    if not is_admin(user.id):
        await query.answer("❌ You don't have admin privileges.")
        return
    
    try:
        order_id = int(query.data.split("_")[1])
    except (ValueError, IndexError):
        await query.answer("❌ Invalid order ID.")
        return
    
    try:
        # Reject the order
        order = reject_order(order_id, user.id)
        
        # Notify creator
        try:
            await context.bot.send_message(
                chat_id=order.creator_id,
                text=f"❌ <b>Order #{order_id} Rejected</b>\n\nYour order has been rejected by admin. Please contact support for more information.",
                parse_mode=ParseMode.HTML
            )
        except Exception as e:
            logger.error(f"Could not notify user {order.creator_id}: {e}")
        
        await query.answer("❌ Order rejected!")
        await query.edit_message_text("❌ Order rejected!")
        
    except Exception as e:
        logger.error(f"Error rejecting order {order_id}: {e}")
        log_error(e, context="admin_reject_order", user_id=user.id, order_id=order_id)
        await query.answer("❌ Error rejecting order.")

async def admin_panel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Show admin panel."""
    query = update.callback_query
    user = update.effective_user
    
    if not is_admin(user.id):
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

def get_admin_handlers():
    """Get admin handlers."""
    return [
        CommandHandler("admin_orders", admin_orders_command),
        CallbackQueryHandler(admin_approve_order, pattern="^approve_"),
        CallbackQueryHandler(admin_reject_order, pattern="^reject_"),
        CallbackQueryHandler(admin_panel, pattern="^admin_panel$"),
    ]
