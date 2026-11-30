"""Seed load-test users with realistic wardrobes directly through the service/ORM layer.

Items are created with known attributes (no photos), so API load tests measure the API, database and
recommendation engine without depending on the image pipeline. Image inference is load-tested separately
(see locustfile.py `ImageUploadUser`).

    backend/.venv/Scripts/python loadtest/seed_users.py --users 50
"""

from __future__ import annotations

import argparse
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

import numpy as np
from sqlalchemy import select

from app.core.security import hash_password
from app.database.seed import seed_reference_data
from app.database.session import session_scope
from app.domain.colors import PALETTE_HEX, hex_to_rgb, srgb_to_lab
from app.domain.taxonomy import LIFESTYLE_PRESETS, SUBCATEGORIES
from app.models import ClothingItem, ClothingItemColor, OccasionPreference, User, UserProfile

PASSWORD = "LoadTest2027"
WARDROBE = [("tshirt", "white"), ("tshirt", "black"), ("shirt_formal", "sky blue"), ("shirt_casual", "olive"),
            ("polo", "navy"), ("kurta", "maroon"), ("jeans", "denim blue"), ("chinos", "beige"),
            ("trousers_formal", "charcoal"), ("churidar", "cream"), ("sneakers", "white"),
            ("formal_shoes", "black"), ("juttis", "tan"), ("blazer", "navy"), ("watch", "silver")]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--users", type=int, default=50)
    args = parser.parse_args()
    rng = random.Random(7)
    password_hash = hash_password(PASSWORD)
    with session_scope() as db:
        seed_reference_data(db)
        created = 0
        for i in range(args.users):
            email = f"loadtest-{i}@example.com"
            if db.scalar(select(User).where(User.email == email)):
                continue
            user = User(email=email, display_name=f"Load {i}", password_hash=password_hash, auth_provider="local")
            lifestyle = rng.choice(list(LIFESTYLE_PRESETS))
            user.profile = UserProfile(lifestyle=lifestyle, wardrobe_preference="menswear", onboarding_completed=True,
                                       styles=["minimalist", "smart_casual"], favorite_colors=["navy"])
            db.add(user)
            db.flush()
            for occ, freq in LIFESTYLE_PRESETS[lifestyle].items():
                db.add(OccasionPreference(user_id=user.id, occasion=occ, frequency=freq))
            for sub, colour in WARDROBE:
                spec = SUBCATEGORIES[sub]
                lab = srgb_to_lab(np.array([hex_to_rgb(PALETTE_HEX[colour])]))[0]
                item = ClothingItem(user_id=user.id, name=f"{colour} {spec.label}".capitalize(), subcategory=sub,
                                    category=spec.category.value, pattern="solid", formality=spec.formality,
                                    warmth=spec.warmth, comfort=spec.comfort, styles=["classic"], occasions=[],
                                    status="ready", analysis_source="manual")
                item.colors.append(ClothingItemColor(rank=0, name=colour, hex=PALETTE_HEX[colour], lab_l=float(lab[0]),
                                                     lab_a=float(lab[1]), lab_b=float(lab[2]), ratio=1.0))
                db.add(item)
            created += 1
    print(f"Seeded {created} new load-test users (password {PASSWORD!r}).")


if __name__ == "__main__":
    main()
