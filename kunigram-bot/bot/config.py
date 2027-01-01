"""Runtime configuration and shop catalog for KuniGram Bot."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, Tuple

from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True)
class StarsPack:
    id: str
    stars: int
    price_xtr: int
    title: str
    badge: str = ""


@dataclass(frozen=True)
class PremiumPlan:
    id: str
    days: int
    price_xtr: int
    title: str
    badge: str = ""


STARS_PER_XTR = 20
PERMANENT_PREMIUM_ALL_USERS = True

DEFAULT_STARS_PACKS: Tuple[StarsPack, ...] = (
    StarsPack(id="stars_100", stars=100, price_xtr=5, title="100 Stars"),
    StarsPack(id="stars_200", stars=200, price_xtr=10, title="200 Stars"),
    StarsPack(id="stars_500", stars=500, price_xtr=25, title="500 Stars"),
    StarsPack(id="stars_1000", stars=1000, price_xtr=50, title="1 000 Stars"),
    StarsPack(id="stars_2000", stars=2000, price_xtr=100, title="2 000 Stars", badge="Популярный"),
    StarsPack(id="stars_5000", stars=5000, price_xtr=250, title="5 000 Stars", badge="Максимум"),
)

DEFAULT_PREMIUM_PLANS: Tuple[PremiumPlan, ...] = (
    PremiumPlan(id="prem_1m", days=30, price_xtr=150, title="Premium • 1 месяц"),
    PremiumPlan(id="prem_3m", days=90, price_xtr=400, title="Premium • 3 месяца", badge="-11%"),
    PremiumPlan(id="prem_6m", days=180, price_xtr=750, title="Premium • 6 месяцев", badge="-17%"),
    PremiumPlan(id="prem_12m", days=365, price_xtr=1350, title="Premium • 12 месяцев", badge="Выгодно"),
)


def _parse_admin_ids(raw: str) -> Tuple[int, ...]:
    ids = []
    for part in raw.replace(";", ",").split(","):
        part = part.strip()
        if not part:
            continue
        ids.append(int(part))
    return tuple(dict.fromkeys(ids))


@dataclass(frozen=True)
class Settings:
    bot_token: str
    admin_ids: Tuple[int, ...] = ()
    db_path: Path = Path("data/kunigram_bot.db")

    # Bridge REST API served by the bot for owpengram-server to verify +69 numbers and deliver OTPs
    bridge_host: str = "0.0.0.0"
    bridge_port: int = 8081
    bridge_api_secret: str = ""

    # Optional outbound adapter to push numbers/Stars/Premium into owpengram-server
    server_api_url: str = ""
    server_api_token: str = ""
    server_public_address: str = "host:2398"

    # Optional contact shown for manual payment/support
    support_username: str = ""

    stars_packs: Dict[str, StarsPack] = field(
        default_factory=lambda: {p.id: p for p in DEFAULT_STARS_PACKS}
    )
    premium_plans: Dict[str, PremiumPlan] = field(
        default_factory=lambda: {p.id: p for p in DEFAULT_PREMIUM_PLANS}
    )

    @classmethod
    def from_env(cls) -> "Settings":
        token = os.getenv("BOT_TOKEN", "").strip()
        if not token:
            raise RuntimeError("BOT_TOKEN is required (see .env.example)")
        return cls(
            bot_token=token,
            admin_ids=_parse_admin_ids(os.getenv("ADMIN_IDS", "")),
            db_path=Path(os.getenv("DB_PATH", "data/kunigram_bot.db")),
            bridge_host=os.getenv("BRIDGE_HOST", "0.0.0.0").strip(),
            bridge_port=int(os.getenv("BRIDGE_PORT", "8081")),
            bridge_api_secret=os.getenv("BRIDGE_API_SECRET", "").strip(),
            server_api_url=os.getenv("SERVER_API_URL", "").strip().rstrip("/"),
            server_api_token=os.getenv("SERVER_API_TOKEN", "").strip(),
            server_public_address=os.getenv("SERVER_PUBLIC_ADDRESS", "host:2398").strip(),
            support_username=os.getenv("SUPPORT_USERNAME", "").strip().lstrip("@"),
        )
