from sqlalchemy.orm import Session
from app.models import EquipmentUnit, Item, SystemSettings


def compute_item_stock(db: Session, item: Item, settings: SystemSettings) -> dict:
    """
    Canonical live stock calculation for both Equipment (derived from serialized units)
    and Consumables (quantity-based).
    """
    eff_threshold = item.min_threshold if item.min_threshold is not None else settings.default_low_stock_threshold
    eff_max_days = item.max_loan_days if item.max_loan_days is not None else settings.default_max_loan_days

    if item.type == "consumable":
        total = max(0, item.quantity)
        available = max(0, item.quantity - item.reserved_quantity)
        damaged = 0
        maintenance = 0
        if available == 0:
            status_label = "Out of stock"
        elif available < eff_threshold:
            status_label = "Low stock"
        else:
            status_label = "Available"
        return {
            "total": total,
            "available": available,
            "reserved": item.reserved_quantity,
            "damaged": damaged,
            "maintenance": maintenance,
            "min_threshold": eff_threshold,
            "max_loan_days": None,
            "is_low_stock": available < eff_threshold,
            "status_label": status_label,
        }

    # Equipment: count non-removed physical units
    units = [u for u in item.units if not u.is_removed]
    total = len(units)
    phys_avail = sum(1 for u in units if u.status == "Available")
    available = max(0, phys_avail - item.reserved_quantity)
    damaged = sum(1 for u in units if u.status == "Damaged")
    maintenance = sum(1 for u in units if u.status == "Under Maintenance")
    loaned = sum(1 for u in units if u.status == "Loaned")

    if available == 0 and loaned > 0:
        status_label = "Loaned"
    elif available == 0:
        status_label = "Unavailable"
    elif available < eff_threshold:
        status_label = "Low stock"
    else:
        status_label = "Available"

    inv_status_label = "Damaged unit" if damaged > 0 else status_label

    return {
        "total": total,
        "available": available,
        "physically_available": phys_avail,
        "reserved": item.reserved_quantity,
        "loaned": loaned,
        "damaged": damaged,
        "maintenance": maintenance,
        "min_threshold": eff_threshold,
        "max_loan_days": eff_max_days,
        "is_low_stock": available < eff_threshold,
        "status_label": status_label,
        "inventory_status_label": inv_status_label,
    }
