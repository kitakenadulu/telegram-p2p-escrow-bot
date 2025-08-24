#!/usr/bin/env python3
"""
Simple Demo Escrow Bot
Works without blockchain dependencies
"""

import os
import asyncio
from datetime import datetime
from decimal import Decimal
from typing import Dict, Any

from telegram import Update, InlineKeyboardMarkup, InlineKeyboardButton
from telegram.ext import Application, CommandHandler, CallbackQueryHandler, MessageHandler, filters, ContextTypes, ConversationHandler
from telegram.constants import ParseMode
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Conversation states
CHOOSING_SIDE, CHOOSING_FIAT, ENTERING_AMOUNT, ENTERING_PRICE, CONFIRMING_ORDER = range(5)

class SimpleEscrowBot:
    def __init__(self):
        self.bot_token = os.getenv('BOT_TOKEN')
        self.admins = [int(x.strip()) for x in os.getenv('ADMINS', '').split(',') if x.strip()]
        
        if not self.bot_token:
            raise ValueError("BOT_TOKEN not found in .env file")
        
        # Simple in-memory storage
        self.orders: Dict[int, Dict[str, Any]] = {}
        self.order_counter = 1
        
    async def start_command(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        """Handle /start command."""
        user = update.effective_user
        welcome_text = f"""
🤖 <b>Welcome to Simple Escrow Bot!</b>

Hi {user.first_name}! This is a demo version of the escrow bot.

<b>Features:</b>
• Create SELL/BUY USDT orders
• Intention-based fee system
• Simulated escrow addresses
• Order management

<b>Commands:</b>
• /start - Start the bot
• /create - Create new order
• /orders - View your orders
• /help - Show help

💡 <i>This is a demo - no real transactions</i>
"""
        
        keyboard = [
            [InlineKeyboardButton("📝 Create Order", callback_data="create")],
            [InlineKeyboardButton("📋 My Orders", callback_data="orders")],
            [InlineKeyboardButton("❓ Help", callback_data="help")]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        await update.message.reply_text(
            welcome_text,
            parse_mode=ParseMode.HTML,
            reply_markup=reply_markup
        )
    
    async def help_command(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        """Handle /help command."""
        help_text = """
📚 <b>Simple Escrow Bot Help</b>

<b>How it works:</b>
1. Create an order (SELL or BUY USDT)
2. Set amount and price
3. Order gets created with simulated escrow
4. Fee is calculated based on order type

<b>Fee System:</b>
• SELL orders: Seller pays 1% fee
• BUY orders: Buyer pays 1% fee
• Fee is based on who initiated the order

<b>Commands:</b>
• /start - Start the bot
• /create - Create new order
• /orders - View your orders
• /help - This help message

💡 <i>This is a demo - all transactions are simulated</i>
"""
        await update.message.reply_text(help_text, parse_mode=ParseMode.HTML)
    
    async def button_handler(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        """Handle button callbacks."""
        query = update.callback_query
        await query.answer()
        
        if query.data == "create":
            await self.start_create_order(update, context)
        elif query.data == "orders":
            await self.show_my_orders(update, context)
        elif query.data == "help":
            await self.help_command(update, context)
        elif query.data == "sell_usdt":
            await self.choose_fiat(update, context, "SELL_USDT")
        elif query.data == "buy_usdt":
            await self.choose_fiat(update, context, "BUY_USDT")
        elif query.data.startswith("fiat_"):
            fiat = query.data.split("_")[1]
            await self.enter_amount(update, context, fiat)
        elif query.data == "back":
            await self.start_command(update, context)
    
    async def start_create_order(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
        """Start order creation process."""
        keyboard = [
            [
                InlineKeyboardButton("💰 SELL USDT", callback_data="sell_usdt"),
                InlineKeyboardButton("💸 BUY USDT", callback_data="buy_usdt")
            ],
            [InlineKeyboardButton("⬅️ Back", callback_data="back")]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        text = "Choose order type:"
        await update.callback_query.edit_message_text(text, reply_markup=reply_markup)
        return CHOOSING_SIDE
    
    async def choose_fiat(self, update: Update, context: ContextTypes.DEFAULT_TYPE, side: str) -> int:
        """Choose fiat currency."""
        context.user_data['side'] = side
        
        keyboard = [
            [
                InlineKeyboardButton("🇲🇾 MYR", callback_data="fiat_MYR"),
                InlineKeyboardButton("🇹🇭 THB", callback_data="fiat_THB")
            ],
            [InlineKeyboardButton("⬅️ Back", callback_data="back")]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        text = f"Choose fiat currency for {side.replace('_', ' ')}:"
        await update.callback_query.edit_message_text(text, reply_markup=reply_markup)
        return CHOOSING_FIAT
    
    async def enter_amount(self, update: Update, context: ContextTypes.DEFAULT_TYPE, fiat: str) -> int:
        """Enter USDT amount."""
        context.user_data['fiat'] = fiat
        
        text = f"Enter USDT amount (10-10000):"
        await update.callback_query.edit_message_text(text)
        return ENTERING_AMOUNT
    
    async def handle_amount(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
        """Handle amount input."""
        try:
            amount = Decimal(update.message.text)
            if amount < 10 or amount > 10000:
                await update.message.reply_text("Amount must be between 10 and 10000 USDT")
                return ENTERING_AMOUNT
            
            context.user_data['amount'] = amount
            text = f"Enter price in {context.user_data['fiat']} per USDT:"
            await update.message.reply_text(text)
            return ENTERING_PRICE
        except ValueError:
            await update.message.reply_text("Please enter a valid number")
            return ENTERING_AMOUNT
    
    async def handle_price(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
        """Handle price input."""
        try:
            price = Decimal(update.message.text)
            if price <= 0:
                await update.message.reply_text("Price must be greater than 0")
                return ENTERING_PRICE
            
            context.user_data['price'] = price
            
            # Show order summary
            side = context.user_data['side']
            fiat = context.user_data['fiat']
            amount = context.user_data['amount']
            price = context.user_data['price']
            
            fee_payer = "Seller" if side == "SELL_USDT" else "Buyer"
            fee_amount = amount * Decimal('0.01')  # 1%
            
            summary = f"""
📋 <b>Order Summary</b>

Type: {side.replace('_', ' ')}
Amount: {amount} USDT
Price: {price} {fiat} per USDT
Total: {amount * price} {fiat}

Fee: {fee_amount} USDT (paid by {fee_payer})

Is this correct?
"""
            
            keyboard = [
                [
                    InlineKeyboardButton("✅ Confirm", callback_data="confirm_order"),
                    InlineKeyboardButton("❌ Cancel", callback_data="cancel_order")
                ]
            ]
            reply_markup = InlineKeyboardMarkup(keyboard)
            
            await update.message.reply_text(summary, parse_mode=ParseMode.HTML, reply_markup=reply_markup)
            return CONFIRMING_ORDER
        except ValueError:
            await update.message.reply_text("Please enter a valid price")
            return ENTERING_PRICE
    
    async def confirm_order(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
        """Confirm and create order."""
        query = update.callback_query
        await query.answer()
        
        # Create order
        order_id = self.order_counter
        self.order_counter += 1
        
        order = {
            'id': order_id,
            'creator_id': update.effective_user.id,
            'creator_name': update.effective_user.first_name,
            'side': context.user_data['side'],
            'fiat': context.user_data['fiat'],
            'amount': context.user_data['amount'],
            'price': context.user_data['price'],
            'status': 'pending',
            'created_at': datetime.now(),
            'escrow_address': f"TRdemo{order_id}address123456789"
        }
        
        self.orders[order_id] = order
        
        # Show success message
        success_text = f"""
✅ <b>Order Created Successfully!</b>

Order #{order_id}
Type: {order['side'].replace('_', ' ')}
Amount: {order['amount']} USDT
Price: {order['price']} {order['fiat']} per USDT

Escrow Address: <code>{order['escrow_address']}</code>

Your order has been created!
"""
        
        keyboard = [
            [InlineKeyboardButton("📋 View My Orders", callback_data="orders")],
            [InlineKeyboardButton("🏠 Home", callback_data="back")]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        await query.edit_message_text(success_text, parse_mode=ParseMode.HTML, reply_markup=reply_markup)
        return ConversationHandler.END
    
    async def show_my_orders(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        """Show user's orders."""
        user_id = update.effective_user.id
        user_orders = [order for order in self.orders.values() if order['creator_id'] == user_id]
        
        if not user_orders:
            text = "You don't have any orders yet."
            keyboard = [[InlineKeyboardButton("⬅️ Back", callback_data="back")]]
            reply_markup = InlineKeyboardMarkup(keyboard)
            await update.callback_query.edit_message_text(text, reply_markup=reply_markup)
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
        
        keyboard = [[InlineKeyboardButton("⬅️ Back", callback_data="back")]]
        reply_markup = InlineKeyboardMarkup(keyboard)
        await update.callback_query.edit_message_text(text, parse_mode=ParseMode.HTML, reply_markup=reply_markup)
    
    async def cancel_order(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
        """Cancel order creation."""
        query = update.callback_query
        await query.answer()
        
        text = "❌ Order creation cancelled."
        keyboard = [[InlineKeyboardButton("🏠 Home", callback_data="back")]]
        reply_markup = InlineKeyboardMarkup(keyboard)
        await query.edit_message_text(text, reply_markup=reply_markup)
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
            entry_points=[CallbackQueryHandler(self.start_create_order, pattern="^create$")],
            states={
                CHOOSING_SIDE: [CallbackQueryHandler(self.choose_fiat, pattern="^(sell_usdt|buy_usdt)$")],
                CHOOSING_FIAT: [CallbackQueryHandler(self.enter_amount, pattern="^fiat_")],
                ENTERING_AMOUNT: [MessageHandler(filters.TEXT & ~filters.COMMAND, self.handle_amount)],
                ENTERING_PRICE: [MessageHandler(filters.TEXT & ~filters.COMMAND, self.handle_price)],
                CONFIRMING_ORDER: [CallbackQueryHandler(self.confirm_order, pattern="^confirm_order$")]
            },
            fallbacks=[CallbackQueryHandler(self.cancel_order, pattern="^cancel_order$")]
        )
        application.add_handler(conv_handler)
        
        # Button handler
        application.add_handler(CallbackQueryHandler(self.button_handler))
        
        # Start the bot
        print("🤖 Simple Escrow Bot starting...")
        print("📱 Send /start to your bot to begin")
        application.run_polling()

if __name__ == "__main__":
    try:
        bot = SimpleEscrowBot()
        bot.run()
    except Exception as e:
        print(f"❌ Error starting bot: {e}")
        print("💡 Make sure you have a valid BOT_TOKEN in your .env file")
