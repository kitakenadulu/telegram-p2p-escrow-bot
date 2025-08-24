"""Repository layer for database operations."""

import json
from datetime import datetime, date
from decimal import Decimal
from typing import List, Optional, Dict, Any
from data.migrate import get_connection, execute_query, execute_update, execute_insert, dict_from_row
from data.models import User, Order, Trade, AuditLog
from core.state import OrderSide, FiatCurrency, OrderStatus, TradeStatus
from utils.logging import log_action

class UserRepository:
    """User repository operations."""
    
    @staticmethod
    def create_user(tg_id: int) -> User:
        """Create a new user."""
        query = """
        INSERT INTO users (tg_id, reputation_score, created_at)
        VALUES (?, ?, ?)
        """
        user_id = execute_insert(query, (tg_id, 0, datetime.utcnow()))
        return User(id=user_id, tg_id=tg_id, reputation_score=0, created_at=datetime.utcnow())
    
    @staticmethod
    def get_by_tg_id(tg_id: int) -> Optional[User]:
        """Get user by Telegram ID."""
        query = "SELECT * FROM users WHERE tg_id = ?"
        rows = execute_query(query, (tg_id,))
        if not rows:
            return None
        
        row = dict_from_row(rows[0])
        return User(
            id=row['id'],
            tg_id=row['tg_id'],
            reputation_score=row['reputation_score'],
            created_at=datetime.fromisoformat(row['created_at'])
        )
    
    @staticmethod
    def get_or_create(tg_id: int) -> User:
        """Get user or create if not exists."""
        user = UserRepository.get_by_tg_id(tg_id)
        if user is None:
            user = UserRepository.create_user(tg_id)
        return user
    
    @staticmethod
    def update_reputation(user_id: int, new_score: int) -> None:
        """Update user reputation score."""
        query = "UPDATE users SET reputation_score = ? WHERE id = ?"
        execute_update(query, (new_score, user_id))

