"""Logging configuration and utilities."""

import logging
import json
from typing import Any, Dict
from datetime import datetime

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler('escrow_bot.log')
    ]
)

logger = logging.getLogger('escrow_bot')

def log_action(action: str, user_id: int = None, details: Dict[str, Any] = None) -> None:
    """Log user actions with sensitive data redaction."""
    log_data = {
        'action': action,
        'timestamp': datetime.utcnow().isoformat(),
        'user_id': user_id,
    }
    
    if details:
        # Redact sensitive information
        safe_details = redact_sensitive_data(details)
        log_data['details'] = safe_details
    
    logger.info(f"ACTION: {json.dumps(log_data)}")

def log_error(error: Exception, context: str = None, user_id: int = None) -> None:
    """Log errors with context."""
    log_data = {
        'error_type': type(error).__name__,
        'error_message': str(error),
        'context': context,
        'user_id': user_id,
        'timestamp': datetime.utcnow().isoformat(),
    }
    
    logger.error(f"ERROR: {json.dumps(log_data)}")

def redact_sensitive_data(data: Dict[str, Any]) -> Dict[str, Any]:
    """Redact sensitive information from log data."""
    sensitive_keys = {
        'token', 'password', 'private_key', 'secret', 'address',
        'phone', 'email', 'card_number', 'cvv'
    }
    
    def redact_value(value: Any) -> Any:
        if isinstance(value, dict):
            return {k: '[REDACTED]' if k.lower() in sensitive_keys else redact_value(v) 
                   for k, v in value.items()}
        elif isinstance(value, list):
            return [redact_value(item) for item in value]
        else:
            return value
    
    return redact_value(data)

def log_trade_event(trade_id: int, event: str, details: Dict[str, Any] = None) -> None:
    """Log trade-specific events."""
    log_data = {
        'trade_id': trade_id,
        'event': event,
        'timestamp': datetime.utcnow().isoformat(),
    }
    
    if details:
        log_data['details'] = redact_sensitive_data(details)
    
    logger.info(f"TRADE_EVENT: {json.dumps(log_data)}")

def log_order_event(order_id: int, event: str, details: Dict[str, Any] = None) -> None:
    """Log order-specific events."""
    log_data = {
        'order_id': order_id,
        'event': event,
        'timestamp': datetime.utcnow().isoformat(),
    }
    
    if details:
        log_data['details'] = redact_sensitive_data(details)
    
    logger.info(f"ORDER_EVENT: {json.dumps(log_data)}")
