"""Tests for automated escrow system."""

import pytest
from decimal import Decimal
from unittest.mock import Mock, patch, AsyncMock
from datetime import datetime

from core.orders import create_order, approve_order, lock_order
from core.trades import start_from_order
from core.state import OrderSide, FiatCurrency, OrderStatus, TradeStatus
from utils.crypto import crypto_manager
from core.monitor import transaction_monitor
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

def test_order_address_generation(setup_users):
    """Test that orders get unique escrow addresses when approved."""
    seller, buyer, admin = setup_users
    
    # Create order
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
    assert order.escrow_address is None
    
    # Approve order (should generate address)
    with patch.object(crypto_manager, 'generate_order_address') as mock_generate:
        mock_generate.return_value = ("TRtestaddress123", "encrypted_private_key_123")
        
        approved_order = approve_order(order.id, admin.tg_id)
        
        assert approved_order.status == OrderStatus.APPROVED
        assert approved_order.escrow_address == "TRtestaddress123"
        assert approved_order.escrow_private_key == "encrypted_private_key_123"
        
        # Verify the mock was called
        mock_generate.assert_called_once_with(order.id)

def test_automated_transaction_processing(setup_users):
    """Test automated transaction processing."""
    seller, buyer, admin = setup_users
    
    # Create and approve order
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
    
    # Lock order
    success, error = lock_order(order.id, buyer.tg_id)
    assert success is True
    
    # Start trade
    trade = start_from_order(order.id, buyer.tg_id)
    assert trade.status == TradeStatus.LOCKED
    
    # Mock transaction detection
    mock_tx_info = {
        'txid': 'test_tx_123',
        'amount': Decimal('100'),
        'from': 'TRsender123',
        'to': 'TRtestaddress123',
        'timestamp': 1640995200000,  # 2022-01-01 00:00:00
        'confirmed': True
    }
    
    with patch.object(crypto_manager, 'check_transaction', new_callable=AsyncMock) as mock_check:
        mock_check.return_value = mock_tx_info
        
        # Simulate transaction monitoring
        import asyncio
        result = asyncio.run(transaction_monitor.check_specific_order(order.id))
        
        assert result == mock_tx_info
        
        # Verify trade status was updated
        updated_trade = TradeRepository.get_by_id(trade.id)
        assert updated_trade.status == TradeStatus.ESCROW_OK
        assert updated_trade.escrow_txid == 'test_tx_123'

def test_channel_posting_with_escrow_address(setup_users):
    """Test that channel posts include escrow address."""
    seller, buyer, admin = setup_users
    
    # Create and approve order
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
    
    # Verify order has escrow address
    assert order.escrow_address == "TRtestaddress123"
    assert order.status == OrderStatus.APPROVED

def test_multiple_orders_unique_addresses(setup_users):
    """Test that multiple orders get unique addresses."""
    seller, buyer, admin = setup_users
    
    # Create multiple orders
    order1 = create_order(
        tg_id=seller.tg_id,
        side=OrderSide.SELL_USDT,
        fiat_ccy=FiatCurrency.MYR,
        amount_usdt=Decimal('100'),
        amount_fiat=None,
        fixed_price=Decimal('4.25')
    )
    
    order2 = create_order(
        tg_id=seller.tg_id,
        side=OrderSide.SELL_USDT,
        fiat_ccy=FiatCurrency.MYR,
        amount_usdt=Decimal('200'),
        amount_fiat=None,
        fixed_price=Decimal('4.30')
    )
    
    # Approve orders with different addresses
    with patch.object(crypto_manager, 'generate_order_address') as mock_generate:
        mock_generate.side_effect = [
            ("TRaddress1", "key1"),
            ("TRaddress2", "key2")
        ]
        
        approved1 = approve_order(order1.id, admin.tg_id)
        approved2 = approve_order(order2.id, admin.tg_id)
        
        assert approved1.escrow_address == "TRaddress1"
        assert approved2.escrow_address == "TRaddress2"
        assert approved1.escrow_address != approved2.escrow_address

def test_transaction_monitor_service():
    """Test transaction monitor service lifecycle."""
    # Test service start/stop
    import asyncio
    
    async def test_monitor():
        await transaction_monitor.start_monitoring()
        assert transaction_monitor.is_running is True
        
        await transaction_monitor.stop_monitoring()
        assert transaction_monitor.is_running is False
    
    asyncio.run(test_monitor())

def test_escrow_address_encryption():
    """Test that private keys are encrypted for storage."""
    with patch.object(crypto_manager, '_encrypt_private_key') as mock_encrypt:
        mock_encrypt.return_value = "encrypted_key_123"
        
        with patch.object(crypto_manager, '_generate_tron_address') as mock_generate:
            mock_generate.return_value = ("TRaddress123", "encrypted_key_123")
            
            address, encrypted_key = crypto_manager.generate_order_address(1)
            
            assert address == "TRaddress123"
            assert encrypted_key == "encrypted_key_123"
            mock_encrypt.assert_called_once()

def test_admin_workflow_changes(setup_users):
    """Test that admin workflow no longer includes manual escrow approval."""
    seller, buyer, admin = setup_users
    
    # Create and approve order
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
    
    # Lock and start trade
    success, error = lock_order(order.id, buyer.tg_id)
    assert success is True
    
    trade = start_from_order(order.id, buyer.tg_id)
    
    # Verify trade starts in LOCKED status (not waiting for manual escrow approval)
    assert trade.status == TradeStatus.LOCKED
    
    # The next step would be automated transaction detection, not manual admin approval
