"""Tests for intention-based fee system."""

import pytest
from decimal import Decimal
from unittest.mock import patch

from core.orders import create_order, approve_order, lock_order
from core.trades import start_from_order, compute_fee
from core.state import OrderSide, FiatCurrency, OrderStatus, TradeStatus
from data.repo import OrderRepository, TradeRepository

@pytest.fixture
def setup_users():
    """Setup test users."""
    from data.repo import UserRepository
    
    # Create test users
    user1 = UserRepository.create_user(123456789)
    user2 = UserRepository.create_user(987654321)
    admin = UserRepository.create_user(111222333)
    
    return user1, user2, admin

def test_sell_order_seller_pays_fee(setup_users):
    """Test that seller pays fee when they initiate a SELL order."""
    seller, buyer, admin = setup_users
    
    # Create SELL order (seller initiated)
    order = create_order(
        tg_id=seller.tg_id,
        side=OrderSide.SELL_USDT,
        fiat_ccy=FiatCurrency.MYR,
        amount_usdt=Decimal('100'),
        amount_fiat=None,
        fixed_price=Decimal('4.25')
    )
    
    # Approve order
    with patch.object(crypto_manager, 'generate_order_address') as mock_generate:
        mock_generate.return_value = ("TRtestaddress123", "encrypted_private_key_123")
        order = approve_order(order.id, admin.tg_id)
    
    # Lock order
    success, error = lock_order(order.id, buyer.tg_id)
    assert success is True
    
    # Start trade
    trade = start_from_order(order.id, buyer.tg_id)
    
    # Verify fee payer is seller
    assert trade.fee_payer == "seller"
    
    # Verify amounts
    expected_fee = Decimal('1.00')  # 1% of 100 USDT
    expected_net = Decimal('99.00')  # 100 - 1
    
    assert trade.usdt_gross == Decimal('100')  # Total USDT in escrow
    assert trade.usdt_net == expected_net  # Buyer receives this amount
    assert trade.fee_amount_usdt == expected_fee  # Fee amount

def test_buy_order_buyer_pays_fee(setup_users):
    """Test that buyer pays fee when they initiate a BUY order."""
    buyer, seller, admin = setup_users
    
    # Create BUY order (buyer initiated)
    order = create_order(
        tg_id=buyer.tg_id,
        side=OrderSide.BUY_USDT,
        fiat_ccy=FiatCurrency.MYR,
        amount_usdt=Decimal('100'),
        amount_fiat=None,
        fixed_price=Decimal('4.25')
    )
    
    # Approve order
    with patch.object(crypto_manager, 'generate_order_address') as mock_generate:
        mock_generate.return_value = ("TRtestaddress123", "encrypted_private_key_123")
        order = approve_order(order.id, admin.tg_id)
    
    # Lock order
    success, error = lock_order(order.id, seller.tg_id)
    assert success is True
    
    # Start trade
    trade = start_from_order(order.id, seller.tg_id)
    
    # Verify fee payer is buyer
    assert trade.fee_payer == "buyer"
    
    # Verify amounts
    expected_fee = Decimal('1.00')  # 1% of 100 USDT
    expected_gross = Decimal('101.00')  # 100 + 1 (buyer sends extra)
    
    assert trade.usdt_gross == expected_gross  # Total USDT in escrow (includes fee)
    assert trade.usdt_net == Decimal('100')  # Buyer receives exact amount they wanted
    assert trade.fee_amount_usdt == expected_fee  # Fee amount

def test_fee_calculation_accuracy():
    """Test fee calculation accuracy for different amounts."""
    # Test various amounts
    test_cases = [
        (Decimal('100'), Decimal('1.00')),
        (Decimal('1000'), Decimal('10.00')),
        (Decimal('50'), Decimal('0.50')),
        (Decimal('123.45'), Decimal('1.23')),
    ]
    
    for amount, expected_fee in test_cases:
        fee_amount, net_amount = compute_fee(amount, 100)  # 1%
        assert fee_amount == expected_fee
        assert net_amount == amount - expected_fee

def test_channel_fee_display(setup_users):
    """Test that channel displays correct fee information based on order side."""
    seller, buyer, admin = setup_users
    
    # Create SELL order
    sell_order = create_order(
        tg_id=seller.tg_id,
        side=OrderSide.SELL_USDT,
        fiat_ccy=FiatCurrency.MYR,
        amount_usdt=Decimal('100'),
        amount_fiat=None,
        fixed_price=Decimal('4.25')
    )
    
    # Create BUY order
    buy_order = create_order(
        tg_id=buyer.tg_id,
        side=OrderSide.BUY_USDT,
        fiat_ccy=FiatCurrency.MYR,
        amount_usdt=Decimal('100'),
        amount_fiat=None,
        fixed_price=Decimal('4.25')
    )
    
    # Test fee display formatting
    from core.hygiene import format_order_card
    
    sell_card = format_order_card(sell_order)
    buy_card = format_order_card(buy_order)
    
    assert "paid by seller" in sell_card
    assert "paid by buyer" in buy_card

def test_trade_completion_fee_handling(setup_users):
    """Test fee handling during trade completion."""
    seller, buyer, admin = setup_users
    
    # Create and setup SELL order
    order = create_order(
        tg_id=seller.tg_id,
        side=OrderSide.SELL_USDT,
        fiat_ccy=FiatCurrency.MYR,
        amount_usdt=Decimal('100'),
        amount_fiat=None,
        fixed_price=Decimal('4.25')
    )
    
    with patch.object(crypto_manager, 'generate_order_address') as mock_generate:
        mock_generate.return_value = ("TRtestaddress123", "encrypted_private_key_123")
        order = approve_order(order.id, admin.tg_id)
    
    success, error = lock_order(order.id, buyer.tg_id)
    trade = start_from_order(order.id, buyer.tg_id)
    
    # Simulate trade completion
    from core.trades import release_escrow
    
    completed_trade = release_escrow(trade.id, "release_tx_123", None, admin.tg_id)
    
    # Verify fee calculation
    assert completed_trade.fee_payer == "seller"
    assert completed_trade.fee_amount_usdt == Decimal('1.00')
    assert completed_trade.usdt_net == Decimal('99.00')
    assert completed_trade.status == TradeStatus.COMPLETED

def test_buy_order_completion_fee_handling(setup_users):
    """Test fee handling during BUY order completion."""
    buyer, seller, admin = setup_users
    
    # Create and setup BUY order
    order = create_order(
        tg_id=buyer.tg_id,
        side=OrderSide.BUY_USDT,
        fiat_ccy=FiatCurrency.MYR,
        amount_usdt=Decimal('100'),
        amount_fiat=None,
        fixed_price=Decimal('4.25')
    )
    
    with patch.object(crypto_manager, 'generate_order_address') as mock_generate:
        mock_generate.return_value = ("TRtestaddress123", "encrypted_private_key_123")
        order = approve_order(order.id, admin.tg_id)
    
    success, error = lock_order(order.id, seller.tg_id)
    trade = start_from_order(order.id, seller.tg_id)
    
    # Simulate trade completion
    from core.trades import release_escrow
    
    completed_trade = release_escrow(trade.id, "release_tx_123", None, admin.tg_id)
    
    # Verify fee calculation
    assert completed_trade.fee_payer == "buyer"
    assert completed_trade.fee_amount_usdt == Decimal('1.00')
    assert completed_trade.usdt_net == Decimal('100')  # Buyer gets exact amount
    assert completed_trade.usdt_gross == Decimal('101')  # Total sent includes fee
    assert completed_trade.status == TradeStatus.COMPLETED
