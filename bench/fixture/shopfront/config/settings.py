"""Runtime settings for the shopfront service."""
import os

APP_NAME = "shopfront"
DEFAULT_CURRENCY = os.environ.get("SHOP_CURRENCY", "USD")
DATABASE_URL = os.environ.get("SHOP_DATABASE_URL", "sqlite:///shopfront.db")

# Sessions expire after this many minutes of inactivity.
SESSION_TIMEOUT_MINUTES = int(os.environ.get("SHOP_SESSION_TIMEOUT", "45"))

CART_TTL_HOURS = int(os.environ.get("SHOP_CART_TTL", "72"))
FEATURE_GIFT_CARDS = os.environ.get("SHOP_GIFT_CARDS", "0") == "1"
