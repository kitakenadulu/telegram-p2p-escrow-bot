"""Trade management business logic."""

from decimal import Decimal
from typing import Optional, Tuple
from datetime import datetime

from data.repo import TradeRepository, OrderRepository, UserRepository, AuditRepository
from data.models import Trade, Order
from core.state import OrderSide, TradeStatus, TradeStateMachine
from utils.env import Config
from utils.logging import log_trade_event

def start_from_order(order_id: int, claimant_tg_id: int) -> Trade:
    """Start a trade from a locked order."""
    # Get order and claimant
    order = OrderRepository.get_by_id(order_id)
    if not order:
        raise ValueError("Order not found")
    
    claimant = UserRepository.get_by_tg_id(claimant_tg_id)
    if not claimant:
        raise ValueError("Claimant not found")
    
    # Check if order is locked by this claimant
    if order.status != OrderStatus.LOCKED or order.locked_by_user_id != claimant.id:
        raise ValueError("Order is not locked by this user")
    
    # Check if trade already exists
    existing_trade = TradeRepository.get_by_order_id(order_id)
    if existing_trade:
        raise ValueError("Trade already exists for this order")
    
    # Determine buyer and seller
    if order.side == OrderSide.SELL_USDT:
        # Order creator is selling USDT, claimant is buying
        seller_id = order.creator_id
        buyer_id = claimant.id
        fee_payer = "seller"  # Seller initiated the order
    else:
        # Order creator is buying USDT, claimant is selling
        buyer_id = order.creator_id
        seller_id = claimant.id
        fee_payer = "buyer"  # Buyer initiated the order
    
    # Calculate amounts based on fee payer
    usdt_gross = order.amount_usdt or Decimal('0')
    
    if fee_payer == "buyer":
        # Buyer pays fee: they need to send extra USDT to cover the fee
        fee_amount_usdt, _ = compute_fee(usdt_gross, Config.PLATFORM_FEE_BPS)
        usdt_net = usdt_gross  # Buyer receives the exact amount they wanted
        usdt_gross_with_fee = usdt_gross + fee_amount_usdt  # Total USDT to be sent
    else:  # fee_payer == "seller"
        # Seller pays fee: they send the gross amount, buyer receives net
        fee_amount_usdt, usdt_net = compute_fee(usdt_gross, Config.PLATFORM_FEE_BPS)
        usdt_gross_with_fee = usdt_gross  # Total USDT to be sent
    
    # Create trade
    trade = TradeRepository.create_trade(
        order_id=order_id,
        buyer_id=buyer_id,
        seller_id=seller_id,
        usdt_gross=usdt_gross_with_fee,  # Total USDT amount in escrow
        usdt_net=usdt_net,  # Amount buyer will receive
        fee_payer=fee_payer
    )
    
    # Log action
    AuditRepository.log_action(
        user_id=claimant.id,
        entity_type="trade",
        entity_id=trade.id,
        action="started",
        details={
            "order_id": order_id,
            "buyer_id": buyer_id,
            "seller_id": seller_id,
            "usdt_gross": str(usdt_gross_with_fee),
            "usdt_net": str(usdt_net),
            "fee_payer": fee_payer,
            "fee_amount_usdt": str(fee_amount_usdt)
        }
    )
    
    log_trade_event(trade.id, "started", {
        "claimant_tg_id": claimant_tg_id,
        "fee_payer": fee_payer,
        "fee_amount_usdt": str(fee_amount_usdt)
    })
    
    return trade

def compute_fee(usdt_gross: Decimal, fee_bps: int = None) -> Tuple[Decimal, Decimal]:
    """Compute fee and net amount."""
    if fee_bps is None:
        fee_bps = Config.PLATFORM_FEE_BPS
    
    fee_amount_usdt = (usdt_gross * fee_bps) / Decimal('10000')
    usdt_net = usdt_gross - fee_amount_usdt
    
    return fee_amount_usdt, usdt_net

