"""Channel posting and deep-link claim handlers."""

from typing import Optional
from telegram import Update, InlineKeyboardMarkup
from telegram.ext import ContextTypes, CommandHandler, CallbackQueryHandler
from telegram.constants import ParseMode

from core.orders import lock_order, post_to_channel
from core.trades import start_from_order
from core.hygiene import create_inline_keyboard, format_order_card, format_trade_card
from utils.env import Config
from utils.logging import log_action

async def post_order_to_channel(context: ContextTypes.DEFAULT_TYPE, order) -> 'Message':
    """Post order to channel with claim button."""
    side_emoji = "💰" if order.side.value == "SELL_USDT" else "💸"
    side_text = "SELL" if order.side.value == "SELL_USDT" else "BUY"
    
    amount_text = f"{order.amount_usdt} USDT" if order.amount_usdt else "Variable"
    price_text = f"@{order.fixed_price} {order.fiat_ccy.value}" if order.fixed_price else "Market"
    
    # Create claim deep link
    claim_url = f"https://t.me/{context.bot.username}?start=claim_{order.id}"
    
    # Mark order as posted to channel
    post_to_channel(order.id)
    
    # Determine fee payer based on order side
    if order.side.value == "SELL_USDT":
        fee_info = "💡 Platform fee: 1% (paid by seller - deducted from USDT at release)"
    else:  # BUY_USDT
        fee_info = "💡 Platform fee: 1% (paid by buyer - extra USDT required)"
    
    text = f"""
{side_emoji} <b>New Order #{order.id}</b>

{side_text} {amount_text}
Price: {price_text}
Created: {order.created_at.strftime('%Y-%m-%d %H:%M')}

{fee_info}

<b>Escrow Protection:</b>
• 15-minute exclusive lock
• Automated transaction verification
• Secure settlement
• Unique escrow address per order

<b>Escrow Address:</b>
<code>{order.escrow_address}</code>

<b>Network:</b> {Config.ESCROW_USDT_CHAIN}
"""
    
    # Create claim button
    keyboard = create_inline_keyboard([
        [{"text": "🔒 Claim Order", "url": claim_url}]
    ])
    
    # Post to channel
    message = await context.bot.send_message(
        chat_id=Config.CHANNEL_ID,
        text=text,
        reply_markup=keyboard,
        parse_mode=ParseMode.HTML
    )
    
    # Update order with channel message ID
    from data.repo import OrderRepository
    OrderRepository.set_channel_message(order.id, message.message_id)
    
    log_action("order_posted_to_channel", details={
        "order_id": order.id,
        "channel_msg_id": message.message_id,
        "escrow_address": order.escrow_address
    })
    
    return message

async def handle_deep_link_claim(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle deep link claim from channel."""
    user = update.effective_user
    chat_id = update.effective_chat.id
    
    # Parse start parameter
    start_param = context.args[0] if context.args else ""
    
    if not start_param.startswith("claim_"):
        await update.message.reply_text("Invalid claim link.")
        return
    
    try:
        order_id = int(start_param.split("_")[1])
    except (ValueError, IndexError):
        await update.message.reply_text("Invalid order ID in claim link.")
        return
    
    log_action("deep_link_claim_attempt", user_id=user.id, details={"order_id": order_id})
    
    # Attempt to lock order
    success, error_msg = lock_order(order_id, user.id)
    
    if not success:
        await update.message.reply_text(f"❌ Cannot claim order: {error_msg}")
        return
    
    # Start trade
    try:
        trade = start_from_order(order_id, user.id)
        
        # Get the order to show escrow address
        from data.repo import OrderRepository
        order = OrderRepository.get_by_id(order_id)
        
        # Determine fee information based on order side
        if order.side.value == "SELL_USDT":
            # Seller initiated - seller pays fee
            usdt_to_send = order.amount_usdt
            fee_note = f"💡 Seller pays 1% fee - you will receive {trade.usdt_net} USDT"
        else:  # BUY_USDT
            # Buyer initiated - buyer pays fee
            usdt_to_send = trade.usdt_gross  # Includes fee
            fee_note = f"💡 You pay 1% fee - sending {trade.usdt_gross} USDT for {trade.usdt_net} USDT"
        
        success_text = f"""
🔒 <b>Order Claimed Successfully!</b>

Order #{order_id} is now locked for you for 15 minutes.

<b>Next Steps:</b>
1. Send {usdt_to_send} USDT to the escrow address below
2. Wait for automated verification (usually 1-2 minutes)
3. Complete the fiat transfer
4. Upload proof when required

<b>Escrow Address:</b>
<code>{order.escrow_address}</code>

<b>Network:</b> {Config.ESCROW_USDT_CHAIN}

{fee_note}

<b>Trade Details:</b>
{format_trade_card(trade)}

💡 <i>Transaction verification is automated - no admin approval needed!</i>
"""
        
        await update.message.reply_text(
            text=success_text,
            parse_mode=ParseMode.HTML
        )
        
        log_action("order_claimed", user_id=user.id, details={
            "order_id": order_id,
            "trade_id": trade.id,
            "escrow_address": order.escrow_address,
            "fee_payer": trade.fee_payer
        })
        
    except Exception as e:
        await update.message.reply_text(f"❌ Error starting trade: {str(e)}")
        log_action("claim_error", user_id=user.id, details={
            "order_id": order_id,
            "error": str(e)
        })

def get_channel_handlers():
    """Get channel handlers."""
    return [
        CommandHandler("start", handle_deep_link_claim)
    ]