class OrderRepository:
    """Order repository operations."""
    
    @staticmethod
    def create_order(
        creator_id: int,
        side: OrderSide,
        fiat_ccy: FiatCurrency,
        amount_usdt: Optional[Decimal],
        amount_fiat: Optional[Decimal],
        fixed_price: Optional[Decimal],
        proof_file_id: Optional[str] = None,
        proof_note: Optional[str] = None
    ) -> Order:
        """Create a new order."""
        query = """
        INSERT INTO orders (
            creator_id, side, fiat_ccy, amount_usdt, amount_fiat, 
            fixed_price, proof_file_id, proof_note, status, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """
        now = datetime.utcnow()
        order_id = execute_insert(query, (
            creator_id, side.value, fiat_ccy.value, amount_usdt, amount_fiat,
            fixed_price, proof_file_id, proof_note, OrderStatus.DRAFT.value, now, now
        ))
        
        return Order(
            id=order_id,
            creator_id=creator_id,
            side=side,
            fiat_ccy=fiat_ccy,
            amount_usdt=amount_usdt,
            amount_fiat=amount_fiat,
            fixed_price=fixed_price,
            proof_file_id=proof_file_id,
            proof_note=proof_note,
            status=OrderStatus.DRAFT,
            created_at=now,
            updated_at=now
        )
    
    @staticmethod
    def get_by_id(order_id: int) -> Optional[Order]:
        """Get order by ID."""
        query = "SELECT * FROM orders WHERE id = ?"
        rows = execute_query(query, (order_id,))
        if not rows:
            return None
        
        row = dict_from_row(rows[0])
        return OrderRepository._row_to_order(row)
    
    @staticmethod
    def get_by_status(status: OrderStatus) -> List[Order]:
        """Get orders by status."""
        query = "SELECT * FROM orders WHERE status = ? ORDER BY created_at DESC"
        rows = execute_query(query, (status.value,))
        return [OrderRepository._row_to_order(dict_from_row(row)) for row in rows]
    
    @staticmethod
    def get_by_creator(creator_id: int) -> List[Order]:
        """Get orders by creator."""
        query = "SELECT * FROM orders WHERE creator_id = ? ORDER BY created_at DESC"
        rows = execute_query(query, (creator_id,))
        return [OrderRepository._row_to_order(dict_from_row(row)) for row in rows]
    
    @staticmethod
    def update_status(order_id: int, status: OrderStatus) -> None:
        """Update order status."""
        query = "UPDATE orders SET status = ?, updated_at = ? WHERE id = ?"
        execute_update(query, (status.value, datetime.utcnow(), order_id))
    
    @staticmethod
    def lock_order(order_id: int, user_id: int, lock_until: datetime) -> bool:
        """Atomically lock order for a user."""
        query = """
        UPDATE orders 
        SET status = ?, locked_by_user_id = ?, locked_until = ?, updated_at = ?
        WHERE id = ? AND status = 'approved'
        """
        execute_update(query, (
            OrderStatus.LOCKED.value, user_id, lock_until, datetime.utcnow(), order_id
        ))
        
        # Check if update was successful
        updated_order = OrderRepository.get_by_id(order_id)
        return updated_order and updated_order.status == OrderStatus.LOCKED
    
    @staticmethod
    def unlock_expired_orders() -> int:
        """Unlock orders that have expired."""
        query = """
        UPDATE orders 
        SET status = 'approved', locked_by_user_id = NULL, locked_until = NULL, updated_at = ?
        WHERE status = 'locked' AND locked_until < ?
        """
        execute_update(query, (datetime.utcnow(), datetime.utcnow()))
        
        # Return number of affected rows (approximate)
        return 1  # In a real implementation, you'd get the actual count
    
    @staticmethod
    def set_channel_message(order_id: int, channel_msg_id: int) -> None:
        """Set channel message ID for order."""
        query = "UPDATE orders SET channel_msg_id = ?, updated_at = ? WHERE id = ?"
        execute_update(query, (channel_msg_id, datetime.utcnow(), order_id))
    
    @staticmethod
    def set_escrow_address(order_id: int, escrow_address: str, escrow_private_key: str) -> None:
        """Set escrow address for order."""
        query = "UPDATE orders SET escrow_address = ?, escrow_private_key = ?, updated_at = ? WHERE id = ?"
        execute_update(query, (escrow_address, escrow_private_key, datetime.utcnow(), order_id))
    
    @staticmethod
    def set_escrow_received(order_id: int, escrow_txid: str, confirmed_at: datetime = None) -> None:
        """Mark escrow as received for order."""
        if confirmed_at is None:
            confirmed_at = datetime.utcnow()
        
        query = "UPDATE orders SET escrow_txid = ?, escrow_confirmed_at = ?, updated_at = ? WHERE id = ?"
        execute_update(query, (escrow_txid, confirmed_at, datetime.utcnow(), order_id))
    
    @staticmethod
    def get_by_escrow_address(escrow_address: str) -> Optional[Order]:
        """Get order by escrow address."""
        query = "SELECT * FROM orders WHERE escrow_address = ?"
        rows = execute_query(query, (escrow_address,))
        if not rows:
            return None
        
        row = dict_from_row(rows[0])
        return OrderRepository._row_to_order(row)
    
    @staticmethod
    def _row_to_order(row: Dict[str, Any]) -> Order:
        """Convert database row to Order object."""
        return Order(
            id=row['id'],
            creator_id=row['creator_id'],
            side=OrderSide(row['side']),
            fiat_ccy=FiatCurrency(row['fiat_ccy']),
            amount_usdt=Decimal(row['amount_usdt']) if row['amount_usdt'] else None,
            amount_fiat=Decimal(row['amount_fiat']) if row['amount_fiat'] else None,
            price_type=row['price_type'],
            fixed_price=Decimal(row['fixed_price']) if row['fixed_price'] else None,
            proof_file_id=row['proof_file_id'],
            proof_note=row['proof_note'],
            status=OrderStatus(row['status']),
            channel_msg_id=row['channel_msg_id'],
            locked_by_user_id=row['locked_by_user_id'],
            locked_until=datetime.fromisoformat(row['locked_until']) if row['locked_until'] else None,
            escrow_address=row['escrow_address'],
            escrow_private_key=row['escrow_private_key'],
            escrow_txid=row['escrow_txid'],
            escrow_confirmed_at=datetime.fromisoformat(row['escrow_confirmed_at']) if row['escrow_confirmed_at'] else None,
            created_at=datetime.fromisoformat(row['created_at']),
            updated_at=datetime.fromisoformat(row['updated_at'])
        )

