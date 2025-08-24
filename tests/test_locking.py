"""Test order locking functionality."""

import pytest
from decimal import Decimal
from datetime import datetime, timedelta

from core.orders import create_order, lock_order, unlock_expired_orders
from core.state import OrderSide, FiatCurrency, OrderStatus
from data.repo import OrderRepository, UserRepository
from utils.env import Config

@pytest.fixture
def setup_users():
    """Create test users."""
    user1 = UserRepository.create_user(123456789)
    user2 = UserRepository.create_user(987654321)
    return user1, user2

@pytest.fixture
def setup_order(setup_users):
    """Create a test order."""
    user1, _ = setup_users
    order = create_order(
        tg_id=user1.tg_id,
        side=OrderSide.SELL_USDT,
        fiat_ccy=FiatCurrency.MYR,
        amount_usdt=Decimal('100'),
        amount_fiat=None,
        fixed_price=Decimal('4.25')
    )
    return order

def test_order_creation(setup_users):
    """Test order creation."""
    user1, _ = setup_users
    order = create_order(
        tg_id=user1.tg_id,
        side=OrderSide.SELL_USDT,
        fiat_ccy=FiatCurrency.MYR,
        amount_usdt=Decimal('100'),
        amount_fiat=None,
        fixed_price=Decimal('4.25')
    )
    
    assert order.side == OrderSide.SELL_USDT
    assert order.fiat_ccy == FiatCurrency.MYR
    assert order.amount_usdt == Decimal('100')
    assert order.fixed_price == Decimal('4.25')
    assert order.status == OrderStatus.DRAFT

def test_order_locking(setup_order, setup_users):
    """Test order locking."""
    _, user2 = setup_users
    
    # Submit order for review and approve
    from core.orders import submit_for_review, approve_order, post_to_channel
    order = submit_for_review(setup_order.id, setup_order.creator_id)
    order = approve_order(setup_order.id, 999999999)  # Admin ID
    
    # Mock channel posting
    OrderRepository.update_status(order.id, OrderStatus.LISTED)
    
    # Test locking
    success, error = lock_order(order.id, user2.tg_id)
    assert success is True
    assert error is None
    
    # Verify order is locked
    locked_order = OrderRepository.get_by_id(order.id)
    assert locked_order.status == OrderStatus.LOCKED
    assert locked_order.locked_by_user_id == user2.id
    assert locked_order.locked_until is not None

def test_double_locking(setup_order, setup_users):
    """Test that only first claimer can lock order."""
    _, user2 = setup_users
    user3 = UserRepository.create_user(555555555)
    
    # Submit and approve order
    from core.orders import submit_for_review, approve_order
    order = submit_for_review(setup_order.id, setup_order.creator_id)
    order = approve_order(setup_order.id, 999999999)
    OrderRepository.update_status(order.id, OrderStatus.LISTED)
    
    # First user locks
    success1, _ = lock_order(order.id, user2.tg_id)
    assert success1 is True
    
    # Second user tries to lock
    success2, error = lock_order(order.id, user3.tg_id)
    assert success2 is False
    assert "already locked" in error

def test_self_claiming(setup_order):
    """Test that creator cannot claim own order."""
    # Submit and approve order
    from core.orders import submit_for_review, approve_order
    order = submit_for_review(setup_order.id, setup_order.creator_id)
    order = approve_order(setup_order.id, 999999999)
    OrderRepository.update_status(order.id, OrderStatus.LISTED)
    
    # Creator tries to claim
    success, error = lock_order(order.id, setup_order.creator_id)
    assert success is False
    assert "own order" in error

def test_unlock_expired_orders(setup_order, setup_users):
    """Test unlocking expired orders."""
    _, user2 = setup_users
    
    # Submit and approve order
    from core.orders import submit_for_review, approve_order
    order = submit_for_review(setup_order.id, setup_order.creator_id)
    order = approve_order(setup_order.id, 999999999)
    OrderRepository.update_status(order.id, OrderStatus.LISTED)
    
    # Lock order
    lock_order(order.id, user2.tg_id)
    
    # Manually set lock to expired
    expired_time = datetime.utcnow() - timedelta(minutes=20)
    OrderRepository.lock_order(order.id, user2.id, expired_time)
    
    # Unlock expired orders
    count = unlock_expired_orders()
    assert count > 0
    
    # Verify order is unlocked
    unlocked_order = OrderRepository.get_by_id(order.id)
    assert unlocked_order.status == OrderStatus.LISTED
    assert unlocked_order.locked_by_user_id is None
    assert unlocked_order.locked_until is None
