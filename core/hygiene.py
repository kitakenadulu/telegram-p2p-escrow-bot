"""Message hygiene utilities for clean chat interface."""

import asyncio
from typing import Optional, Union
from telegram import Message, Update, InlineKeyboardMarkup, InlineKeyboardButton
from telegram.ext import ContextTypes
from telegram.constants import ParseMode
from utils.env import Config
from utils.logging import log_action

class MessageHygiene:
    """Message hygiene manager for clean chat interface."""
    
    def __init__(self, context: ContextTypes.DEFAULT_TYPE):
        self.context = context
    
    async def replace_message(
        self,
        chat_id: int,
        message: Message,
        new_text: str,
        reply_markup: Optional[InlineKeyboardMarkup] = None,
        parse_mode: ParseMode = ParseMode.HTML
    ) -> Message:
        """Replace message content in-place."""
        try:
            updated_message = await message.edit_text(
                text=new_text,
                reply_markup=reply_markup,
                parse_mode=parse_mode
            )
            return updated_message
        except Exception as e:
            # If edit fails, send new message and delete old one
            new_message = await self.context.bot.send_message(
                chat_id=chat_id,
                text=new_text,
                reply_markup=reply_markup,
                parse_mode=parse_mode
            )
            await self.delete_message_safe(message)
            return new_message
    
    async def delete_message_safe(self, message: Message) -> bool:
        """Safely delete a message."""
        try:
            await message.delete()
            return True
        except Exception as e:
            # Message might already be deleted or not accessible
            return False
    
    async def delete_old_messages(self, chat_id: int, keep_count: int = 3) -> int:
        """Delete old bot messages, keeping the most recent ones."""
        if not Config.CLEANUP_ENABLED:
            return 0
        
        try:
            # Get recent messages from bot
            messages = await self.context.bot.get_chat_history(
                chat_id=chat_id,
                limit=50  # Get more messages to filter
            )
            
            bot_messages = [
                msg for msg in messages 
                if msg.from_user and msg.from_user.id == self.context.bot.id
            ]
            
            # Keep the most recent messages
            messages_to_delete = bot_messages[keep_count:]
            
            deleted_count = 0
            for msg in messages_to_delete:
                if await self.delete_message_safe(msg):
                    deleted_count += 1
                await asyncio.sleep(0.1)  # Rate limiting
            
            return deleted_count
            
        except Exception as e:
            log_action("cleanup_error", details={"error": str(e), "chat_id": chat_id})
            return 0
    
    async def cleanup_transient_messages(self, chat_id: int) -> int:
        """Clean up transient messages based on TTL."""
        if not Config.CLEANUP_ENABLED:
            return 0
        
        try:
            # This would require storing message timestamps
            # For now, just use the basic cleanup
            return await self.delete_old_messages(chat_id, Config.CLEANUP_SAFE_KEEP)
            
        except Exception as e:
            log_action("cleanup_error", details={"error": str(e), "chat_id": chat_id})
            return 0

def create_inline_keyboard(buttons: list[list[dict]]) -> InlineKeyboardMarkup:
    """Create inline keyboard from button configuration."""
    keyboard = []
    for row in buttons:
        keyboard_row = []
        for button in row:
            keyboard_row.append(
                InlineKeyboardButton(
                    text=button["text"],
                    callback_data=button["callback_data"]
                )
            )
        keyboard.append(keyboard_row)
    
    return InlineKeyboardMarkup(keyboard)

def create_back_button(callback_data: str = "back") -> InlineKeyboardMarkup:
    """Create a simple back button."""
    return create_inline_keyboard([[
        {"text": "⬅️ Back", "callback_data": callback_data}
    ]])

def create_cancel_button(callback_data: str = "cancel") -> InlineKeyboardMarkup:
    """Create a cancel button."""
    return create_inline_keyboard([[
        {"text": "❌ Cancel", "callback_data": callback_data}
    ]])

