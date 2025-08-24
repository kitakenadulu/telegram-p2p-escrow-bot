"""Proof file handling and management."""

from typing import Optional
from telegram import Update
from telegram.ext import ContextTypes, MessageHandler, filters
from telegram.constants import ParseMode

from core.trades import set_fiat_proof
from core.hygiene import create_back_button
from utils.logging import log_action

async def handle_proof_upload(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle proof file uploads."""
    user = update.effective_user
    message = update.message
    
    # Check if user is in a trade that needs proof
    from data.repo import TradeRepository, UserRepository
    user_obj = UserRepository.get_by_tg_id(user.id)
    if not user_obj:
        await message.reply_text("User not found.")
        return
    
    # Get user's active trades
    trades = TradeRepository.get_by_user(user_obj.id)
    active_trades = [t for t in trades if t.status.value in ['fiat_pending', 'escrow_pending']]
    
    if not active_trades:
        await message.reply_text(
            "No active trades requiring proof upload.",
            reply_markup=create_back_button("main_menu")
        )
        return
    
    # Handle different types of proof
    file_id = None
    if message.photo:
        file_id = message.photo[-1].file_id
        proof_type = "photo"
    elif message.document:
        file_id = message.document.file_id
        proof_type = "document"
    elif message.text:
        # Text proof
        proof_text = message.text[:500]  # Limit length
        await handle_text_proof(update, context, proof_text)
        return
    else:
        await message.reply_text("Please upload a photo, document, or send text as proof.")
        return
    
    # Show trade selection if multiple active trades
    if len(active_trades) == 1:
        trade = active_trades[0]
        await upload_proof_for_trade(update, context, trade.id, file_id, proof_type)
    else:
        await show_trade_selection(update, context, active_trades, file_id, proof_type)

async def handle_text_proof(update: Update, context: ContextTypes.DEFAULT_TYPE, proof_text: str) -> None:
    """Handle text-based proof."""
    user = update.effective_user
    
    # For now, just acknowledge the text proof
    await update.message.reply_text(
        f"Text proof received: {proof_text[:100]}...\n\n"
        "Please contact admin for manual verification.",
        reply_markup=create_back_button("main_menu")
    )
    
    log_action("text_proof_uploaded", user_id=user.id, details={"proof_length": len(proof_text)})

async def show_trade_selection(update: Update, context: ContextTypes.DEFAULT_TYPE, trades, file_id: str, proof_type: str) -> None:
    """Show trade selection for proof upload."""
    from core.hygiene import create_inline_keyboard, format_trade_card
    
    text = "Select trade for proof upload:\n\n"
    keyboard_buttons = []
    
    for trade in trades:
        text += f"{format_trade_card(trade)}\n\n"
        keyboard_buttons.append([
            {"text": f"Upload for Trade #{trade.id}", "callback_data": f"proof_trade_{trade.id}_{file_id}_{proof_type}"}
        ])
    
    keyboard_buttons.append([{"text": "⬅️ Back", "callback_data": "main_menu"}])
    keyboard = create_inline_keyboard(keyboard_buttons)
    
    await update.message.reply_text(
        text=text,
        reply_markup=keyboard,
        parse_mode=ParseMode.HTML
    )

async def upload_proof_for_trade(update: Update, context: ContextTypes.DEFAULT_TYPE, trade_id: int, file_id: str, proof_type: str) -> None:
    """Upload proof for specific trade."""
    user = update.effective_user
    
    try:
        trade = set_fiat_proof(trade_id, file_id, user.id)
        
        success_text = f"""
✅ <b>Proof Uploaded Successfully!</b>

Trade #{trade_id}
Proof Type: {proof_type.title()}

Trade status updated to: {trade.status.value.replace('_', ' ').title()}

Admin will review and proceed with the trade.
"""
        
        await update.message.reply_text(
            text=success_text,
            reply_markup=create_back_button("main_menu"),
            parse_mode=ParseMode.HTML
        )
        
    except Exception as e:
        error_text = f"❌ Error uploading proof: {str(e)}"
        await update.message.reply_text(
            text=error_text,
            reply_markup=create_back_button("main_menu")
        )

async def handle_proof_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle proof upload callbacks."""
    query = update.callback_query
    await query.answer()
    
    data = query.data
    if not data.startswith("proof_trade_"):
        return
    
    # Parse callback data: proof_trade_{trade_id}_{file_id}_{proof_type}
    parts = data.split("_")
    if len(parts) < 5:
        await query.edit_message_text("Invalid proof callback data.")
        return
    
    trade_id = int(parts[2])
    file_id = parts[3]
    proof_type = parts[4]
    
    await upload_proof_for_trade(update, context, trade_id, file_id, proof_type)

def get_proof_handlers():
    """Get proof handlers."""
    return [
        MessageHandler(filters.PHOTO | filters.Document.ALL | filters.TEXT, handle_proof_upload),
        # Note: CallbackQueryHandler for proof callbacks is handled in customer.py
    ]