def set_escrow_received(trade_id: int, escrow_txid: str, admin_tg_id: int) -> Trade:
    """Mark escrow as received."""
    # Get trade
    trade = TradeRepository.get_by_id(trade_id)
    if not trade:
        raise ValueError("Trade not found")
    
    # Validate state transition
    TradeStateMachine.validate_transition(trade.status, TradeStatus.ESCROW_OK)
    
    # Update trade
    TradeRepository.update_status(trade_id, TradeStatus.ESCROW_OK)
    TradeRepository.set_escrow_received(trade_id, escrow_txid)
    trade.status = TradeStatus.ESCROW_OK
    trade.escrow_txid = escrow_txid
    
    # Log action
    AuditRepository.log_action(
        user_id=None,  # Admin action
        entity_type="trade",
        entity_id=trade_id,
        action="escrow_received",
        details={"admin_tg_id": admin_tg_id, "escrow_txid": escrow_txid}
    )
    
    log_trade_event(trade_id, "escrow_received", {"admin_tg_id": admin_tg_id, "escrow_txid": escrow_txid})
    
    return trade

def set_fiat_proof(trade_id: int, fiat_proof_file_id: str, user_tg_id: int) -> Trade:
    """Set fiat payment proof."""
    # Get trade
    trade = TradeRepository.get_by_id(trade_id)
    if not trade:
        raise ValueError("Trade not found")
    
    # Get user
    user = UserRepository.get_by_tg_id(user_tg_id)
    if not user:
        raise ValueError("User not found")
    
    # Check if user is part of this trade
    if user.id not in [trade.buyer_id, trade.seller_id]:
        raise ValueError("Not authorized")
    
    # Validate state transition
    TradeStateMachine.validate_transition(trade.status, TradeStatus.FIAT_CONFIRM)
    
    # Update trade
    TradeRepository.update_status(trade_id, TradeStatus.FIAT_CONFIRM)
    TradeRepository.set_fiat_proof(trade_id, fiat_proof_file_id)
    trade.status = TradeStatus.FIAT_CONFIRM
    trade.fiat_proof_file_id = fiat_proof_file_id
    
    # Log action
    AuditRepository.log_action(
        user_id=user.id,
        entity_type="trade",
        entity_id=trade_id,
        action="fiat_proof_uploaded",
        details={"fiat_proof_file_id": fiat_proof_file_id}
    )
    
    log_trade_event(trade_id, "fiat_proof_uploaded", {"user_tg_id": user_tg_id})
    
    return trade

def release_escrow(trade_id: int, release_txid: str, fee_sweep_txid: Optional[str] = None, admin_tg_id: int = None) -> Trade:
    """Release escrow to buyer with fee calculation."""
    # Get trade
    trade = TradeRepository.get_by_id(trade_id)
    if not trade:
        raise ValueError("Trade not found")
    
    # Validate state transition
    TradeStateMachine.validate_transition(trade.status, TradeStatus.COMPLETED)
    
    # Calculate fee based on fee payer
    if trade.fee_payer == "buyer":
        # Buyer pays fee: fee is already included in usdt_gross
        # usdt_gross = desired_amount + fee
        # usdt_net = desired_amount
        fee_amount_usdt = trade.usdt_gross - trade.usdt_net
    else:  # fee_payer == "seller"
        # Seller pays fee: fee is deducted from usdt_gross
        # usdt_gross = total amount sent
        # usdt_net = usdt_gross - fee
        fee_amount_usdt = trade.usdt_gross - trade.usdt_net
    
    # Update trade with fee info and completion
    TradeRepository.update_fee_info(trade_id, fee_amount_usdt)
    TradeRepository.update_status(trade_id, TradeStatus.COMPLETED)
    TradeRepository.set_release_info(trade_id, release_txid, fee_sweep_txid)
    
    # Update trade object
    trade.fee_amount_usdt = fee_amount_usdt
    trade.status = TradeStatus.COMPLETED
    trade.release_txid = release_txid
    trade.fee_sweep_txid = fee_sweep_txid
    
    # Mark order as filled
    OrderRepository.update_status(trade.order_id, OrderStatus.FILLED)
    
    # Log action
    AuditRepository.log_action(
        user_id=None,  # Admin action
        entity_type="trade",
        entity_id=trade_id,
        action="escrow_released",
        details={
            "admin_tg_id": admin_tg_id,
            "release_txid": release_txid,
            "fee_sweep_txid": fee_sweep_txid,
            "fee_amount_usdt": str(fee_amount_usdt),
            "usdt_net": str(trade.usdt_net),
            "fee_payer": trade.fee_payer
        }
    )
    
    log_trade_event(trade_id, "escrow_released", {
        "admin_tg_id": admin_tg_id,
        "fee_amount_usdt": str(fee_amount_usdt),
        "usdt_net": str(trade.usdt_net),
        "fee_payer": trade.fee_payer
    })
    
    return trade