def create_yes_no_keyboard(yes_callback: str, no_callback: str) -> InlineKeyboardMarkup:
    """Create yes/no confirmation keyboard."""
    return create_inline_keyboard([
        [
            {"text": "✅ Yes", "callback_data": yes_callback},
            {"text": "❌ No", "callback_data": no_callback}
        ]
    ])

def create_numeric_keyboard(prefix: str, max_num: int, cols: int = 3) -> InlineKeyboardMarkup:
    """Create numeric keyboard for amount selection."""
    buttons = []
    row = []
    
    for i in range(1, max_num + 1):
        row.append({
            "text": str(i),
            "callback_data": f"{prefix}_{i}"
        })
        
        if len(row) == cols:
            buttons.append(row)
            row = []
    
    if row:  # Add remaining buttons
        buttons.append(row)
    
    # Add back button
    buttons.append([{"text": "⬅️ Back", "callback_data": "back"}])
    
    return create_inline_keyboard(buttons)

def format_currency_amount(amount: Union[int, float, str], currency: str) -> str:
    """Format currency amount with proper formatting."""
    try:
        amount_float = float(amount)
        if currency in ["MYR", "THB"]:
            return f"{amount_float:,.2f} {currency}"
        else:
            return f"{amount_float:,.6f} {currency}"
    except (ValueError, TypeError):
        return f"{amount} {currency}"

def format_order_card(order, include_fee: bool = True) -> str:
    """Format order information as a card."""
    side_emoji = "💰" if order.side.value == "SELL_USDT" else "💸"
    side_text = "SELL" if order.side.value == "SELL_USDT" else "BUY"
    
    amount_text = f"{order.amount_usdt} USDT" if order.amount_usdt else "Variable"
    price_text = f"@{order.fixed_price} {order.fiat_ccy.value}" if order.fixed_price else "Market"
    
    card = f"""
{side_emoji} <b>Order #{order.id}</b>
{side_text} {amount_text}
Price: {price_text}
Status: {order.status.value.replace('_', ' ').title()}
Created: {order.created_at.strftime('%Y-%m-%d %H:%M')}
"""
    
    if include_fee and Config.SHOW_FEE_IN_CHANNEL:
        if order.side.value == "SELL_USDT":
            fee_info = "💡 Platform fee: 1% (paid by seller - deducted from USDT at release)"
        else:  # BUY_USDT
            fee_info = "💡 Platform fee: 1% (paid by buyer - extra USDT required)"
        card += f"\n{fee_info}"
    
    return card.strip()

def format_trade_card(trade) -> str:
    """Format trade information as a card."""
    status_emoji = {
        "locked": "🔒",
        "escrow_pending": "⏳",
        "escrow_ok": "✅",
        "fiat_pending": "💳",
        "fiat_confirm": "📸",
        "release_pending": "🔓",
        "completed": "🎉",
        "timeout": "⏰",
        "dispute": "⚠️",
        "refunded": "↩️"
    }.get(trade.status.value, "📋")
    
    card = f"""
{status_emoji} <b>Trade #{trade.id}</b>
Amount: {trade.usdt_gross} USDT
Status: {trade.status.value.replace('_', ' ').title()}
Created: {trade.created_at.strftime('%Y-%m-%d %H:%M')}
"""
    
    if trade.status.value == "completed":
        fee_payer_text = "Buyer" if trade.fee_payer == "buyer" else "Seller"
        card += f"""
Fee: {trade.fee_amount_usdt} USDT (paid by {fee_payer_text})
Net: {trade.usdt_net} USDT
"""
    
    return card.strip()

def sanitize_text(text: str, max_length: int = 1000) -> str:
    """Sanitize text for safe display."""
    if not text:
        return ""
    
    # Remove HTML tags
    import re
    text = re.sub(r'<[^>]+>', '', text)
    
    # Truncate if too long
    if len(text) > max_length:
        text = text[:max_length-3] + "..."
    
    return text.strip()
