from decimal import Decimal
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.core import permissions as perm
from app.core.auth import require_roles
from app.core.config import settings
from app.core.database import get_db
from app.facades.compra_facade import CompraFacade
from app.models.user import User
from app.routes._common import bad_request
from app.schemas.operations import PurchaseOrderCreate, QuotationCreate, QuotationValidate, SupplierCreate
from app.schemas.serializers import purchase_order_dict, quotation_dict, supplier_dict
from app.services.admin_service import AdminService
from app.services.cotizacion_service import CotizacionService
from app.services.orden_compra_service import OrdenCompraService

router = APIRouter(prefix="/api", tags=["Compras"])




@router.get("/suppliers")
def list_suppliers(user: User = Depends(require_roles(*perm.PROVEEDORES_LEER)), db: Session = Depends(get_db)):
    return [supplier_dict(s) for s in AdminService(db).list_suppliers()]


@router.post("/suppliers", status_code=201)
def create_supplier(payload: SupplierCreate, user: User = Depends(require_roles(*perm.PROVEEDORES_ADMINISTRAR)),
                    db: Session = Depends(get_db)):
    try:
        return supplier_dict(AdminService(db).create_supplier(name=payload.name, email=str(payload.email), actor_id=user.id))
    except ValueError as exc:
        raise bad_request(exc, 409)


@router.post("/quotations", status_code=201)
def create_quotation(payload: QuotationCreate, user: User = Depends(require_roles(*perm.COTIZACIONES_CREAR)),
                     db: Session = Depends(get_db)):
    """Requerimiento 5: una sola operación de la Facade orquesta PDF, correo, Ministerio y estados."""
    try:
        quotation = CompraFacade(db).generar_solicitud_cotizacion(
            request_ids=payload.request_ids, supplier_id=payload.supplier_id, deadline=payload.deadline,
            request_item_ids=payload.request_item_ids, actor_id=user.id)
        return quotation_dict(quotation)
    except ValueError as exc:
        raise bad_request(exc)


@router.get("/quotations")
def list_quotations(status: str | None = None, user: User = Depends(require_roles(*perm.COTIZACIONES_LEER)),
                    db: Session = Depends(get_db)):
    return [quotation_dict(q) for q in CotizacionService(db).list_quotations(status)]


@router.get("/quotations/{quotation_id}/pdf")
def quotation_pdf(quotation_id: int, user: User = Depends(require_roles(*perm.COTIZACIONES_LEER)), db: Session = Depends(get_db)):
    """Sirve el PDF ya generado. La ruta vive en la BD; el archivo queda fuera de ella (A5)."""
    try:
        quotation = CotizacionService(db).get_quotation(quotation_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    if not quotation.pdf_path:
        raise HTTPException(status_code=404, detail="Esta cotización no tiene PDF.")
    base = Path(settings.pdf_dir).resolve()
    ruta = Path(quotation.pdf_path).resolve()
    try:
        ruta.relative_to(base)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail="El PDF no está disponible.") from exc
    if not ruta.is_file():
        raise HTTPException(status_code=404, detail="El PDF no está disponible.")
    return FileResponse(ruta, media_type="application/pdf", filename=ruta.name)


@router.get("/quotations/{quotation_id}")
def get_quotation(quotation_id: int, user: User = Depends(require_roles(*perm.COTIZACIONES_LEER)), db: Session = Depends(get_db)):
    try:
        return quotation_dict(CotizacionService(db).get_quotation(quotation_id))
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.post("/quotations/{quotation_id}/validate")
def validate_quotation(quotation_id: int, payload: QuotationValidate,
                       user: User = Depends(require_roles(*perm.COTIZACIONES_VALIDAR)), db: Session = Depends(get_db)):
    """Requerimiento 6: clasifica RECHAZADA / SOSPECHOSA / OPCIONADA contra el precio del Ministerio."""
    try:
        prices: dict[int, Decimal] = {p.item_id: p.offered_unit_price for p in payload.prices}
        quotation = CotizacionService(db).validate_quotation(quotation_id, prices, actor_id=user.id)
        return quotation_dict(quotation)
    except ValueError as exc:
        raise bad_request(exc)


@router.post("/purchase-orders", status_code=201)
def create_purchase_order(payload: PurchaseOrderCreate, user: User = Depends(require_roles(*perm.ORDENES_COMPRA)),
                          db: Session = Depends(get_db)):
    try:
        return purchase_order_dict(OrdenCompraService(db).create_from_quotation(payload.quotation_id, actor_id=user.id))
    except ValueError as exc:
        raise bad_request(exc)


@router.get("/purchase-orders")
def list_purchase_orders(user: User = Depends(require_roles(*perm.ORDENES_COMPRA)),
                         db: Session = Depends(get_db)):
    return [purchase_order_dict(p) for p in OrdenCompraService(db).list_orders()]