class TradeRepository:
    """Trade repository operations."""
    
    @staticmethod
    def create_trade(
        order_id: int,
        buyer_id: int,
        seller_id: int,
        usdt_gross: Decimal,
        usdt_net: Decimal,
        fee_payer: str = "seller"
    ) -> Trade:
        """Create a new trade."""
        query = """
        INSERT INTO trades (
            order_id, buyer_id, seller_id, usdt_gross, usdt_net, fee_payer,
            status, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """
        now = datetime.utcnow()
        trade_id = execute_insert(query, (
            order_id, buyer_id, seller_id, usdt_gross, usdt_net, fee_payer,
            TradeStatus.LOCKED.value, now, now
        ))
        
        return Trade(
            id=trade_id,
            order_id=order_id,
            buyer_id=buyer_id,
            seller_id=seller_id,
            usdt_gross=usdt_gross,
            usdt_net=usdt_net,
            fee_payer=fee_payer,
            status=TradeStatus.LOCKED,
            created_at=now,
            updated_at=now
        )
    
    @staticmethod
    def get_by_id(trade_id: int) -> Optional[Trade]:
        """Get trade by ID."""
        query = "SELECT * FROM trades WHERE id = ?"
        rows = execute_query(query, (trade_id,))
        if not rows:
            return None
        
        row = dict_from_row(rows[0])
        return TradeRepository._row_to_trade(row)
    
    @staticmethod
    def get_by_order_id(order_id: int) -> Optional[Trade]:
        """Get trade by order ID."""
        query = "SELECT * FROM trades WHERE order_id = ?"
        rows = execute_query(query, (order_id,))
        if not rows:
            return None
        
        row = dict_from_row(rows[0])
        return TradeRepository._row_to_trade(row)
    
    @staticmethod
    def get_by_user(user_id: int) -> List[Trade]:
        """Get trades by user (buyer or seller)."""
        query = "SELECT * FROM trades WHERE buyer_id = ? OR seller_id = ? ORDER BY created_at DESC"
        rows = execute_query(query, (user_id, user_id))
        return [TradeRepository._row_to_trade(dict_from_row(row)) for row in rows]
    
    @staticmethod
    def update_status(trade_id: int, status: TradeStatus) -> None:
        """Update trade status."""
        query = "UPDATE trades SET status = ?, updated_at = ? WHERE id = ?"
        execute_update(query, (status.value, datetime.utcnow(), trade_id))
    
    @staticmethod
    def set_escrow_received(trade_id: int, escrow_txid: str) -> None:
        """Mark escrow as received."""
        query = "UPDATE trades SET escrow_txid = ?, updated_at = ? WHERE id = ?"
        execute_update(query, (escrow_txid, datetime.utcnow(), trade_id))
    
    @staticmethod
    def set_fiat_proof(trade_id: int, fiat_proof_file_id: str) -> None:
        """Set fiat payment proof."""
        query = "UPDATE trades SET fiat_proof_file_id = ?, updated_at = ? WHERE id = ?"
        execute_update(query, (fiat_proof_file_id, datetime.utcnow(), trade_id))
    
    @staticmethod
    def set_release_info(trade_id: int, release_txid: str, fee_sweep_txid: Optional[str] = None) -> None:
        """Set release transaction info."""
        query = "UPDATE trades SET release_txid = ?, fee_sweep_txid = ?, updated_at = ? WHERE id = ?"
        execute_update(query, (release_txid, fee_sweep_txid, datetime.utcnow(), trade_id))
    
    @staticmethod
    def update_fee_info(trade_id: int, fee_amount_usdt: Decimal) -> None:
        """Update fee information."""
        query = "UPDATE trades SET fee_amount_usdt = ?, updated_at = ? WHERE id = ?"
        execute_update(query, (fee_amount_usdt, datetime.utcnow(), trade_id))
    
    @staticmethod
    def _row_to_trade(row: Dict[str, Any]) -> Trade:
        """Convert database row to Trade object."""
        return Trade(
            id=row['id'],
            order_id=row['order_id'],
            buyer_id=row['buyer_id'],
            seller_id=row['seller_id'],
            status=TradeStatus(row['status']),
            usdt_gross=Decimal(row['usdt_gross']),
            fee_bps=row['fee_bps'],
            fee_asset=row['fee_asset'],
            fee_amount_usdt=Decimal(row['fee_amount_usdt']),
            usdt_net=Decimal(row['usdt_net']),
            fee_payer=row['fee_payer'],
            escrow_txid=row['escrow_txid'],
            fiat_proof_file_id=row['fiat_proof_file_id'],
            release_txid=row['release_txid'],
            fee_sweep_txid=row['fee_sweep_txid'],
            created_at=datetime.fromisoformat(row['created_at']),
            updated_at=datetime.fromisoformat(row['updated_at'])
        )

