"""Order management business logic."""

from decimal import Decimal
from typing import Optional, Tuple
from datetime import datetime

from data.repo import OrderRepository, UserRepository, AuditRepository
from data.models import Order, User
from core.state import OrderSide, FiatCurrency, OrderStatus, OrderStateMachine
from core.timeutil import now, get_lock_expiry, get_order_expiry
from utils.env import Config
from utils.logging import log_order_event
from utils.crypto import crypto_manager

def create_order(
    tg_id: int,
    side: OrderSide,
    fiat_ccy: FiatCurrency,
    amount_usdt: Optional[Decimal],
    amount_fiat: Optional[Decimal],
    fixed_price: Optional[Decimal],
    proof_file_id: Optional[str] = None,
    proof_note: Optional[str] = None
) -> Order:
    """Create a new order with validation."""
    # Validate inputs
    if amount_usdt is not None:
        if amount_usdt < Config.MIN_USDT or amount_usdt > Config.MAX_USDT:
            raise ValueError(f"USDT amount must be between {Config.MIN_USDT} and {Config.MAX_USDT}")
    
    if fixed_price is not None and fixed_price <= 0:
        raise ValueError("Price must be positive")
    
    # Get or create user
    user = UserRepository.get_or_create(tg_id)
    
    # Create order
    order = OrderRepository.create_order(
        creator_id=user.id,
        side=side,
        fiat_ccy=fiat_ccy,
        amount_usdt=amount_usdt,
        amount_fiat=amount_fiat,
        fixed_price=fixed_price,
        proof_file_id=proof_file_id,
        proof_note=proof_note
    )
    
    # Log action
    AuditRepository.log_action(
        user_id=user.id,
        entity_type="order",
        entity_id=order.id,
        action="created",
        details={
            "side": side.value,
            "fiat_ccy": fiat_ccy.value,
            "amount_usdt": str(amount_usdt) if amount_usdt else None,
            "amount_fiat": str(amount_fiat) if amount_fiat else None,
            "fixed_price": str(fixed_price) if fixed_price else None,
            "has_proof": bool(proof_file_id or proof_note)
        }
    )
    
    log_order_event(order.id, "created", {"creator_tg_id": tg_id})
    
    return order

def submit_for_review(order_id: int, tg_id: int) -> Order:
    """Submit order for admin review."""
    # Get order and user
    order = OrderRepository.get_by_id(order_id)
    if not order:
        raise ValueError("Order not found")
    
    user = UserRepository.get_by_tg_id(tg_id)
    if not user or user.id != order.creator_id:
        raise ValueError("Not authorized to submit this order")
    
    # Validate state transition
    OrderStateMachine.validate_transition(order.status, OrderStatus.PENDING_ADMIN_REVIEW)
    
    # Update status
    OrderRepository.update_status(order_id, OrderStatus.PENDING_ADMIN_REVIEW)
    order.status = OrderStatus.PENDING_ADMIN_REVIEW
    
    # Log action
    AuditRepository.log_action(
        user_id=user.id,
        entity_type="order",
        entity_id=order_id,
        action="submitted_for_review",
        details={"status": order.status.value}
    )
    
    log_order_event(order_id, "submitted_for_review", {"creator_tg_id": tg_id})
    
    return order

def approve_order(order_id: int, admin_tg_id: int) -> Order:
    """Approve order by admin."""
    # Get order
    order = OrderRepository.get_by_id(order_id)
    if not order:
        raise ValueError("Order not found")
    
    # Validate state transition
    OrderStateMachine.validate_transition(order.status, OrderStatus.APPROVED)
    
    # Generate escrow address for this order
    try:
        escrow_address, escrow_private_key = crypto_manager.generate_order_address(order_id)
        OrderRepository.set_escrow_address(order_id, escrow_address, escrow_private_key)
    except Exception as e:
        raise ValueError(f"Failed to generate escrow address: {str(e)}")
    
    # Update status
    OrderRepository.update_status(order_id, OrderStatus.APPROVED)
    order.status = OrderStatus.APPROVED
    order.escrow_address = escrow_address
    
    # Log action
    AuditRepository.log_action(
        user_id=None,  # Admin action
        entity_type="order",
        entity_id=order_id,
        action="approved",
        details={
            "admin_tg_id": admin_tg_id,
            "escrow_address": escrow_address,
            "status": order.status.value
        }
    )
    
    log_order_event(order_id, "approved", {"admin_tg_id": admin_tg_id, "escrow_address": escrow_address})
    
    return order

