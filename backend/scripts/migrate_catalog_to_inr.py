import argparse
from decimal import Decimal, ROUND_HALF_UP

from app.api.products import SEED_PRODUCTS
from app.database.firestore import db, now_iso

USD_TO_INR_REFERENCE_RATE = Decimal("92.35")
EXPECTED_LEGACY_USD_PRICES = {
    "Pulse Wireless Headphones": Decimal("129"),
    "Studio Mechanical Keyboard": Decimal("89"),
    "Essential Cotton Overshirt": Decimal("68"),
    "Contour Leather Backpack": Decimal("112"),
    "Ceramic Brew Set": Decimal("54"),
    "Linen Table Collection": Decimal("72"),
    "Botanical Skin Serum": Decimal("38"),
    "Minimal Desk Lamp": Decimal("96"),
}
CATALOG_BY_NAME = {product["name"]: product for product in SEED_PRODUCTS}


def migrate(apply_changes: bool) -> tuple[int, int]:
    updated = 0
    skipped = 0
    for snapshot in db.collection("products").stream():
        product = snapshot.to_dict()
        name = product.get("name")
        currency = product.get("currency")
        if currency == "INR":
            skipped += 1
            continue
        if currency not in (None, "USD") or name not in EXPECTED_LEGACY_USD_PRICES:
            print(f"Skipped {name or snapshot.id}: currency or catalog item needs review.")
            skipped += 1
            continue
        try:
            price = Decimal(str(product.get("price", "")))
        except (ArithmeticError, ValueError):
            print(f"Skipped {name}: price is invalid and needs review.")
            skipped += 1
            continue
        if price != EXPECTED_LEGACY_USD_PRICES[name]:
            print(f"Skipped {name}: price differs from the known legacy catalog.")
            skipped += 1
            continue

        catalog_product = CATALOG_BY_NAME[name]
        price_inr = int((price * USD_TO_INR_REFERENCE_RATE).quantize(
            Decimal("1"), rounding=ROUND_HALF_UP
        ))
        updates = {
            "price": price_inr,
            "currency": "INR",
            "featured": catalog_product["featured"],
            "featured_rank": catalog_product["featured_rank"],
            "updated_at": now_iso(),
        }
        print(f"{'Updating' if apply_changes else 'Would update'} {name}: INR {price_inr}")
        if apply_changes:
            db.collection("products").document(snapshot.id).set(updates, merge=True)
        updated += 1

    return updated, skipped


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Convert the legacy ShopSphere USD sample catalog to INR.")
    parser.add_argument("--apply", action="store_true", help="Persist the migration to the configured catalog.")
    args = parser.parse_args()
    updated, skipped = migrate(args.apply)
    mode = "Applied" if args.apply else "Dry run"
    print(f"{mode}: {updated} product(s) ready; {skipped} skipped.")
