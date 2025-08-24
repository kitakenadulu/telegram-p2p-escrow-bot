"""State machine definitions for orders and trades."""

from enum import Enum
from typing import List, Dict, Any

class OrderSide(Enum):
    """Order side enumeration."""
    SELL_USDT = "SELL_USDT"
    BUY_USDT = "BUY_USDT"

class FiatCurrency(Enum):
    """Fiat currency enumeration."""
    MYR = "MYR"
    THB = "THB"

class OrderStatus(Enum):
    """Order status enumeration."""
    DRAFT = "draft"
    PENDING_ADMIN_REVIEW = "pending_admin_review"
    APPROVED = "approved"
    LISTED = "listed"
    LOCKED = "locked"
    FILLED = "filled"
    CANCELLED = "cancelled"
    EXPIRED = "expired"

class TradeStatus(Enum):
    """Trade status enumeration."""
    LOCKED = "locked"
    ESCROW_PENDING = "escrow_pending"
    ESCROW_OK = "escrow_ok"
    FIAT_PENDING = "fiat_pending"
    FIAT_CONFIRM = "fiat_confirm"
    RELEASE_PENDING = "release_pending"
    COMPLETED = "completed"
    TIMEOUT = "timeout"
    DISPUTE = "dispute"
    REFUNDED = "refunded"

class OrderStateMachine:
    """Order state machine with validation."""
    
    VALID_TRANSITIONS = {
        OrderStatus.DRAFT: [OrderStatus.PENDING_ADMIN_REVIEW],
        OrderStatus.PENDING_ADMIN_REVIEW: [OrderStatus.APPROVED, OrderStatus.CANCELLED],
        OrderStatus.APPROVED: [OrderStatus.LISTED, OrderStatus.CANCELLED],
        OrderStatus.LISTED: [OrderStatus.LOCKED, OrderStatus.CANCELLED, OrderStatus.EXPIRED],
        OrderStatus.LOCKED: [OrderStatus.FILLED, OrderStatus.CANCELLED, OrderStatus.EXPIRED],
        OrderStatus.FILLED: [],  # Terminal state
        OrderStatus.CANCELLED: [],  # Terminal state
        OrderStatus.EXPIRED: [],  # Terminal state
    }
    
    @classmethod
    def can_transition(cls, current: OrderStatus, target: OrderStatus) -> bool:
        """Check if transition is valid."""
        return target in cls.VALID_TRANSITIONS.get(current, [])
    
    @classmethod
    def get_valid_transitions(cls, current: OrderStatus) -> List[OrderStatus]:
        """Get valid transitions from current status."""
        return cls.VALID_TRANSITIONS.get(current, [])
    
    @classmethod
    def validate_transition(cls, current: OrderStatus, target: OrderStatus) -> None:
        """Validate transition and raise exception if invalid."""
        if not cls.can_transition(current, target):
            raise ValueError(f"Invalid transition from {current.value} to {target.value}")

class TradeStateMachine:
    """Trade state machine with validation."""
    
    VALID_TRANSITIONS = {
        TradeStatus.LOCKED: [TradeStatus.ESCROW_PENDING, TradeStatus.TIMEOUT],
        TradeStatus.ESCROW_PENDING: [TradeStatus.ESCROW_OK, TradeStatus.TIMEOUT, TradeStatus.DISPUTE],
        TradeStatus.ESCROW_OK: [TradeStatus.FIAT_PENDING, TradeStatus.DISPUTE],
        TradeStatus.FIAT_PENDING: [TradeStatus.FIAT_CONFIRM, TradeStatus.TIMEOUT, TradeStatus.DISPUTE],
        TradeStatus.FIAT_CONFIRM: [TradeStatus.RELEASE_PENDING, TradeStatus.DISPUTE],
        TradeStatus.RELEASE_PENDING: [TradeStatus.COMPLETED, TradeStatus.DISPUTE],
        TradeStatus.COMPLETED: [],  # Terminal state
        TradeStatus.TIMEOUT: [],  # Terminal state
        TradeStatus.DISPUTE: [TradeStatus.REFUNDED, TradeStatus.COMPLETED],  # Admin decision
        TradeStatus.REFUNDED: [],  # Terminal state
    }
    
    @classmethod
    def can_transition(cls, current: TradeStatus, target: TradeStatus) -> bool:
        """Check if transition is valid."""
        return target in cls.VALID_TRANSITIONS.get(current, [])
    
    @classmethod
    def get_valid_transitions(cls, current: TradeStatus) -> List[TradeStatus]:
        """Get valid transitions from current status."""
        return cls.VALID_TRANSITIONS.get(current, [])
    
    @classmethod
    def validate_transition(cls, current: TradeStatus, target: TradeStatus) -> None:
        """Validate transition and raise exception if invalid."""
        if not cls.can_transition(current, target):
            raise ValueError(f"Invalid transition from {current.value} to {target.value}")

def get_order_status_display(status: OrderStatus) -> str:
    """Get human-readable order status."""
    display_map = {
        OrderStatus.DRAFT: "Draft",
        OrderStatus.PENDING_ADMIN_REVIEW: "Pending Review",
        OrderStatus.APPROVED: "Approved",
        OrderStatus.LISTED: "Listed",
        OrderStatus.LOCKED: "Locked",
        OrderStatus.FILLED: "Filled",
        OrderStatus.CANCELLED: "Cancelled",
        OrderStatus.EXPIRED: "Expired",
    }
    return display_map.get(status, status.value.title())

def get_trade_status_display(status: TradeStatus) -> str:
    """Get human-readable trade status."""
    display_map = {
        TradeStatus.LOCKED: "Locked",
        TradeStatus.ESCROW_PENDING: "Escrow Pending",
        TradeStatus.ESCROW_OK: "Escrow Received",
        TradeStatus.FIAT_PENDING: "Fiat Pending",
        TradeStatus.FIAT_CONFIRM: "Fiat Confirmed",
        TradeStatus.RELEASE_PENDING: "Release Pending",
        TradeStatus.COMPLETED: "Completed",
        TradeStatus.TIMEOUT: "Timeout",
        TradeStatus.DISPUTE: "Dispute",
        TradeStatus.REFUNDED: "Refunded",
    }
    return display_map.get(status, status.value.title())

def is_terminal_status(status: OrderStatus | TradeStatus) -> bool:
    """Check if status is terminal (no further transitions)."""
    if isinstance(status, OrderStatus):
        return status in [OrderStatus.FILLED, OrderStatus.CANCELLED, OrderStatus.EXPIRED]
    else:
        return status in [TradeStatus.COMPLETED, TradeStatus.TIMEOUT, TradeStatus.REFUNDED]

def is_active_status(status: OrderStatus | TradeStatus) -> bool:
    """Check if status allows further actions."""
    return not is_terminal_status(status)