def decline_order(order_id: int, admin_tg_id: int, reason: str) -> Order:
    """Decline order by admin."""
    # Get order
    order = OrderRepository.get_by_id(order_id)
    if not order:
        raise ValueError("Order not found")
    
    # Validate state transition
    OrderStateMachine.validate_transition(order.status, OrderStatus.CANCELLED)
    
    # Update status
    OrderRepository.update_status(order_id, OrderStatus.CANCELLED)
    order.status = OrderStatus.CANCELLED
    
    # Log action
    AuditRepository.log_action(
        user_id=None,  # Admin action
        entity_type="order",
        entity_id=order_id,
        action="declined",
        details={
            "admin_tg_id": admin_tg_id,
            "reason": reason,
            "status": order.status.value
        }
    )
    
    log_order_event(order_id, "declined", {"admin_tg_id": admin_tg_id, "reason": reason})
    
    return order

def post_to_channel(order_id: int) -> Order:
    """Post order to channel (mark as listed)."""
    # Get order
    order = OrderRepository.get_by_id(order_id)
    if not order:
        raise ValueError("Order not found")
    
    # Validate state transition
    OrderStateMachine.validate_transition(order.status, OrderStatus.LISTED)
    
    # Update status
    OrderRepository.update_status(order_id, OrderStatus.LISTED)
    order.status = OrderStatus.LISTED
    
    # Log action
    AuditRepository.log_action(
        user_id=None,  # System action
        entity_type="order",
        entity_id=order_id,
        action="posted_to_channel",
        details={"status": order.status.value}
    )
    
    log_order_event(order_id, "posted_to_channel")
    
    return order

def lock_order(order_id: int, claimant_tg_id: int) -> Tuple[bool, Optional[str]]:
    """Atomically lock order for a claimant."""
    # Get order and claimant
    order = OrderRepository.get_by_id(order_id)
    if not order:
        return False, "Order not found"
    
    claimant = UserRepository.get_by_tg_id(claimant_tg_id)
    if not claimant:
        return False, "Claimant not found"
    
    # Check if order is available for locking
    if order.status != OrderStatus.LISTED:
        return False, f"Order is not available (status: {order.status.value})"
    
    if order.creator_id == claimant.id:
        return False, "Cannot claim your own order"
    
    # Attempt to lock
    lock_until = get_lock_expiry()
    success = OrderRepository.lock_order(order_id, claimant.id, lock_until)
    
    if success:
        # Log action
        AuditRepository.log_action(
            user_id=claimant.id,
            entity_type="order",
            entity_id=order_id,
            action="locked",
            details={
                "claimant_tg_id": claimant_tg_id,
                "locked_until": lock_until.isoformat()
            }
        )
        
        log_order_event(order_id, "locked", {"claimant_tg_id": claimant_tg_id})
        return True, None
    else:
        return False, "Order is already locked or no longer available"

def unlock_expired_orders() -> int:
    """Unlock orders that have expired."""
    count = OrderRepository.unlock_expired_orders()
    if count > 0:
        AuditRepository.log_action(
            user_id=None,
            entity_type="system",
            entity_id=0,
            action="unlocked_expired_orders",
            details={"count": count}
        )
    return count

def cancel_order(order_id: int, tg_id: int) -> Order:
    """Cancel order by creator."""
    # Get order and user
    order = OrderRepository.get_by_id(order_id)
    if not order:
        raise ValueError("Order not found")
    
    user = UserRepository.get_by_tg_id(tg_id)
    if not user or user.id != order.creator_id:
        raise ValueError("Not authorized to cancel this order")
    
    # Check if order can be cancelled
    if order.status in [OrderStatus.LOCKED, OrderStatus.FILLED]:
        raise ValueError("Cannot cancel order that is locked or filled")
    
    # Validate state transition
    OrderStateMachine.validate_transition(order.status, OrderStatus.CANCELLED)
    
    # Update status
    OrderRepository.update_status(order_id, OrderStatus.CANCELLED)
    order.status = OrderStatus.CANCELLED
    
    # Log action
    AuditRepository.log_action(
        user_id=user.id,
        entity_type="order",
        entity_id=order_id,
        action="cancelled",
        details={"status": order.status.value}
    )
    
    log_order_event(order_id, "cancelled", {"creator_tg_id": tg_id})
    
    return order

def get_pending_orders() -> list[Order]:
    """Get orders pending admin review."""
    return OrderRepository.get_by_status(OrderStatus.PENDING_ADMIN_REVIEW)

def get_user_orders(tg_id: int) -> list[Order]:
    """Get orders by user."""
    user = UserRepository.get_by_tg_id(tg_id)
    if not user:
        return []
    
    return OrderRepository.get_by_creator(user.id)

def get_order_summary(order: Order) -> str:
    """Get human-readable order summary."""
    side_text = "SELL" if order.side.value == "SELL_USDT" else "BUY"
    amount_text = f"{order.amount_usdt} USDT" if order.amount_usdt else "Variable"
    price_text = f"@{order.fixed_price} {order.fiat_ccy.value}" if order.fixed_price else "Market"
    
    return f"Order #{order.id}: {side_text} {amount_text} - {price_text} - {order.status.value}"
