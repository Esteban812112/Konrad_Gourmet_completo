"""Conversión de entidades a diccionarios JSON (se ejecuta con la sesión de BD abierta)."""


def _iso(value):
    return value.isoformat() if value else None


def ingredient_dict(i):
    return {"id": i.id, "name": i.name, "unit": i.unit, "is_active": i.is_active,
            "category_id": i.category_id, "category": i.category.name if i.category else None}


def brand_dict(b):
    return {"id": b.id, "name": b.name, "is_active": b.is_active}


def category_dict(c):
    return {"id": c.id, "name": c.name, "description": c.description, "is_active": c.is_active}


def dish_public_dict(d):
    """Vista del mesero: lo necesario para tomar el pedido, sin recetas ni ingredientes."""
    return {
        "id": d.id, "name": d.name, "description": d.description, "price": d.price, "is_active": d.is_active,
        "category": {"id": d.category.id, "name": d.category.name} if d.category else None,
    }


def dish_dict(d):
    return {
        "id": d.id, "name": d.name, "description": d.description, "price": d.price, "is_active": d.is_active,
        "branch_id": d.branch_id,
        "category": {"id": d.category.id, "name": d.category.name} if d.category else None,
        "ingredients": [
            {"id": r.id, "ingredient_id": r.ingredient_id, "quantity": r.quantity,
             "unit": r.unit or r.ingredient.unit,
             "ingredient": {"id": r.ingredient.id, "name": r.ingredient.name, "unit": r.ingredient.unit}}
            for r in d.ingredients
        ],
    }


def order_dict(o):
    return {
        "id": o.id, "branch_id": o.branch_id, "waiter_id": o.waiter_id, "table_label": o.table_label,
        "status": o.status, "total": o.total, "created_at": _iso(o.created_at),
        "prepared_at": _iso(o.prepared_at), "sold_at": _iso(o.sold_at), "cancelled_at": _iso(o.cancelled_at),
        "descontado_en_inventario": o.processed_at is not None,
        "items": [{"dish_id": i.dish_id, "dish": i.dish.name, "quantity": i.quantity, "unit_price": i.unit_price}
                  for i in o.items],
    }


def request_dict(r):
    return {
        "id": r.id, "branch_id": r.branch_id, "branch": r.branch.name if r.branch else None,
        "requested_by": r.requester.full_name if r.requester else None,
        "status": r.status, "notes": r.notes, "created_at": _iso(r.created_at),
        "suggested_total": r.suggested_total, "suggested_total_at": _iso(r.suggested_total_at),
        "items": [{"id": i.id, "standard_unit_price": i.standard_unit_price, "ingredient_id": i.ingredient_id, "ingredient": i.ingredient.name, "unit": i.ingredient.unit,
                   "quantity": i.quantity, "brand_id": i.brand_id, "brand": i.brand.name if i.brand else None}
                  for i in r.items],
    }


def inventory_dict(i):
    return {"branch_id": i.branch_id, "ingredient_id": i.ingredient_id, "ingredient": i.ingredient.name,
            "unit": i.ingredient.unit, "current_qty": i.current_qty, "reference_qty": i.reference_qty}


def alarm_dict(a):
    return {"id": a.id, "branch_id": a.branch_id, "ingredient_id": a.ingredient_id, "ingredient": a.ingredient.name,
            "message": a.message, "is_resolved": a.is_resolved, "created_at": _iso(a.created_at)}


def shortage_dict(s):
    return {"id": s.id, "branch_id": s.branch_id, "ingredient_id": s.ingredient_id,
            "ingredient": s.ingredient.name, "unit": s.ingredient.unit, "order_id": s.order_id,
            "missing_qty": s.missing_qty, "reason": s.reason, "is_resolved": s.is_resolved,
            "created_at": _iso(s.created_at), "resolved_at": _iso(s.resolved_at)}


def quotation_dict(q):
    return {
        "id": q.id, "supplier": q.supplier.name, "status": q.status, "pdf_path": q.pdf_path,
        "created_at": _iso(q.created_at), "deadline": _iso(q.deadline), "validated_at": _iso(q.validated_at),
        "email_status": q.email_status, "email_error": q.email_error, "email_sent_at": _iso(q.email_sent_at),
        "email_enviado": q.email_status == "ENVIADO",
        "estados_por_producto": {s: sum(1 for i in q.items if i.status == s)
                                 for s in sorted({i.status for i in q.items if i.status})},
        "items": [{"item_id": i.id, "ingredient": i.ingredient.name, "unit": i.ingredient.unit,
                   "brand_id": i.brand_id, "brand": i.brand.name if i.brand else None,
                   "request_item_ids": [r.id for r in i.request_items],
                   "quantity": i.quantity, "standard_unit_price": i.standard_unit_price,
                   "offered_unit_price": i.offered_unit_price, "status": i.status} for i in q.items],
    }


def purchase_order_dict(p):
    return {"id": p.id, "quotation_id": p.quotation_id, "total": p.total, "status": p.status,
            "created_at": _iso(p.created_at)}


def parameter_dict(p):
    return {"key": p.key, "value": p.value, "description": p.description}


def audit_dict(a):
    return {"id": a.id, "user_id": a.user_id, "action": a.action, "entity": a.entity, "detail": a.detail,
            "created_at": _iso(a.created_at)}


def error_dict(e):
    return {"id": e.id, "origin": e.origin, "message": e.message, "traceback": e.traceback,
            "created_at": _iso(e.created_at)}


def email_dict(e):
    return {"id": e.id, "to": e.to_address, "subject": e.subject, "sha256": e.body_hash,
            "sent_at_utc": _iso(e.sent_at), "delivered": e.delivered, "error": e.error}


def branch_dict(b):
    return {"id": b.id, "name": b.name, "address": b.address, "is_active": b.is_active}


def supplier_dict(s):
    return {"id": s.id, "name": s.name, "email": s.email, "is_active": s.is_active}
