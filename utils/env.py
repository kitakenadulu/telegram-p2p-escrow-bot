"""Environment configuration and validation."""

import os
from typing import List
from decimal import Decimal
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

class Config:
    """Application configuration."""
    
    # Bot settings
    BOT_TOKEN: str = os.getenv("BOT_TOKEN", "")
    ADMINS: List[int] = [int(x.strip()) for x in os.getenv("ADMINS", "").split(",") if x.strip()]
    CHANNEL_ID: int = int(os.getenv("CHANNEL_ID", "0"))
    
    # Database
    DB_PATH: str = os.getenv("DB_PATH", "escrow.db")
    
    # Timezone
    TIMEZONE: str = os.getenv("TIMEZONE", "Asia/Bangkok")
    
    # Order settings
    ORDER_LOCK_MINUTES: int = int(os.getenv("ORDER_LOCK_MINUTES", "15"))
    ORDER_EXPIRY_HOURS: int = int(os.getenv("ORDER_EXPIRY_HOURS", "48"))
    MIN_USDT: Decimal = Decimal(os.getenv("MIN_USDT", "10"))
    MAX_USDT: Decimal = Decimal(os.getenv("MAX_USDT", "10000"))
    
    # Blockchain settings
    ESCROW_USDT_CHAIN: str = os.getenv("ESCROW_USDT_CHAIN", "TRON")
    MASTER_WALLET_PRIVATE_KEY: str = os.getenv("MASTER_WALLET_PRIVATE_KEY", "")
    MASTER_WALLET_ADDRESS: str = os.getenv("MASTER_WALLET_ADDRESS", "")
    
    # Blockchain API settings
    TRON_API_KEY: str = os.getenv("TRON_API_KEY", "")
    TRON_NETWORK: str = os.getenv("TRON_NETWORK", "mainnet")  # mainnet or testnet
    BSC_RPC_URL: str = os.getenv("BSC_RPC_URL", "https://bsc-dataseed1.binance.org/")
    ETH_RPC_URL: str = os.getenv("ETH_RPC_URL", "https://mainnet.infura.io/v3/")
    
    # Transaction monitoring
    TX_MONITOR_INTERVAL_SECONDS: int = int(os.getenv("TX_MONITOR_INTERVAL_SECONDS", "30"))
    TX_CONFIRMATION_BLOCKS: int = int(os.getenv("TX_CONFIRMATION_BLOCKS", "3"))
    
    # Fee settings
    PLATFORM_FEE_BPS: int = int(os.getenv("PLATFORM_FEE_BPS", "100"))  # 1%
    FEE_ASSET: str = os.getenv("FEE_ASSET", "USDT")
    REVENUE_USDT_ADDRESS: str = os.getenv("REVENUE_USDT_ADDRESS", "")
    SHOW_FEE_IN_CHANNEL: bool = os.getenv("SHOW_FEE_IN_CHANNEL", "true").lower() == "true"
    
    # Message hygiene
    CLEANUP_ENABLED: bool = os.getenv("CLEANUP_ENABLED", "true").lower() == "true"
    CLEANUP_SAFE_KEEP: int = int(os.getenv("CLEANUP_SAFE_KEEP", "3"))
    MESSAGE_TTL_MINUTES: int = int(os.getenv("MESSAGE_TTL_MINUTES", "120"))

def validate_config() -> None:
    """Validate required configuration values."""
    errors = []
    
    if not Config.BOT_TOKEN:
        errors.append("BOT_TOKEN is required")
    
    if not Config.ADMINS:
        errors.append("ADMINS list is required")
    
    if not Config.CHANNEL_ID:
        errors.append("CHANNEL_ID is required")
    
    if not Config.MASTER_WALLET_PRIVATE_KEY:
        errors.append("MASTER_WALLET_PRIVATE_KEY is required for address generation")
    
    if not Config.MASTER_WALLET_ADDRESS:
        errors.append("MASTER_WALLET_ADDRESS is required")
    
    if Config.MIN_USDT <= 0:
        errors.append("MIN_USDT must be positive")
    
    if Config.MAX_USDT <= Config.MIN_USDT:
        errors.append("MAX_USDT must be greater than MIN_USDT")
    
    if Config.PLATFORM_FEE_BPS < 0 or Config.PLATFORM_FEE_BPS > 1000:
        errors.append("PLATFORM_FEE_BPS must be between 0 and 1000")
    
    if Config.ESCROW_USDT_CHAIN not in ["TRON", "BSC", "ETH"]:
        errors.append("ESCROW_USDT_CHAIN must be TRON, BSC, or ETH")
    
    if errors:
        raise ValueError(f"Configuration errors: {'; '.join(errors)}")

def is_admin(user_id: int) -> bool:
    """Check if user is admin."""
    return user_id in Config.ADMINS
