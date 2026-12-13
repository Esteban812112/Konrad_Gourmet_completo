from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core import permissions as perm
from app.core.auth import require_roles, resolve_branch_id, visible_branch_id
from app.core.database import get_db
from app.models.user import User
from app.routes._common import bad_request
from app.schemas.operations import StockSet
from app.schemas.serializers import alarm_dict, inventory_dict, shortage_dict
from app.services.inventario_service import InventarioService

router = APIRouter(prefix="/api/inventory", tags=["Inventario"])


@router.get("")
def list_inventory(branch_id: int | None = None, user: User = Depends(require_roles(*perm.INVENTARIO)),
                   db: Session = Depends(get_db)):
    return [inventory_dict(i) for i in InventarioService(db).list_items(visible_branch_id(user, branch_id))]


@router.put("")
def set_stock(payload: StockSet, user: User = Depends(require_roles(*perm.INVENTARIO)), db: Session = Depends(get_db)):
    try:
        item = InventarioService(db).set_stock(
            branch_id=resolve_branch_id(user, payload.branch_id), ingredient_id=payload.ingredient_id,
            current_qty=payload.current_qty, reference_qty=payload.reference_qty, actor_id=user.id)
        return inventory_dict(item)
    except ValueError as exc:
        raise bad_request(exc)


@router.get("/alarms")
def list_alarms(branch_id: int | None = None, only_open: bool = True,
                user: User = Depends(require_roles(*perm.INVENTARIO)),
                db: Session = Depends(get_db)):
    return [alarm_dict(a) for a in InventarioService(db).list_alarms(visible_branch_id(user, branch_id), only_open)]


@router.get("/shortages")
def list_shortages(branch_id: int | None = None, only_open: bool = True,
                   user: User = Depends(require_roles(*perm.INVENTARIO)), db: Session = Depends(get_db)):
    """Faltantes registrados por el descuento diario: qué producto hay que reponer y cuánto faltó."""
    return [shortage_dict(s) for s in InventarioService(db).list_shortages(visible_branch_id(user, branch_id), only_open)]


@router.post("/run-daily-discount")
def run_daily_discount(user: User = Depends(require_roles(*perm.INVENTARIO)), db: Session = Depends(get_db)):
    """Disparo manual del descuento diario (útil en la demo); el automático lo ejecuta el planificador."""
    resumen = InventarioService(db).run_daily_discount(
        branch_id=visible_branch_id(user), actor_id=user.id)
    return {"pedidos_procesados": resumen.pedidos_procesados,
            "ingredientes_descontados": resumen.ingredientes_descontados,
            "alarmas_nuevas": resumen.alarmas_nuevas,
            "sin_inventario": resumen.sin_inventario, "faltantes": resumen.faltantes,
            "faltantes_registrados": resumen.faltantes_registrados}
