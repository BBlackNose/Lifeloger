import os
import logging
from dotenv import load_dotenv

# Setup basic logging configuration
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger("LifeLoger.Config")

# Load environment variables from .env file
load_dotenv()

TELEGRAM_TOKEN = os.getenv("TELEGRAM_TOKEN")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
ALLOWED_USER_ID_STR = os.getenv("ALLOWED_USER_ID")

try:
    REMINDER_HOUR = int(os.getenv("REMINDER_HOUR", "22"))
except ValueError:
    logger.warning("Invalid REMINDER_HOUR value in environment. Defaulting to 22.")
    REMINDER_HOUR = 22

# Validate required variables
missing_vars = []
if not TELEGRAM_TOKEN or TELEGRAM_TOKEN == "YOUR_TELEGRAM_BOT_TOKEN":
    missing_vars.append("TELEGRAM_TOKEN")
if not GEMINI_API_KEY or GEMINI_API_KEY == "YOUR_GEMINI_API_KEY":
    missing_vars.append("GEMINI_API_KEY")
if not ALLOWED_USER_ID_STR or ALLOWED_USER_ID_STR == "YOUR_TELEGRAM_USER_ID":
    missing_vars.append("ALLOWED_USER_ID")

if missing_vars:
    logger.warning(
        f"Missing or default values found for environment variables: {', '.join(missing_vars)}. "
        "Please update your local .env file before running the application."
    )

# Parse ALLOWED_USER_IDS into a set of integers for fast lookups
ALLOWED_USER_IDS = set()
if ALLOWED_USER_ID_STR:
    for uid in ALLOWED_USER_ID_STR.split(","):
        uid = uid.strip()
        if uid.isdigit():
            ALLOWED_USER_IDS.add(int(uid))
        elif uid:
            logger.warning(f"Invalid user ID in ALLOWED_USER_ID whitelist: {uid}")

def is_user_allowed(user_id: int) -> bool:
    """Check if the given Telegram user ID is whitelisted."""
    # If whitelist is empty, we default to blocking everyone for security
    if not ALLOWED_USER_IDS:
        return False
    return user_id in ALLOWED_USER_IDS
