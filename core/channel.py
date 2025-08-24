"""Channel posting functionality for the escrow bot."""

import logging
from decimal import Decimal
from typing import Dict, Any

from telegram import InlineKeyboardMarkup, InlineKeyboardButton
from telegram.constants import ParseMode

from utils.env import Config
from data.models import Order

logger = logging.getLogger(__name__)

async def post_order_to_channel(context, order: Order) -> None:
    """Post order to the channel."""
    if not Config.CHANNEL_ID:
        logger.warning("CHANNEL_ID not configured, skipping channel post")
        return
    
    side_emoji = "💰" if order.side.value == "SELL_USDT" else "💸"
    side_text = "SELL" if order.side.value == "SELL_USDT" else "BUY"
    fee_payer = "Seller" if order.side.value == "SELL_USDT" else "Buyer"
    fee_amount = order.amount_usdt * Decimal(str(Config.PLATFORM_FEE_BPS / 10000))
    
    # Create deep link
    bot_username = (await context.bot.get_me()).username
    deep_link = f"https://t.me/{bot_username}?start=claim_{order.id}"
    
    text = f"""
{side_emoji} <b>New Order #{order.id}</b>

<b>Type:</b> {side_text} USDT
<b>Amount:</b> {order.amount_usdt} USDT
<b>Price:</b> {order.price_fiat} {order.fiat_currency} per USDT
<b>Total:</b> {order.amount_usdt * order.price_fiat} {order.fiat_currency}

<b>Escrow Protection:</b>
• Secure USDT escrow
• {Config.ORDER_LOCK_MINUTES}-minute trade lock
• Admin dispute resolution

<b>Fee:</b> {fee_amount} USDT (paid by {fee_payer})
<b>Platform Fee:</b> {Config.PLATFORM_FEE_BPS/100}% of USDT amount

<b>Escrow Address:</b> <code>{order.escrow_address}</code>

Created: {order.created_at.strftime('%Y-%m-%d %H:%M')}

💡 <i>Click the button below to claim this order!</i>
"""
    
    keyboard = [[InlineKeyboardButton("🤝 Claim Order", url=deep_link)]]
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    try:
        await context.bot.send_message(
            chat_id=Config.CHANNEL_ID,
            text=text,
            reply_markup=reply_markup,
            parse_mode=ParseMode.HTML
        )
        logger.info(f"Order #{order.id} posted to channel {Config.CHANNEL_ID}")
    except Exception as e:
        logger.error(f"Failed to post order #{order.id} to channel: {e}")
        raise e