def set_dispute(trade_id: int, admin_tg_id: int, reason: str) -> Trade:
    """Set trade to dispute status."""
    # Get trade
    trade = TradeRepository.get_by_id(trade_id)
    if not trade:
        raise ValueError("Trade not found")
    
    # Validate state transition
    TradeStateMachine.validate_transition(trade.status, TradeStatus.DISPUTE)
    
    # Update trade
    TradeRepository.update_status(trade_id, TradeStatus.DISPUTE)
    trade.status = TradeStatus.DISPUTE
    
    # Log action
    AuditRepository.log_action(
        user_id=None,  # Admin action
        entity_type="trade",
        entity_id=trade_id,
        action="dispute_set",
        details={"admin_tg_id": admin_tg_id, "reason": reason}
    )
    
    log_trade_event(trade_id, "dispute_set", {"admin_tg_id": admin_tg_id, "reason": reason})
    
    return trade

def resolve_dispute(trade_id: int, resolution: TradeStatus, admin_tg_id: int, notes: str = None) -> Trade:
    """Resolve dispute with final decision."""
    # Get trade
    trade = TradeRepository.get_by_id(trade_id)
    if not trade:
        raise ValueError("Trade not found")
    
    if trade.status != TradeStatus.DISPUTE:
        raise ValueError("Trade is not in dispute")
    
    if resolution not in [TradeStatus.COMPLETED, TradeStatus.REFUNDED]:
        raise ValueError("Invalid resolution status")
    
    # Validate state transition
    TradeStateMachine.validate_transition(trade.status, resolution)
    
    # Update trade
    TradeRepository.update_status(trade_id, resolution)
    trade.status = resolution
    
    # If completed, calculate fee and update order
    if resolution == TradeStatus.COMPLETED:
        fee_amount_usdt, usdt_net = compute_fee(trade.usdt_gross, trade.fee_bps)
        TradeRepository.update_fee_info(trade_id, fee_amount_usdt)
        trade.fee_amount_usdt = fee_amount_usdt
        trade.usdt_net = usdt_net
        OrderRepository.update_status(trade.order_id, OrderStatus.FILLED)
    
    # Log action
    AuditRepository.log_action(
        user_id=None,  # Admin action
        entity_type="trade",
        entity_id=trade_id,
        action="dispute_resolved",
        details={
            "admin_tg_id": admin_tg_id,
            "resolution": resolution.value,
            "notes": notes
        }
    )
    
    log_trade_event(trade_id, "dispute_resolved", {
        "admin_tg_id": admin_tg_id,
        "resolution": resolution.value
    })
    
    return trade

def get_user_trades(tg_id: int) -> list[Trade]:
    """Get trades for a user."""
    user = UserRepository.get_by_tg_id(tg_id)
    if not user:
        return []
    
    return TradeRepository.get_by_user(user.id)

def get_trade_summary(trade: Trade) -> str:
    """Get formatted trade summary."""
    status_text = trade.status.value.replace('_', ' ').title()
    amount_text = f"{trade.usdt_gross} USDT"
    
    if trade.status == TradeStatus.COMPLETED:
        fee_text = f" (Fee: {trade.fee_amount_usdt} USDT, Net: {trade.usdt_net} USDT)"
    else:
        fee_text = ""
    
    return f"Trade #{trade.id}: {amount_text} - {status_text}{fee_text}"

def get_trade_details(trade: Trade) -> dict:
    """Get detailed trade information."""
    return {
        "trade_id": trade.id,
        "order_id": trade.order_id,
        "status": trade.status.value,
        "usdt_gross": str(trade.usdt_gross),
        "fee_amount_usdt": str(trade.fee_amount_usdt),
        "usdt_net": str(trade.usdt_net),
        "escrow_txid": trade.escrow_txid,
        "release_txid": trade.release_txid,
        "created_at": trade.created_at.isoformat(),
        "updated_at": trade.updated_at.isoformat()
    }
