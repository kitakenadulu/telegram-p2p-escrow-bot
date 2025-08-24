# Telegram P2P Escrow Bot

A production-grade Telegram bot for P2P USDT escrow marketplace supporting USDT ⇄ MYR / THB trading with secure escrow protection and admin approval workflow.

## 🚀 Features

- **P2P Escrow Trading**: USDT ↔ MYR/THB with 1% platform fee
- **Admin Approval Workflow**: Orders require admin approval before listing
- **Channel/Group Integration**: Automatic order posting to Telegram channels/groups
- **Deep-link Claim System**: Secure order claiming via Telegram deep links
- **Intention-Based Fee System**: Fee paid by order initiator (seller for SELL, buyer for BUY)
- **Trade Locking**: 15-minute exclusive claim windows
- **Multi-currency Support**: MYR and THB fiat currencies
- **Modular Architecture**: Clean, maintainable code structure

## 📋 Quick Start

### Prerequisites

- Python 3.11+
- Telegram Bot Token (from @BotFather)
- Telegram Channel/Group ID (for order listings)
- Admin Telegram User ID

### Installation

1. **Clone the repository:**
```bash
git clone <your-repo-url>
cd escrow
```

2. **Install dependencies:**
```bash
pip install python-telegram-bot python-dotenv
```

3. **Create environment file:**
```bash
cp env.example .env
```

4. **Configure your `.env` file:**
```env
BOT_TOKEN=your_bot_token_here
ADMINS=your_admin_user_id_here
CHANNEL_ID=your_channel_or_group_id_here
PLATFORM_FEE_BPS=100
MIN_USDT=10
MAX_USDT=10000
ORDER_LOCK_MINUTES=15
```

5. **Run the bot:**
```bash
python modular_bot.py
```

## 🔧 Configuration

### Getting Your Bot Token
1. Message @BotFather on Telegram
2. Create a new bot with `/newbot`
3. Copy the token to your `.env` file

### Getting Your Admin User ID
1. Message @userinfobot on Telegram
2. Copy your user ID to the `ADMINS` field

### Getting Your Channel/Group ID
1. Add @userinfobot to your channel/group
2. Send a message in the channel/group
3. Copy the chat ID (negative number) to `CHANNEL_ID`

### Bot Permissions
Make sure your bot is an admin in your channel/group with permission to send messages.

## 📱 Usage

### For Users
1. Send `/start` to the bot
2. Click "💰 Create Order"
3. Choose SELL/BUY, currency, amount, and price
4. Submit for admin review
5. Wait for approval and channel listing
6. Claim orders via channel links

### For Admins
1. Send `/admin_orders` to review pending orders
2. Approve orders to post them to the channel
3. Monitor trades and handle disputes

## 🏗️ Project Structure

```
escrow/
├── modular_bot.py          # Main working bot (recommended)
├── main.py                 # Modular bot entry point
├── handlers/               # Bot handlers
│   ├── customer.py         # Customer-facing handlers
│   ├── admin.py           # Admin handlers
│   └── proofs.py          # Proof upload handlers
├── core/                   # Core business logic
│   ├── orders.py          # Order management
│   ├── trades.py          # Trade management
│   ├── channel.py         # Channel posting
│   └── hygiene.py         # Message hygiene
├── data/                   # Data layer
│   ├── models.py          # Data models
│   ├── repo.py            # Repository pattern
│   └── migrate.py         # Database migration
├── utils/                  # Utilities
│   ├── env.py             # Environment configuration
│   ├── logging.py         # Logging setup
│   └── crypto.py          # Cryptographic operations
├── tests/                  # Test files
├── requirements.txt        # Dependencies
├── env.example            # Environment template
└── README.md              # This file
```

## 🔒 Security Features

- **Admin-only approval**: Orders require admin review
- **Secure deep links**: Order claiming via Telegram's secure deep link system
- **Trade locking**: Prevents multiple claims on the same order
- **Audit logging**: Complete transaction history

## 💰 Fee System

- **SELL Orders**: Seller pays 1% fee (deducted from USDT at release)
- **BUY Orders**: Buyer pays 1% fee (extra USDT required)
- **Transparent**: Fee information displayed in channel listings

## 🚨 Troubleshooting

### Bot not responding
- Check your bot token in `.env`
- Ensure the bot is running without errors

### Orders not posting to channel
- Verify `CHANNEL_ID` in `.env`
- Ensure bot is admin in channel/group
- Check bot has permission to send messages

### Admin commands not working
- Verify your user ID in `ADMINS` field
- Make sure you're using the correct user ID

## 📄 License

This project is licensed under the MIT License - see the LICENSE file for details.

## 🤝 Contributing

1. Fork the repository
2. Create a feature branch
3. Make your changes
4. Add tests if applicable
5. Submit a pull request

## 📞 Support

For support and questions, please open an issue on GitHub.

---

**Note**: This bot is for educational and development purposes. Use at your own risk in production environments.
