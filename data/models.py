"""Database models and schema definitions."""

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Optional
from core.state import OrderSide, FiatCurrency, OrderStatus, TradeStatus

@dataclass
class User:
    """User model."""
    id: int
    tg_id: int
    reputation_score: int = 0
    created_at: datetime = None
    
    def __post_init__(self):
        if self.created_at is None:
            self.created_at = datetime.utcnow()

@dataclass
class Order:
    """Order model."""
    id: int
    creator_id: int
    side: OrderSide
    fiat_ccy: FiatCurrency
    amount_usdt: Optional[Decimal] = None
    amount_fiat: Optional[Decimal] = None
    price_type: str = "FIXED"
    fixed_price: Optional[Decimal] = None
    proof_file_id: Optional[str] = None
    proof_note: Optional[str] = None
    status: OrderStatus = OrderStatus.DRAFT
    channel_msg_id: Optional[int] = None
    locked_by_user_id: Optional[int] = None
    locked_until: Optional[datetime] = None
    # New fields for per-order escrow
    escrow_address: Optional[str] = None
    escrow_private_key: Optional[str] = None
    escrow_txid: Optional[str] = None
    escrow_confirmed_at: Optional[datetime] = None
    created_at: datetime = None
    updated_at: datetime = None
    
    def __post_init__(self):
        if self.created_at is None:
            self.created_at = datetime.utcnow()
        if self.updated_at is None:
            self.updated_at = datetime.utcnow()

@dataclass
class Trade:
    """Trade model."""
    id: int
    order_id: int
    buyer_id: int
    seller_id: int
    status: TradeStatus = TradeStatus.LOCKED
    usdt_gross: Decimal = None
    fee_bps: int = 100
    fee_asset: str = "USDT"
    fee_amount_usdt: Decimal = Decimal('0')
    usdt_net: Decimal = None
    fee_payer: str = "seller"  # "buyer" or "seller" - who initiated the order
    escrow_txid: Optional[str] = None
    fiat_proof_file_id: Optional[str] = None
    release_txid: Optional[str] = None
    fee_sweep_txid: Optional[str] = None
    created_at: datetime = None
    updated_at: datetime = None
    
    def __post_init__(self):
        if self.created_at is None:
            self.created_at = datetime.utcnow()
        if self.updated_at is None:
            self.updated_at = datetime.utcnow()

@dataclass
class AuditLog:
    """Audit log model."""
    id: int
    user_id: Optional[int] = None
    entity_type: str = ""
    entity_id: int = 0
    action: str = ""
    details_json: Optional[str] = None
    created_at: datetime = None
    
    def __post_init__(self):
        if self.created_at is None:
            self.created_at = datetime.utcnow()

# SQL Schema definitions
USERS_TABLE = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tg_id INTEGER UNIQUE NOT NULL,
    reputation_score INTEGER DEFAULT 0,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
)
"""

ORDERS_TABLE = """
CREATE TABLE IF NOT EXISTS orders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    creator_id INTEGER NOT NULL,
    side TEXT NOT NULL CHECK (side IN ('SELL_USDT', 'BUY_USDT')),
    fiat_ccy TEXT NOT NULL CHECK (fiat_ccy IN ('MYR', 'THB')),
    amount_usdt DECIMAL(20,6),
    amount_fiat DECIMAL(20,2),
    price_type TEXT DEFAULT 'FIXED',
    fixed_price DECIMAL(20,6),
    proof_file_id TEXT,
    proof_note TEXT,
    status TEXT NOT NULL DEFAULT 'draft',
    channel_msg_id INTEGER,
    locked_by_user_id INTEGER,
    locked_until DATETIME,
    escrow_address TEXT,
    escrow_private_key TEXT,
    escrow_txid TEXT,
    escrow_confirmed_at DATETIME,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (creator_id) REFERENCES users (id),
    FOREIGN KEY (locked_by_user_id) REFERENCES users (id)
)
"""

TRADES_TABLE = """
CREATE TABLE IF NOT EXISTS trades (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id INTEGER UNIQUE NOT NULL,
    buyer_id INTEGER NOT NULL,
    seller_id INTEGER NOT NULL,
    status TEXT NOT NULL DEFAULT 'locked',
    usdt_gross DECIMAL(20,6) NOT NULL,
    fee_bps INTEGER NOT NULL DEFAULT 100,
    fee_asset TEXT NOT NULL DEFAULT 'USDT',
    fee_amount_usdt DECIMAL(20,6) DEFAULT 0,
    usdt_net DECIMAL(20,6) NOT NULL,
    fee_payer TEXT NOT NULL DEFAULT 'seller',
    escrow_txid TEXT,
    fiat_proof_file_id TEXT,
    release_txid TEXT,
    fee_sweep_txid TEXT,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (order_id) REFERENCES orders (id),
    FOREIGN KEY (buyer_id) REFERENCES users (id),
    FOREIGN KEY (seller_id) REFERENCES users (id)
)
"""

AUDIT_LOG_TABLE = """
CREATE TABLE IF NOT EXISTS audit_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    entity_type TEXT NOT NULL,
    entity_id INTEGER NOT NULL,
    action TEXT NOT NULL,
    details_json TEXT,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users (id)
)
"""

# Indexes for better performance
INDEXES = [
    "CREATE INDEX IF NOT EXISTS idx_users_tg_id ON users(tg_id)",
    "CREATE INDEX IF NOT EXISTS idx_orders_creator_id ON orders(creator_id)",
    "CREATE INDEX IF NOT EXISTS idx_orders_status ON orders(status)",
    "CREATE INDEX IF NOT EXISTS idx_orders_escrow_address ON orders(escrow_address)",
    "CREATE INDEX IF NOT EXISTS idx_orders_escrow_txid ON orders(escrow_txid)",
    "CREATE INDEX IF NOT EXISTS idx_trades_order_id ON trades(order_id)",
    "CREATE INDEX IF NOT EXISTS idx_trades_buyer_id ON trades(buyer_id)",
    "CREATE INDEX IF NOT EXISTS idx_trades_seller_id ON trades(seller_id)",
    "CREATE INDEX IF NOT EXISTS idx_trades_status ON trades(status)",
    "CREATE INDEX IF NOT EXISTS idx_audit_log_entity ON audit_log(entity_type, entity_id)",
    "CREATE INDEX IF NOT EXISTS idx_audit_log_user_id ON audit_log(user_id)",
    "CREATE INDEX IF NOT EXISTS idx_audit_log_created_at ON audit_log(created_at)"
]

def get_all_tables() -> list:
    """Get all table creation SQL statements."""
    return [USERS_TABLE, ORDERS_TABLE, TRADES_TABLE, AUDIT_LOG_TABLE]

def get_all_indexes() -> list:
    """Get all index creation SQL statements."""
    return INDEXES