class AuditRepository:
    """Audit repository operations."""
    
    @staticmethod
    def log_action(
        user_id: Optional[int],
        entity_type: str,
        entity_id: int,
        action: str,
        details: Optional[Dict[str, Any]] = None
    ) -> None:
        """Log an action to audit log."""
        query = """
        INSERT INTO audit_log (user_id, entity_type, entity_id, action, details_json, created_at)
        VALUES (?, ?, ?, ?, ?, ?)
        """
        details_json = json.dumps(details) if details else None
        execute_insert(query, (user_id, entity_type, entity_id, action, details_json, datetime.utcnow()))
    
    @staticmethod
    def get_by_entity(entity_type: str, entity_id: int) -> List[AuditLog]:
        """Get audit logs by entity."""
        query = "SELECT * FROM audit_log WHERE entity_type = ? AND entity_id = ? ORDER BY created_at DESC"
        rows = execute_query(query, (entity_type, entity_id))
        return [AuditRepository._row_to_audit_log(dict_from_row(row)) for row in rows]
    
    @staticmethod
    def get_by_user(user_id: int) -> List[AuditLog]:
        """Get audit logs by user."""
        query = "SELECT * FROM audit_log WHERE user_id = ? ORDER BY created_at DESC"
        rows = execute_query(query, (user_id,))
        return [AuditRepository._row_to_audit_log(dict_from_row(row)) for row in rows]
    
    @staticmethod
    def export_csv(start_date: date, end_date: date) -> str:
        """Export audit logs to CSV format."""
        query = """
        SELECT al.*, u.tg_id as user_tg_id
        FROM audit_log al
        LEFT JOIN users u ON al.user_id = u.id
        WHERE DATE(al.created_at) BETWEEN ? AND ?
        ORDER BY al.created_at DESC
        """
        rows = execute_query(query, (start_date, end_date))
        
        csv_lines = ["timestamp,user_id,entity_type,entity_id,action,details"]
        for row in rows:
            row_dict = dict_from_row(row)
            timestamp = row_dict['created_at']
            user_id = row_dict.get('user_tg_id', '')
            entity_type = row_dict['entity_type']
            entity_id = row_dict['entity_id']
            action = row_dict['action']
            details = row_dict.get('details_json', '')
            
            csv_lines.append(f"{timestamp},{user_id},{entity_type},{entity_id},{action},{details}")
        
        return "\n".join(csv_lines)
    
    @staticmethod
    def _row_to_audit_log(row: Dict[str, Any]) -> AuditLog:
        """Convert database row to AuditLog object."""
        return AuditLog(
            id=row['id'],
            user_id=row['user_id'],
            entity_type=row['entity_type'],
            entity_id=row['entity_id'],
            action=row['action'],
            details_json=row['details_json'],
            created_at=datetime.fromisoformat(row['created_at'])
        )
