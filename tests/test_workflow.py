"""Test complete order-to-trade workflow."""

import pytest
from decimal import Decimal
from datetime import datetime

from core.orders import (
    create_order, submit_for_review, approve_order, lock_order,
    post_to_channel
)
from core.trades import (
    start_from_order, set_escrow_received, set_fiat_proof,
    release_escrow, compute_fee
)
from core.state import OrderSide, FiatCurrency, OrderStatus, TradeStatus
from data.repo import OrderRepository, UserRepository, TradeRepository
from utils.env import Config

@pytest.fixture
def setup_users():
    """Create test users."""
    user1 = UserRepository.create_user(123456789)  # Seller
    user2 = UserRepository.create_user(987654321)  # Buyer
    admin = UserRepository.create_user(999999999)  # Admin
    return user1, user2, admin

def test_complete_workflow(setup_users):
    """Test complete order-to-trade workflow."""
    seller, buyer, admin = setup_users
    
    # 1. Create order
    order = create_order(
        tg_id=seller.tg_id,
        side=OrderSide.SELL_USDT,
        fiat_ccy=FiatCurrency.MYR,
        amount_usdt=Decimal('100'),
        amount_fiat=None,
        fixed_price=Decimal('4.25'),
        proof_file_id="test_proof_123",
        proof_note="Test proof"
    )
    
    assert order.status == OrderStatus.DRAFT
    assert order.side == OrderSide.SELL_USDT
    assert order.amount_usdt == Decimal('100')
    
    # 2. Submit for review
    order = submit_for_review(order.id, seller.tg_id)
    assert order.status == OrderStatus.PENDING_ADMIN_REVIEW
    
    # 3. Admin approves
    order = approve_order(order.id, admin.tg_id)
    assert order.status == OrderStatus.APPROVED
    
    # 4. Post to channel (mock)
    OrderRepository.update_status(order.id, OrderStatus.LISTED)
    order = OrderRepository.get_by_id(order.id)
    assert order.status == OrderStatus.LISTED
    
    # 5. Buyer claims order
    success, error = lock_order(order.id, buyer.tg_id)
    assert success is True
    assert error is None
    
    locked_order = OrderRepository.get_by_id(order.id)
    assert locked_order.status == OrderStatus.LOCKED
    assert locked_order.locked_by_user_id == buyer.id
    
    # 6. Start trade
    trade = start_from_order(order.id, buyer.tg_id)
    assert trade.status == TradeStatus.LOCKED
    assert trade.buyer_id == buyer.id
    assert trade.seller_id == seller.id
    assert trade.usdt_gross == Decimal('100')
    
    # 7. Seller sends USDT to escrow (admin marks received)
    trade = set_escrow_received(trade.id, "escrow_tx_123", admin.tg_id)
    assert trade.status == TradeStatus.ESCROW_OK
    assert trade.escrow_txid == "escrow_tx_123"
    
    # 8. Buyer sends fiat and uploads proof
    trade = set_fiat_proof(trade.id, "fiat_proof_456", buyer.tg_id)
    assert trade.status == TradeStatus.FIAT_CONFIRM
    assert trade.fiat_proof_file_id == "fiat_proof_456"
    
    # 9. Admin releases escrow
    trade = release_escrow(trade.id, "release_tx_789", None, admin.tg_id)
    assert trade.status == TradeStatus.COMPLETED
    assert trade.release_txid == "release_tx_789"
    
    # Verify fee calculation
    expected_fee, expected_net = compute_fee(Decimal('100'), Config.PLATFORM_FEE_BPS)
    assert trade.fee_amount_usdt == expected_fee
    assert trade.usdt_net == expected_net
    
    # Verify order is filled
    completed_order = OrderRepository.get_by_id(order.id)
    assert completed_order.status == OrderStatus.FILLED

def test_buy_order_workflow(setup_users):
    """Test workflow for buy order (buyer is order creator)."""
    buyer, seller, admin = setup_users
    
    # 1. Create buy order
    order = create_order(
        tg_id=buyer.tg_id,
        side=OrderSide.BUY_USDT,
        fiat_ccy=FiatCurrency.THB,
        amount_usdt=Decimal('50'),
        amount_fiat=None,
        fixed_price=Decimal('35.50'),
        proof_file_id="buyer_proof_123"
    )
    
    # 2. Submit and approve
    order = submit_for_review(order.id, buyer.tg_id)
    order = approve_order(order.id, admin.tg_id)
    OrderRepository.update_status(order.id, OrderStatus.LISTED)
    
    # 3. Seller claims order
    success, _ = lock_order(order.id, seller.tg_id)
    assert success is True
    
    # 4. Start trade
    trade = start_from_order(order.id, seller.tg_id)
    assert trade.buyer_id == buyer.id  # Order creator is buyer
    assert trade.seller_id == seller.id  # Claimant is seller
    assert trade.status == TradeStatus.LOCKED

def test_order_cancellation(setup_users):
    """Test order cancellation workflow."""
    seller, _, admin = setup_users
    
    # Create and submit order
    order = create_order(
        tg_id=seller.tg_id,
        side=OrderSide.SELL_USDT,
        fiat_ccy=FiatCurrency.MYR,
        amount_usdt=Decimal('25'),
        amount_fiat=None,
        fixed_price=Decimal('4.30')
    )
    
    order = submit_for_review(order.id, seller.tg_id)
    
    # Admin declines
    from core.orders import decline_order
    order = decline_order(order.id, admin.tg_id, "Insufficient proof")
    assert order.status == OrderStatus.CANCELLED

def test_trade_timeout(setup_users):
    """Test trade timeout handling."""
    seller, buyer, admin = setup_users
    
    # Create and process order to locked state
    order = create_order(
        tg_id=seller.tg_id,
        side=OrderSide.SELL_USDT,
        fiat_ccy=FiatCurrency.MYR,
        amount_usdt=Decimal('75'),
        amount_fiat=None,
        fixed_price=Decimal('4.20')
    )
    
    order = submit_for_review(order.id, seller.tg_id)
    order = approve_order(order.id, admin.tg_id)
    OrderRepository.update_status(order.id, OrderStatus.LISTED)
    
    # Lock order
    lock_order(order.id, buyer.tg_id)
    
    # Start trade
    trade = start_from_order(order.id, buyer.tg_id)
    
    # Simulate timeout by setting trade to timeout status
    from core.trades import TradeRepository
    TradeRepository.update_status(trade.id, TradeStatus.TIMEOUT)
    
    # Verify trade is in terminal state
    timeout_trade = TradeRepository.get_by_id(trade.id)
    assert timeout_trade.status == TradeStatus.TIMEOUT

def test_fee_calculation_accuracy():
    """Test fee calculation accuracy across different amounts."""
    test_cases = [
        (Decimal('100'), 100, Decimal('1.000000'), Decimal('99.000000')),
        (Decimal('1000'), 100, Decimal('10.000000'), Decimal('990.000000')),
        (Decimal('50'), 50, Decimal('0.250000'), Decimal('49.750000')),
        (Decimal('123.456789'), 100, Decimal('1.234568'), Decimal('122.222221')),
    ]
    
    for usdt_gross, fee_bps, expected_fee, expected_net in test_cases:
        fee_amount, usdt_net = compute_fee(usdt_gross, fee_bps)
        assert fee_amount == expected_fee
        assert usdt_net == expected_net
        assert usdt_gross == fee_amount + usdt_net
