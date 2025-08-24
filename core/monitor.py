"""Transaction monitoring service for automated escrow verification."""

import asyncio
from typing import List, Optional
from decimal import Decimal
from datetime import datetime

from data.repo import OrderRepository, TradeRepository, AuditRepository
from data.models import Order, Trade
from core.state import OrderStatus, TradeStatus
from utils.crypto import crypto_manager
from utils.env import Config
from utils.logging import log_action, log_trade_event

class TransactionMonitor:
    """Monitors blockchain transactions for order escrow payments."""
    
    def __init__(self):
        self.is_running = False
        self.monitor_task = None
    
    async def start_monitoring(self):
        """Start the transaction monitoring service."""
        if self.is_running:
            return
        
        self.is_running = True
        self.monitor_task = asyncio.create_task(self._monitor_loop())
        log_action("tx_monitor_started", details={"interval_seconds": Config.TX_MONITOR_INTERVAL_SECONDS})
    
    async def stop_monitoring(self):
        """Stop the transaction monitoring service."""
        if not self.is_running:
            return
        
        self.is_running = False
        if self.monitor_task:
            self.monitor_task.cancel()
            try:
                await self.monitor_task
            except asyncio.CancelledError:
                pass
        
        log_action("tx_monitor_stopped")
    
    async def _monitor_loop(self):
        """Main monitoring loop."""
        while self.is_running:
            try:
                await self._check_pending_orders()
                await asyncio.sleep(Config.TX_MONITOR_INTERVAL_SECONDS)
            except asyncio.CancelledError:
                break
            except Exception as e:
                log_action("tx_monitor_error", details={"error": str(e)})
                await asyncio.sleep(Config.TX_MONITOR_INTERVAL_SECONDS)
    
    async def _check_pending_orders(self):
        """Check all orders pending escrow payment."""
        # Get orders that are locked but haven't received escrow yet
        pending_orders = OrderRepository.get_by_status(OrderStatus.LOCKED)
        
        for order in pending_orders:
            if order.escrow_address and order.amount_usdt:
                await self._check_order_escrow(order)
    
    async def _check_order_escrow(self, order: Order):
        """Check if escrow payment has been received for an order."""
        try:
            # Check for transaction
            tx_info = await crypto_manager.check_transaction(
                order.escrow_address, 
                order.amount_usdt
            )
            
            if tx_info:
                # Transaction found - update order and trade
                await self._process_escrow_received(order, tx_info)
                
        except Exception as e:
            log_action("escrow_check_error", details={
                "order_id": order.id,
                "address": order.escrow_address,
                "error": str(e)
            })
    
    async def _process_escrow_received(self, order: Order, tx_info: dict):
        """Process received escrow payment."""
        try:
            # Update order with transaction info
            OrderRepository.set_escrow_received(
                order.id,
                tx_info['txid'],
                datetime.fromtimestamp(tx_info.get('timestamp', 0) / 1000) if tx_info.get('timestamp') else datetime.utcnow()
            )
            
            # Get the trade for this order
            trade = TradeRepository.get_by_order_id(order.id)
            if trade:
                # Update trade status
                TradeRepository.update_status(trade.id, TradeStatus.ESCROW_OK)
                TradeRepository.set_escrow_received(trade.id, tx_info['txid'])
                
                # Log the event
                log_trade_event(trade.id, "escrow_auto_received", {
                    "txid": tx_info['txid'],
                    "amount": str(tx_info['amount']),
                    "from_address": tx_info['from'],
                    "to_address": tx_info['to']
                })
                
                # Log audit
                AuditRepository.log_action(
                    user_id=None,  # System action
                    entity_type="trade",
                    entity_id=trade.id,
                    action="escrow_auto_received",
                    details={
                        "txid": tx_info['txid'],
                        "amount": str(tx_info['amount']),
                        "from_address": tx_info['from'],
                        "to_address": tx_info['to'],
                        "order_id": order.id
                    }
                )
                
                log_action("escrow_auto_processed", details={
                    "order_id": order.id,
                    "trade_id": trade.id,
                    "txid": tx_info['txid'],
                    "amount": str(tx_info['amount'])
                })
            
        except Exception as e:
            log_action("escrow_process_error", details={
                "order_id": order.id,
                "txid": tx_info.get('txid'),
                "error": str(e)
            })
    
    async def check_specific_order(self, order_id: int) -> Optional[dict]:
        """Check a specific order for escrow payment."""
        order = OrderRepository.get_by_id(order_id)
        if not order or not order.escrow_address or not order.amount_usdt:
            return None
        
        try:
            tx_info = await crypto_manager.check_transaction(
                order.escrow_address,
                order.amount_usdt
            )
            
            if tx_info:
                await self._process_escrow_received(order, tx_info)
                return tx_info
            
        except Exception as e:
            log_action("specific_order_check_error", details={
                "order_id": order_id,
                "error": str(e)
            })
        
        return None

# Global transaction monitor instance
transaction_monitor = TransactionMonitor()
