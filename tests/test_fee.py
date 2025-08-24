"""Test fee calculation functionality."""

import pytest
from decimal import Decimal

from core.trades import compute_fee
from utils.env import Config

def test_fee_calculation():
    """Test basic fee calculation."""
    usdt_gross = Decimal('100.000000')
    fee_bps = 100  # 1%
    
    fee_amount, usdt_net = compute_fee(usdt_gross, fee_bps)
    
    assert fee_amount == Decimal('1.000000')
    assert usdt_net == Decimal('99.000000')
    assert usdt_gross == fee_amount + usdt_net

def test_fee_calculation_large_amount():
    """Test fee calculation with large amount."""
    usdt_gross = Decimal('10000.000000')
    fee_bps = 100  # 1%
    
    fee_amount, usdt_net = compute_fee(usdt_gross, fee_bps)
    
    assert fee_amount == Decimal('100.000000')
    assert usdt_net == Decimal('9900.000000')
    assert usdt_gross == fee_amount + usdt_net

def test_fee_calculation_small_amount():
    """Test fee calculation with small amount."""
    usdt_gross = Decimal('10.000000')
    fee_bps = 100  # 1%
    
    fee_amount, usdt_net = compute_fee(usdt_gross, fee_bps)
    
    assert fee_amount == Decimal('0.100000')
    assert usdt_net == Decimal('9.900000')
    assert usdt_gross == fee_amount + usdt_net

def test_fee_calculation_different_bps():
    """Test fee calculation with different basis points."""
    usdt_gross = Decimal('1000.000000')
    
    # 0.5% fee
    fee_amount, usdt_net = compute_fee(usdt_gross, 50)
    assert fee_amount == Decimal('5.000000')
    assert usdt_net == Decimal('995.000000')
    
    # 2% fee
    fee_amount, usdt_net = compute_fee(usdt_gross, 200)
    assert fee_amount == Decimal('20.000000')
    assert usdt_net == Decimal('980.000000')

def test_fee_calculation_precision():
    """Test fee calculation precision."""
    usdt_gross = Decimal('123.456789')
    fee_bps = 100  # 1%
    
    fee_amount, usdt_net = compute_fee(usdt_gross, fee_bps)
    
    # Fee should be 1.23456789, rounded to 6 decimal places
    expected_fee = Decimal('1.234568')  # Rounded up
    expected_net = usdt_gross - expected_fee
    
    assert fee_amount == expected_fee
    assert usdt_net == expected_net

def test_fee_calculation_zero_fee():
    """Test fee calculation with zero fee."""
    usdt_gross = Decimal('100.000000')
    fee_bps = 0  # 0%
    
    fee_amount, usdt_net = compute_fee(usdt_gross, fee_bps)
    
    assert fee_amount == Decimal('0.000000')
    assert usdt_net == usdt_gross

def test_fee_calculation_default_bps():
    """Test fee calculation with default BPS from config."""
    usdt_gross = Decimal('100.000000')
    
    fee_amount, usdt_net = compute_fee(usdt_gross)  # Use default
    
    expected_fee = (usdt_gross * Config.PLATFORM_FEE_BPS) / Decimal('10000')
    expected_net = usdt_gross - expected_fee
    
    assert fee_amount == expected_fee
    assert usdt_net == expected_net

def test_fee_calculation_edge_cases():
    """Test fee calculation edge cases."""
    # Very small amount
    usdt_gross = Decimal('0.000001')
    fee_bps = 100
    
    fee_amount, usdt_net = compute_fee(usdt_gross, fee_bps)
    assert fee_amount >= Decimal('0')
    assert usdt_net <= usdt_gross
    
    # Very large amount
    usdt_gross = Decimal('999999.999999')
    fee_bps = 100
    
    fee_amount, usdt_net = compute_fee(usdt_gross, fee_bps)
    assert fee_amount > Decimal('0')
    assert usdt_net < usdt_gross
    assert usdt_gross == fee_amount + usdt_net
