from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import or_
from sqlalchemy.orm import Session, joinedload

from app.core.audit import write_audit
from app.core.security import get_current_user, require_roles
from app.core.uploads import delete_upload, save_image_upload
from app.database import atomic_write_tx, get_db
from app.models import Category, CourseQuota, EquipmentUnit, Item, Loan, Request, User
from app.services.settings_service import get_settings
from app.services.stock_helpers import compute_item_stock

router = APIRouter(prefix="/api", tags=["2. Catalog, Categories & Inventory"])

ALLOWED_MANUAL_UNIT_STATUSES = {"Available", "Damaged", "Under Maintenance", "Decommissioned"}


class CategoryIn(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    parent_id: int | None = None


class CategoryUpdateIn(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=120)
    parent_id: int | None = None
    move_to_root: bool = False


class UnitIn(BaseModel):
    serial_id: str = Field(..., min_length=1, max_length=80)
    status: str = "Available"
    condition_notes: str = ""


class ItemCreateIn(BaseModel):
    name: str = Field(..., min_length=1, max_length=180)
    category_id: int
    type: str  # equipment, consumable
    serial_ids: list[str] = Field(default_factory=list)  # for equipment
    units: list[UnitIn] = Field(default_factory=list)    # optional detailed units
    quantity: int = Field(0, ge=0)                       # for consumables
    min_threshold: int | None = Field(None, ge=0)
    max_loan_days: int | None = Field(None, gt=0)
    status: str = "Available"
    description: str = ""


class ItemUpdateIn(BaseModel):
    name: str | None = None
    category_id: int | None = None
    quantity: int | None = Field(None, ge=0)
    min_threshold: int | None = Field(None, ge=0)
    max_loan_days: int | None = Field(None, gt=0)
    clear_min_threshold: bool = False
    clear_max_loan_days: bool = False
    description: str | None = None
    units: list[UnitIn] | None = None  # optional sync/add units


class RestockIn(BaseModel):
    quantity_to_add: int = Field(0, ge=0)
    new_serial_ids: list[str] = Field(default_factory=list)


def _get_descendant_category_ids(db: Session, root_id: int) -> set[int]:
    all_cats = db.query(Category).all()
    children_map: dict[int | None, list[int]] = {}
    for c in all_cats:
        children_map.setdefault(c.parent_id, []).append(c.id)
    result = {root_id}
    stack = [root_id]
    while stack:
        cur = stack.pop()
        for ch in children_map.get(cur, []):
            if ch not in result:
                result.add(ch)
                stack.append(ch)
    return result


def _serialize_item_summary(db: Session, item: Item, settings, include_units: bool = False) -> dict:
    stock = compute_item_stock(db, item, settings)
    data = {
        "id": item.id,
        "name": item.name,
        "category_id": item.category_id,
        "category_name": item.category.name if item.category else "",
        "type": item.type,
        "quantity": item.quantity,
        "reserved_quantity": item.reserved_quantity,
        "min_threshold": item.min_threshold,
        "effective_min_threshold": stock["min_threshold"],
        "max_loan_days": item.max_loan_days,
        "effective_max_loan_days": stock["max_loan_days"],
        "description": item.description or "",
        "photo_url": f"/uploads/{item.photo_path}" if item.photo_path else None,
        "available": stock["available"],
        "total": stock["total"],
        "damaged_count": stock["damaged"],
        "maintenance_count": stock["maintenance"],
        "is_low_stock": stock["is_low_stock"],
        "status_label": stock["status_label"],
        "inventory_status_label": stock.get("inventory_status_label", stock["status_label"]),
    }
    if include_units:
        data["units"] = [
            {
                "id": u.id,
                "serial_id": u.serial_id,
                "status": u.status,
                "condition_notes": u.condition_notes or "",
            }
            for u in item.units
            if not u.is_removed
        ]
    return data


# -------------------- CATEGORIES (Screen 28, UC-15) --------------------

@router.get("/categories")
def list_categories(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    cats = db.query(Category).order_by(Category.name.asc()).all()
    items = db.query(Item).filter(Item.is_removed == False).all()
    direct_counts: dict[int, int] = {}
    for it in items:
        direct_counts[it.category_id] = direct_counts.get(it.category_id, 0) + 1

    # Compute total item count including descendants
    result = []
    for c in cats:
        desc_ids = _get_descendant_category_ids(db, c.id)
        total_cnt = sum(direct_counts.get(cid, 0) for cid in desc_ids)
        result.append({
            "id": c.id,
            "name": c.name,
            "parent_id": c.parent_id,
            "direct_item_count": direct_counts.get(c.id, 0),
            "item_count": total_cnt,
        })
    return {"items": result}


@router.post("/categories", status_code=201)
def create_category(
    payload: CategoryIn,
    admin: User = Depends(require_roles("Administrator")),
    db: Session = Depends(get_db),
):
    name = payload.name.strip()
    if not name:
        raise HTTPException(status_code=400, detail="Category name cannot be empty.")
    if payload.parent_id is not None and not db.get(Category, payload.parent_id):
        raise HTTPException(status_code=404, detail="Parent category not found.")
    dup = db.query(Category).filter(
        Category.name == name,
        Category.parent_id == payload.parent_id,
    ).first()
    if dup:
        raise HTTPException(status_code=409, detail="A category with this name already exists under the same parent.")
    cat = Category(name=name, parent_id=payload.parent_id)
    db.add(cat)
    db.flush()
    write_audit(db, admin, "Add category", name, f"Added category '{name}'")
    db.commit()
    db.refresh(cat)
    return {"id": cat.id, "name": cat.name, "parent_id": cat.parent_id}


@router.put("/categories/{cat_id}")
def update_category(
    cat_id: int,
    payload: CategoryUpdateIn,
    admin: User = Depends(require_roles("Administrator")),
    db: Session = Depends(get_db),
):
    cat = db.get(Category, cat_id)
    if not cat:
        raise HTTPException(status_code=404, detail="Category not found.")

    new_name = payload.name.strip() if payload.name is not None else cat.name
    if not new_name:
        raise HTTPException(status_code=400, detail="Category name cannot be empty.")

    new_parent_id = None if payload.move_to_root else (payload.parent_id if payload.parent_id is not None else cat.parent_id)
    if new_parent_id is not None:
        if not db.get(Category, new_parent_id):
            raise HTTPException(status_code=404, detail="Target parent category not found.")
        descendants = _get_descendant_category_ids(db, cat.id)
        if new_parent_id in descendants:
            raise HTTPException(status_code=400, detail="Cannot move a category underneath itself or its own subcategory.")

    dup = db.query(Category).filter(
        Category.name == new_name,
        Category.parent_id == new_parent_id,
        Category.id != cat.id,
    ).first()
    if dup:
        raise HTTPException(status_code=409, detail="A sibling category with this name already exists.")

    old_name = cat.name
    cat.name = new_name
    cat.parent_id = new_parent_id
    write_audit(db, admin, "Update category", new_name, f"Updated category '{old_name}' -> '{new_name}' (parent_id={new_parent_id})")
    db.commit()
    return {"id": cat.id, "name": cat.name, "parent_id": cat.parent_id}


@router.delete("/categories/{cat_id}")
def delete_category(
    cat_id: int,
    admin: User = Depends(require_roles("Administrator")),
    db: Session = Depends(get_db),
):
    cat = db.get(Category, cat_id)
    if not cat:
        raise HTTPException(status_code=404, detail="Category not found.")
    has_children = db.query(Category).filter(Category.parent_id == cat.id).first()
    if has_children:
        raise HTTPException(status_code=409, detail="Category still has subcategories. Move or delete subcategories first.")
    has_items = db.query(Item).filter(Item.category_id == cat.id, Item.is_removed == False).first()
    if has_items:
        raise HTTPException(status_code=409, detail="A category that still contains items cannot be deleted; move or reassign its items first.")
    # Detach any soft-deleted historical items before deleting the empty category
    db.query(Item).filter(Item.category_id == cat.id, Item.is_removed == True).update(
        {Item.category_id: None}, synchronize_session=False
    )
    name = cat.name
    db.delete(cat)
    write_audit(db, admin, "Delete category", name, f"Deleted empty category '{name}'")
    db.commit()
    return {"message": f"Category '{name}' deleted."}


# -------------------- CATALOG (Screens 4, 5, 6, 21, 22 — Student & Instructor) --------------------

@router.get("/catalog")
def search_catalog(
    q: str = Query(""),
    category_id: int | None = Query(None),
    available_only: bool = Query(False),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    current_user: User = Depends(require_roles("Student", "Instructor", "Technician", "Administrator")),
    db: Session = Depends(get_db),
):
    settings = get_settings(db)
    query = (
        db.query(Item)
        .options(joinedload(Item.category), joinedload(Item.units))
        .filter(Item.is_removed == False)
    )
    if category_id is not None:
        cat_ids = _get_descendant_category_ids(db, category_id)
        query = query.filter(Item.category_id.in_(cat_ids))
    if q.strip():
        like = f"%{q.strip()}%"
        query = query.outerjoin(EquipmentUnit).outerjoin(Category).filter(
            or_(
                Item.name.ilike(like),
                Category.name.ilike(like),
                EquipmentUnit.serial_id.ilike(like),
            )
        ).distinct()

    all_items = query.order_by(Item.name.asc()).all()
    serialized = [_serialize_item_summary(db, it, settings, include_units=False) for it in all_items]
    if available_only:
        serialized = [x for x in serialized if x["available"] > 0]

    total = len(serialized)
    start = (page - 1) * page_size
    paged = serialized[start:start + page_size]
    return {
        "items": paged,
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": max(1, (total + page_size - 1) // page_size),
    }


@router.get("/catalog/{item_id}")
def get_catalog_item(
    item_id: int,
    current_user: User = Depends(require_roles("Student", "Instructor", "Technician", "Administrator")),
    db: Session = Depends(get_db),
):
    item = (
        db.query(Item)
        .options(joinedload(Item.category), joinedload(Item.units))
        .filter(Item.id == item_id, Item.is_removed == False)
        .first()
    )
    if not item:
        raise HTTPException(status_code=404, detail="Item is no longer available in the catalog.")
    settings = get_settings(db)
    return _serialize_item_summary(db, item, settings, include_units=(current_user.role in ("Technician", "Administrator")))


# -------------------- INVENTORY MANAGEMENT (Screens 17, 18, 29, 30 — Tech & Admin) --------------------

@router.get("/inventory")
def list_inventory(
    q: str = Query(""),
    staff: User = Depends(require_roles("Technician", "Administrator")),
    db: Session = Depends(get_db),
):
    settings = get_settings(db)
    query = (
        db.query(Item)
        .options(joinedload(Item.category), joinedload(Item.units))
        .filter(Item.is_removed == False)
    )
    if q.strip():
        like = f"%{q.strip()}%"
        query = query.outerjoin(EquipmentUnit).outerjoin(Category).filter(
            or_(
                Item.name.ilike(like),
                Category.name.ilike(like),
                EquipmentUnit.serial_id.ilike(like),
            )
        ).distinct()
    items = query.order_by(Item.name.asc()).all()
    return {"items": [_serialize_item_summary(db, it, settings, include_units=True) for it in items]}


@router.get("/inventory/{item_id}")
def get_inventory_item(
    item_id: int,
    staff: User = Depends(require_roles("Technician", "Administrator")),
    db: Session = Depends(get_db),
):
    item = (
        db.query(Item)
        .options(joinedload(Item.category), joinedload(Item.units))
        .filter(Item.id == item_id, Item.is_removed == False)
        .first()
    )
    if not item:
        raise HTTPException(status_code=404, detail="Item not found.")
    return _serialize_item_summary(db, item, get_settings(db), include_units=True)


@router.post("/inventory", status_code=201)
def create_inventory_item(
    payload: ItemCreateIn,
    staff: User = Depends(require_roles("Technician", "Administrator")),
    db: Session = Depends(get_db),
):
    if payload.type not in ("equipment", "consumable"):
        raise HTTPException(status_code=400, detail="Item type must be 'equipment' or 'consumable'.")
    if not db.get(Category, payload.category_id):
        raise HTTPException(status_code=404, detail="Category not found.")
    if payload.status == "Loaned":
        raise HTTPException(status_code=400, detail="'Loaned' status is system-managed and cannot be chosen manually.")
    if payload.status not in ALLOWED_MANUAL_UNIT_STATUSES:
        raise HTTPException(status_code=400, detail="Invalid status.")

    with atomic_write_tx(db):
        item = Item(
            name=payload.name.strip(),
            category_id=payload.category_id,
            type=payload.type,
            quantity=payload.quantity if payload.type == "consumable" else 0,
            min_threshold=payload.min_threshold,
            max_loan_days=payload.max_loan_days if payload.type == "equipment" else None,
            description=payload.description.strip(),
        )
        db.add(item)
        db.flush()

        if payload.type == "equipment":
            units_to_add = list(payload.units)
            for sid in payload.serial_ids:
                if sid.strip():
                    units_to_add.append(UnitIn(serial_id=sid.strip(), status=payload.status))
            if not units_to_add:
                raise HTTPException(status_code=400, detail="Reusable equipment requires at least one unique Serial / Asset ID.")

            seen_in_req = set()
            for u_in in units_to_add:
                sid = u_in.serial_id.strip()
                if u_in.status == "Loaned" or u_in.status not in ALLOWED_MANUAL_UNIT_STATUSES:
                    raise HTTPException(status_code=400, detail=f"Invalid unit status '{u_in.status}'. 'Loaned' cannot be set manually.")
                if sid in seen_in_req or db.query(EquipmentUnit).filter(EquipmentUnit.serial_id == sid).first():
                    raise HTTPException(status_code=409, detail=f"Serial ID '{sid}' already exists.")
                seen_in_req.add(sid)
                db.add(EquipmentUnit(item_id=item.id, serial_id=sid, status=u_in.status, condition_notes=u_in.condition_notes))

        write_audit(db, staff, "Add item", item.name, f"Added {item.type} '{item.name}'")

    db.refresh(item)
    return _serialize_item_summary(db, item, get_settings(db), include_units=True)


@router.put("/inventory/{item_id}")
def update_inventory_item(
    item_id: int,
    payload: ItemUpdateIn,
    staff: User = Depends(require_roles("Technician", "Administrator")),
    db: Session = Depends(get_db),
):
    item = db.query(Item).options(joinedload(Item.units)).filter(Item.id == item_id, Item.is_removed == False).first()
    if not item:
        raise HTTPException(status_code=404, detail="Item not found.")

    with atomic_write_tx(db):
        if payload.name is not None:
            item.name = payload.name.strip()
        if payload.category_id is not None:
            if not db.get(Category, payload.category_id):
                raise HTTPException(status_code=404, detail="Category not found.")
            item.category_id = payload.category_id
        if payload.quantity is not None and item.type == "consumable":
            item.quantity = payload.quantity
        if payload.clear_min_threshold:
            item.min_threshold = None
        elif payload.min_threshold is not None:
            item.min_threshold = payload.min_threshold
        if payload.clear_max_loan_days:
            item.max_loan_days = None
        elif payload.max_loan_days is not None and item.type == "equipment":
            item.max_loan_days = payload.max_loan_days
        if payload.description is not None:
            item.description = payload.description.strip()

        if payload.units is not None and item.type == "equipment":
            existing_by_serial = {u.serial_id: u for u in item.units}
            for u_in in payload.units:
                sid = u_in.serial_id.strip()
                if u_in.status == "Loaned":
                    # Only keep Loaned if already Loaned
                    if sid in existing_by_serial and existing_by_serial[sid].status == "Loaned":
                        existing_by_serial[sid].condition_notes = u_in.condition_notes
                        continue
                    raise HTTPException(status_code=400, detail="'Loaned' status cannot be set manually.")
                if u_in.status not in ALLOWED_MANUAL_UNIT_STATUSES:
                    raise HTTPException(status_code=400, detail=f"Invalid unit status '{u_in.status}'.")
                if sid in existing_by_serial:
                    if existing_by_serial[sid].status != "Loaned":
                        existing_by_serial[sid].status = u_in.status
                    existing_by_serial[sid].condition_notes = u_in.condition_notes
                else:
                    if db.query(EquipmentUnit).filter(EquipmentUnit.serial_id == sid).first():
                        raise HTTPException(status_code=409, detail=f"Serial ID '{sid}' already exists.")
                    db.add(EquipmentUnit(item_id=item.id, serial_id=sid, status=u_in.status, condition_notes=u_in.condition_notes))

        write_audit(db, staff, "Edit item", item.name, f"Updated item '{item.name}'")

    db.refresh(item)
    return _serialize_item_summary(db, item, get_settings(db), include_units=True)


@router.post("/inventory/{item_id}/photo")
async def upload_item_photo(
    item_id: int,
    file: UploadFile = File(...),
    staff: User = Depends(require_roles("Technician", "Administrator")),
    db: Session = Depends(get_db),
):
    item = db.query(Item).filter(Item.id == item_id, Item.is_removed == False).first()
    if not item:
        raise HTTPException(status_code=404, detail="Item not found.")
    old_path = item.photo_path
    rel_path = await save_image_upload(file, "items")
    item.photo_path = rel_path
    write_audit(db, staff, "Upload item photo", item.name, f"Updated photo for '{item.name}'")
    db.commit()
    delete_upload(old_path)
    return {"photo_url": f"/uploads/{rel_path}", "message": "Item photo uploaded."}


@router.post("/inventory/{item_id}/restock")
def restock_item(
    item_id: int,
    payload: RestockIn,
    staff: User = Depends(require_roles("Technician", "Administrator")),
    db: Session = Depends(get_db),
):
    item = db.query(Item).options(joinedload(Item.units)).filter(Item.id == item_id, Item.is_removed == False).first()
    if not item:
        raise HTTPException(status_code=404, detail="Item not found.")

    with atomic_write_tx(db):
        if item.type == "consumable":
            if payload.quantity_to_add <= 0:
                raise HTTPException(status_code=400, detail="Quantity to add must be greater than 0.")
            item.quantity += payload.quantity_to_add
            write_audit(db, staff, "Restock", item.name, f"Added {payload.quantity_to_add} units (new total: {item.quantity})")
        else:
            serials = [s.strip() for s in payload.new_serial_ids if s.strip()]
            if not serials:
                raise HTTPException(status_code=400, detail="Provide at least one unique Serial / Asset ID for new equipment units.")
            for sid in serials:
                if db.query(EquipmentUnit).filter(EquipmentUnit.serial_id == sid).first():
                    raise HTTPException(status_code=409, detail=f"Serial ID '{sid}' already exists.")
                db.add(EquipmentUnit(item_id=item.id, serial_id=sid, status="Available"))
            write_audit(db, staff, "Restock", item.name, f"Added {len(serials)} new unit(s): {', '.join(serials)}")

    db.refresh(item)
    return {"message": "Restock completed.", "item": _serialize_item_summary(db, item, get_settings(db), include_units=True)}


@router.post("/inventory/units/{unit_id}/maintenance")
def set_unit_under_maintenance(
    unit_id: int,
    staff: User = Depends(require_roles("Technician", "Administrator")),
    db: Session = Depends(get_db),
):
    unit = db.get(EquipmentUnit, unit_id)
    if not unit or unit.is_removed:
        raise HTTPException(status_code=404, detail="Equipment unit not found.")
    if unit.status != "Damaged":
        raise HTTPException(status_code=400, detail="Only units with 'Damaged' status can be moved to 'Under Maintenance' here.")
    unit.status = "Under Maintenance"
    write_audit(db, staff, "Set Under Maintenance", unit.serial_id, f"Moved damaged unit {unit.serial_id} to Under Maintenance")
    db.commit()
    return {"message": f"Unit {unit.serial_id} set to Under Maintenance.", "serial_id": unit.serial_id, "status": unit.status}


@router.delete("/inventory/{item_id}")
def remove_inventory_item(
    item_id: int,
    staff: User = Depends(require_roles("Technician", "Administrator")),
    db: Session = Depends(get_db),
):
    item = db.query(Item).options(joinedload(Item.units)).filter(Item.id == item_id, Item.is_removed == False).first()
    if not item:
        raise HTTPException(status_code=404, detail="Item not found.")

    blockers = []
    active_loans = db.query(Loan).filter(Loan.item_id == item.id, Loan.status.in_(["On loan", "Overdue"])).all()
    for ln in active_loans:
        blockers.append(f"Active loan {ln.code}")
    approved_reqs = db.query(Request).filter(Request.item_id == item.id, Request.status == "Approved").all()
    for rq in approved_reqs:
        blockers.append(f"Approved request {rq.code}")
    approved_quotas = db.query(CourseQuota).filter(CourseQuota.item_id == item.id, CourseQuota.status == "Approved").all()
    for qt in approved_quotas:
        blockers.append(f"Approved course quota {qt.code}")

    if blockers:
        raise HTTPException(
            status_code=409,
            detail={"message": "Item cannot be removed while it has active loans or approved requests.", "blockers": blockers},
        )

    with atomic_write_tx(db):
        item.is_removed = True
        for u in item.units:
            u.is_removed = True
        write_audit(db, staff, "Remove item", item.name, f"Removed '{item.name}' from active catalog (historical records preserved)")

    return {"message": f"Item '{item.name}' removed from active catalog."}
