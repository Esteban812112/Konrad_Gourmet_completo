
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core import permissions as perm
from app.core.auth import (
    require_roles,
    resolve_branch_id,
    visible_branch_id,
)
from app.core.database import get_db
from app.models.user import User
from app.routes._common import bad_request
from app.schemas.operations import OrderCreate, OrderStatusUpdate
from app.schemas.serializers import order_dict
from app.services.pedido_service import PedidoService


router = APIRouter(prefix="/api/orders", tags=["Pedidos"])


@router.post("", status_code=201)
def create_order(
    payload: OrderCreate,
    user: User = Depends(require_roles(*perm.PEDIDOS)),
    db: Session = Depends(get_db),
):
    try:
        order = PedidoService(db).create_order(
            branch_id=resolve_branch_id(user, payload.branch_id),
            waiter_id=user.id,
            items=[
                (item.dish_id, item.quantity)
                for item in payload.items
            ],
            table_label=payload.table_label,
            actor_id=user.id,
        )

        return order_dict(order)

    except ValueError as exc:
        raise bad_request(exc)


@router.get("")
def list_orders(
    branch_id: int | None = None,
    user: User = Depends(require_roles(*perm.PEDIDOS_LEER)),
    db: Session = Depends(get_db),
):
    """
    El mesero ve únicamente los pedidos que registró.
    El administrador puede consultar todos y filtrar por sucursal.
    """
    waiter_id = user.id if user.role == perm.MESERO else None

    orders = PedidoService(db).list_orders(
        visible_branch_id(user, branch_id),
        waiter_id=waiter_id,
    )

    return [order_dict(order) for order in orders]


@router.patch("/{order_id}/status")
def change_order_status(
    order_id: int,
    payload: OrderStatusUpdate,
    user: User = Depends(
        require_roles(
            *perm.PEDIDOS_PREPARAR,
            *perm.PEDIDOS_VENDER_CANCELAR,
        )
    ),
    db: Session = Depends(get_db),
):
    """
    PREPARADO: lo marca el jefe de cocina.
    VENDIDO y CANCELADO: los gestiona el mesero.
    El administrador puede gestionar los estados.
    """

    status = payload.status

    estados_permitidos = {
        "PREPARADO",
        "VENDIDO",
        "CANCELADO",
    }

    if status not in estados_permitidos:
        raise HTTPException(
            status_code=400,
            detail="El estado solicitado no es válido.",
        )

    if status == "PREPARADO":
        roles_permitidos = perm.PEDIDOS_PREPARAR
    else:
        roles_permitidos = perm.PEDIDOS_VENDER_CANCELAR

    if user.role != perm.ADMIN and user.role not in roles_permitidos:
        raise HTTPException(
            status_code=403,
            detail="Tu rol no puede cambiar el pedido a ese estado.",
        )

    try:
        order = PedidoService(db).change_status(
            order_id,
            status,
            branch_id=visible_branch_id(user),
            actor_id=user.id,
        )

        return order_dict(order)

    except ValueError as exc:
        raise bad_request(exc)
