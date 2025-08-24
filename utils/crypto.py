"""Cryptographic utilities for address generation and transaction monitoring."""

import hashlib
import secrets
from typing import Tuple, Optional, Dict, Any
from decimal import Decimal
import asyncio
import aiohttp
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.hazmat.backends import default_backend
import base64
import json

from utils.env import Config
from utils.logging import log_action

# TRON-specific imports
try:
    from tronpy import Tron
    from tronpy.keys import PrivateKey
    TRON_AVAILABLE = True
except ImportError:
    TRON_AVAILABLE = False

# Ethereum/BSC imports
try:
    from web3 import Web3
    from eth_account import Account
    ETH_AVAILABLE = True
except ImportError:
    ETH_AVAILABLE = False

class CryptoManager:
    """Manages cryptographic operations for the escrow system."""
    
    def __init__(self):
        self.tron_client = None
        self.web3_client = None
        self._setup_clients()
    
    def _setup_clients(self):
        """Setup blockchain clients based on configuration."""
        if Config.ESCROW_USDT_CHAIN == "TRON" and TRON_AVAILABLE:
            network = "mainnet" if Config.TRON_NETWORK == "mainnet" else "testnet"
            self.tron_client = Tron(network=network)
        
        elif Config.ESCROW_USDT_CHAIN in ["BSC", "ETH"] and ETH_AVAILABLE:
            rpc_url = Config.BSC_RPC_URL if Config.ESCROW_USDT_CHAIN == "BSC" else Config.ETH_RPC_URL
            self.web3_client = Web3(Web3.HTTPProvider(rpc_url))
    
    def generate_order_address(self, order_id: int) -> Tuple[str, str]:
        """
        Generate a unique escrow address for an order.
        
        Args:
            order_id: The order ID to generate address for
            
        Returns:
            Tuple of (address, encrypted_private_key)
        """
        if Config.ESCROW_USDT_CHAIN == "TRON":
            return self._generate_tron_address(order_id)
        elif Config.ESCROW_USDT_CHAIN in ["BSC", "ETH"]:
            return self._generate_eth_address(order_id)
        else:
            raise ValueError(f"Unsupported blockchain: {Config.ESCROW_USDT_CHAIN}")
    
    def _generate_tron_address(self, order_id: int) -> Tuple[str, str]:
        """Generate TRON address for order."""
        if not self.tron_client:
            raise RuntimeError("TRON client not available")
        
        # Derive private key from master key + order_id
        master_key = PrivateKey(bytes.fromhex(Config.MASTER_WALLET_PRIVATE_KEY))
        order_seed = f"order_{order_id}_{Config.MASTER_WALLET_ADDRESS}"
        
        # Create deterministic private key
        kdf = PBKDF2HMAC(
            algorithm=hashes.SHA256(),
            length=32,
            salt=order_seed.encode(),
            iterations=100000,
            backend=default_backend()
        )
        
        derived_key = kdf.derive(master_key.private_key)
        private_key = PrivateKey(derived_key)
        address = private_key.public_key.to_base58check_address()
        
        # Encrypt private key for storage
        encrypted_key = self._encrypt_private_key(private_key.private_key.hex())
        
        return address, encrypted_key
    
    def _generate_eth_address(self, order_id: int) -> Tuple[str, str]:
        """Generate Ethereum/BSC address for order."""
        if not self.web3_client:
            raise RuntimeError("Web3 client not available")
        
        # Derive private key from master key + order_id
        master_key = Config.MASTER_WALLET_PRIVATE_KEY
        order_seed = f"order_{order_id}_{Config.MASTER_WALLET_ADDRESS}"
        
        # Create deterministic private key
        kdf = PBKDF2HMAC(
            algorithm=hashes.SHA256(),
            length=32,
            salt=order_seed.encode(),
            iterations=100000,
            backend=default_backend()
        )
        
        derived_key = kdf.derive(bytes.fromhex(master_key))
        private_key = derived_key.hex()
        
        # Generate address
        account = Account.from_key(private_key)
        address = account.address
        
        # Encrypt private key for storage
        encrypted_key = self._encrypt_private_key(private_key)
        
        return address, encrypted_key
    
    def _encrypt_private_key(self, private_key: str) -> str:
        """Encrypt private key for secure storage."""
        # Use a simple encryption for demo - in production use proper key management
        key = hashlib.sha256(Config.MASTER_WALLET_PRIVATE_KEY.encode()).digest()
        iv = secrets.token_bytes(16)
        
        cipher = Cipher(algorithms.AES(key), modes.CBC(iv), backend=default_backend())
        encryptor = cipher.encryptor()
        
        # Pad the private key
        padded_key = private_key.encode().ljust(32, b'\0')
        encrypted = encryptor.update(padded_key) + encryptor.finalize()
        
        # Combine IV and encrypted data
        combined = iv + encrypted
        return base64.b64encode(combined).decode()
    
    def _decrypt_private_key(self, encrypted_key: str) -> str:
        """Decrypt private key from storage."""
        key = hashlib.sha256(Config.MASTER_WALLET_PRIVATE_KEY.encode()).digest()
        combined = base64.b64decode(encrypted_key)
        
        iv = combined[:16]
        encrypted = combined[16:]
        
        cipher = Cipher(algorithms.AES(key), modes.CBC(iv), backend=default_backend())
        decryptor = cipher.decryptor()
        
        decrypted = decryptor.update(encrypted) + decryptor.finalize()
        return decrypted.rstrip(b'\0').decode()
    
    async def check_transaction(self, address: str, expected_amount: Decimal) -> Optional[Dict[str, Any]]:
        """
        Check if a transaction has been received at the given address.
        
        Args:
            address: The address to check
            expected_amount: Expected USDT amount
            
        Returns:
            Transaction details if found, None otherwise
        """
        if Config.ESCROW_USDT_CHAIN == "TRON":
            return await self._check_tron_transaction(address, expected_amount)
        elif Config.ESCROW_USDT_CHAIN in ["BSC", "ETH"]:
            return await self._check_eth_transaction(address, expected_amount)
        else:
            raise ValueError(f"Unsupported blockchain: {Config.ESCROW_USDT_CHAIN}")
    
    async def _check_tron_transaction(self, address: str, expected_amount: Decimal) -> Optional[Dict[str, Any]]:
        """Check TRON transaction."""
        if not self.tron_client:
            return None
        
        try:
            # Get recent transactions for the address
            async with aiohttp.ClientSession() as session:
                url = f"https://api.trongrid.io/v1/accounts/{address}/transactions/trc20"
                headers = {"TRON-PRO-API-KEY": Config.TRON_API_KEY} if Config.TRON_API_KEY else {}
                
                async with session.get(url, headers=headers) as response:
                    if response.status == 200:
                        data = await response.json()
                        
                        for tx in data.get('data', []):
                            if (tx.get('to') == address and 
                                tx.get('token_info', {}).get('symbol') == 'USDT' and
                                Decimal(tx.get('value', 0)) / Decimal(10**6) >= expected_amount):
                                
                                return {
                                    'txid': tx.get('transaction_id'),
                                    'amount': Decimal(tx.get('value', 0)) / Decimal(10**6),
                                    'from': tx.get('from'),
                                    'to': tx.get('to'),
                                    'timestamp': tx.get('block_timestamp'),
                                    'confirmed': True
                                }
        except Exception as e:
            log_action("tron_tx_check_error", details={"error": str(e), "address": address})
        
        return None
    
    async def _check_eth_transaction(self, address: str, expected_amount: Decimal) -> Optional[Dict[str, Any]]:
        """Check Ethereum/BSC transaction."""
        if not self.web3_client:
            return None
        
        try:
            # USDT contract addresses
            usdt_contracts = {
                "BSC": "0x55d398326f99059fF775485246999027B3197955",  # BSC USDT
                "ETH": "0xdAC17F958D2ee523a2206206994597C13D831ec7"   # Ethereum USDT
            }
            
            contract_address = usdt_contracts.get(Config.ESCROW_USDT_CHAIN)
            if not contract_address:
                return None
            
            # Get recent blocks and check for transactions
            latest_block = self.web3_client.eth.block_number
            start_block = max(0, latest_block - 1000)  # Check last 1000 blocks
            
            # USDT transfer event signature
            transfer_event_signature = self.web3_client.keccak(
                text="Transfer(address,address,uint256)"
            ).hex()
            
            # Get transfer events
            events = self.web3_client.eth.get_logs({
                'fromBlock': start_block,
                'toBlock': latest_block,
                'address': contract_address,
                'topics': [
                    transfer_event_signature,
                    None,  # from address
                    '0x' + '0' * 24 + address[2:]  # to address (padded)
                ]
            })
            
            for event in events:
                # Decode the amount
                amount_wei = int(event['data'], 16)
                amount_usdt = Decimal(amount_wei) / Decimal(10**6)  # USDT has 6 decimals
                
                if amount_usdt >= expected_amount:
                    return {
                        'txid': event['transactionHash'].hex(),
                        'amount': amount_usdt,
                        'from': '0x' + event['topics'][1][-40:],
                        'to': address,
                        'block_number': event['blockNumber'],
                        'confirmed': True
                    }
                    
        except Exception as e:
            log_action("eth_tx_check_error", details={"error": str(e), "address": address})
        
        return None

# Global crypto manager instance
crypto_manager = CryptoManager()
