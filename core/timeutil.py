"""Time utilities for timezone handling and calculations."""

import pytz
from datetime import datetime, timedelta
from typing import Optional
from utils.env import Config

def get_timezone() -> pytz.timezone:
    """Get the configured timezone."""
    return pytz.timezone(Config.TIMEZONE)

def now() -> datetime:
    """Get current time in configured timezone."""
    return datetime.now(get_timezone())

def utc_now() -> datetime:
    """Get current UTC time."""
    return datetime.utcnow()

def to_timezone(dt: datetime, tz: Optional[pytz.timezone] = None) -> datetime:
    """Convert datetime to specified timezone."""
    if tz is None:
        tz = get_timezone()
    
    if dt.tzinfo is None:
        dt = pytz.utc.localize(dt)
    
    return dt.astimezone(tz)

def format_datetime(dt: datetime, format_str: str = "%Y-%m-%d %H:%M:%S") -> str:
    """Format datetime in configured timezone."""
    tz_dt = to_timezone(dt)
    return tz_dt.strftime(format_str)

def format_date(dt: datetime) -> str:
    """Format date in configured timezone."""
    return format_datetime(dt, "%Y-%m-%d")

def format_time(dt: datetime) -> str:
    """Format time in configured timezone."""
    return format_datetime(dt, "%H:%M:%S")

def add_minutes(dt: datetime, minutes: int) -> datetime:
    """Add minutes to datetime."""
    return dt + timedelta(minutes=minutes)

def add_hours(dt: datetime, hours: int) -> datetime:
    """Add hours to datetime."""
    return dt + timedelta(hours=hours)

def is_expired(dt: datetime) -> bool:
    """Check if datetime is in the past."""
    return dt < now()

def get_lock_expiry() -> datetime:
    """Get order lock expiry time."""
    return add_minutes(now(), Config.ORDER_LOCK_MINUTES)

def get_order_expiry() -> datetime:
    """Get order expiry time."""
    return add_hours(now(), Config.ORDER_EXPIRY_HOURS)

def format_duration(minutes: int) -> str:
    """Format duration in human readable format."""
    if minutes < 60:
        return f"{minutes}m"
    else:
        hours = minutes // 60
        remaining_minutes = minutes % 60
        if remaining_minutes == 0:
            return f"{hours}h"
        else:
            return f"{hours}h {remaining_minutes}m"

def format_time_remaining(expiry: datetime) -> str:
    """Format time remaining until expiry."""
    now_dt = now()
    if expiry <= now_dt:
        return "Expired"
    
    diff = expiry - now_dt
    total_minutes = int(diff.total_seconds() / 60)
    
    if total_minutes < 1:
        return "Less than 1 minute"
    
    return format_duration(total_minutes)
