"""Test state machine functionality."""

import pytest
from core.state import (
    OrderStatus, TradeStatus, OrderStateMachine, TradeStateMachine,
    get_order_status_display, get_trade_status_display,
    is_terminal_status, is_active_status
)

def test_order_state_transitions():
    """Test order state transitions."""
    # Valid transitions
    assert OrderStateMachine.can_transition(OrderStatus.DRAFT, OrderStatus.PENDING_ADMIN_REVIEW)
    assert OrderStateMachine.can_transition(OrderStatus.PENDING_ADMIN_REVIEW, OrderStatus.APPROVED)
    assert OrderStateMachine.can_transition(OrderStatus.PENDING_ADMIN_REVIEW, OrderStatus.CANCELLED)
    assert OrderStateMachine.can_transition(OrderStatus.APPROVED, OrderStatus.LISTED)
    assert OrderStateMachine.can_transition(OrderStatus.LISTED, OrderStatus.LOCKED)
    assert OrderStateMachine.can_transition(OrderStatus.LOCKED, OrderStatus.FILLED)
    
    # Invalid transitions
    assert not OrderStateMachine.can_transition(OrderStatus.DRAFT, OrderStatus.APPROVED)
    assert not OrderStateMachine.can_transition(OrderStatus.FILLED, OrderStatus.LISTED)
    assert not OrderStateMachine.can_transition(OrderStatus.CANCELLED, OrderStatus.APPROVED)

def test_trade_state_transitions():
    """Test trade state transitions."""
    # Valid transitions
    assert TradeStateMachine.can_transition(TradeStatus.LOCKED, TradeStatus.ESCROW_PENDING)
    assert TradeStateMachine.can_transition(TradeStatus.ESCROW_PENDING, TradeStatus.ESCROW_OK)
    assert TradeStateMachine.can_transition(TradeStatus.ESCROW_OK, TradeStatus.FIAT_PENDING)
    assert TradeStateMachine.can_transition(TradeStatus.FIAT_PENDING, TradeStatus.FIAT_CONFIRM)
    assert TradeStateMachine.can_transition(TradeStatus.FIAT_CONFIRM, TradeStatus.RELEASE_PENDING)
    assert TradeStateMachine.can_transition(TradeStatus.RELEASE_PENDING, TradeStatus.COMPLETED)
    
    # Invalid transitions
    assert not TradeStateMachine.can_transition(TradeStatus.LOCKED, TradeStatus.COMPLETED)
    assert not TradeStateMachine.can_transition(TradeStatus.COMPLETED, TradeStatus.ESCROW_PENDING)

def test_order_state_validation():
    """Test order state validation."""
    # Valid transitions should not raise
    OrderStateMachine.validate_transition(OrderStatus.DRAFT, OrderStatus.PENDING_ADMIN_REVIEW)
    OrderStateMachine.validate_transition(OrderStatus.PENDING_ADMIN_REVIEW, OrderStatus.APPROVED)
    
    # Invalid transitions should raise
    with pytest.raises(ValueError):
        OrderStateMachine.validate_transition(OrderStatus.DRAFT, OrderStatus.APPROVED)
    
    with pytest.raises(ValueError):
        OrderStateMachine.validate_transition(OrderStatus.FILLED, OrderStatus.LISTED)

def test_trade_state_validation():
    """Test trade state validation."""
    # Valid transitions should not raise
    TradeStateMachine.validate_transition(TradeStatus.LOCKED, TradeStatus.ESCROW_PENDING)
    TradeStateMachine.validate_transition(TradeStatus.ESCROW_PENDING, TradeStatus.ESCROW_OK)
    
    # Invalid transitions should raise
    with pytest.raises(ValueError):
        TradeStateMachine.validate_transition(TradeStatus.LOCKED, TradeStatus.COMPLETED)
    
    with pytest.raises(ValueError):
        TradeStateMachine.validate_transition(TradeStatus.COMPLETED, TradeStatus.ESCROW_PENDING)

def test_get_valid_transitions():
    """Test getting valid transitions."""
    # Order transitions
    order_transitions = OrderStateMachine.get_valid_transitions(OrderStatus.DRAFT)
    assert OrderStatus.PENDING_ADMIN_REVIEW in order_transitions
    assert len(order_transitions) == 1
    
    order_transitions = OrderStateMachine.get_valid_transitions(OrderStatus.PENDING_ADMIN_REVIEW)
    assert OrderStatus.APPROVED in order_transitions
    assert OrderStatus.CANCELLED in order_transitions
    assert len(order_transitions) == 2
    
    # Trade transitions
    trade_transitions = TradeStateMachine.get_valid_transitions(TradeStatus.LOCKED)
    assert TradeStatus.ESCROW_PENDING in trade_transitions
    assert TradeStatus.TIMEOUT in trade_transitions
    assert len(trade_transitions) == 2

def test_status_display():
    """Test status display functions."""
    assert get_order_status_display(OrderStatus.DRAFT) == "Draft"
    assert get_order_status_display(OrderStatus.PENDING_ADMIN_REVIEW) == "Pending Review"
    assert get_order_status_display(OrderStatus.APPROVED) == "Approved"
    
    assert get_trade_status_display(TradeStatus.LOCKED) == "Locked"
    assert get_trade_status_display(TradeStatus.ESCROW_PENDING) == "Escrow Pending"
    assert get_trade_status_display(TradeStatus.COMPLETED) == "Completed"

def test_terminal_status():
    """Test terminal status detection."""
    # Order terminal statuses
    assert is_terminal_status(OrderStatus.FILLED)
    assert is_terminal_status(OrderStatus.CANCELLED)
    assert is_terminal_status(OrderStatus.EXPIRED)
    
    # Order non-terminal statuses
    assert not is_terminal_status(OrderStatus.DRAFT)
    assert not is_terminal_status(OrderStatus.PENDING_ADMIN_REVIEW)
    assert not is_terminal_status(OrderStatus.LISTED)
    
    # Trade terminal statuses
    assert is_terminal_status(TradeStatus.COMPLETED)
    assert is_terminal_status(TradeStatus.TIMEOUT)
    assert is_terminal_status(TradeStatus.REFUNDED)
    
    # Trade non-terminal statuses
    assert not is_terminal_status(TradeStatus.LOCKED)
    assert not is_terminal_status(TradeStatus.ESCROW_PENDING)
    assert not is_terminal_status(TradeStatus.FIAT_PENDING)

def test_active_status():
    """Test active status detection."""
    # Order active statuses
    assert is_active_status(OrderStatus.DRAFT)
    assert is_active_status(OrderStatus.PENDING_ADMIN_REVIEW)
    assert is_active_status(OrderStatus.LISTED)
    
    # Order inactive statuses
    assert not is_active_status(OrderStatus.FILLED)
    assert not is_active_status(OrderStatus.CANCELLED)
    
    # Trade active statuses
    assert is_active_status(TradeStatus.LOCKED)
    assert is_active_status(TradeStatus.ESCROW_PENDING)
    assert is_active_status(TradeStatus.FIAT_PENDING)
    
    # Trade inactive statuses
    assert not is_active_status(TradeStatus.COMPLETED)
    assert not is_active_status(TradeStatus.TIMEOUT)
