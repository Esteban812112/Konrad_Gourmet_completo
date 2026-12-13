from collections import OrderedDict
from decimal import Decimal

from sqlalchemy.orm import Session

from app.core.units import convertir
from app.core.utils import utcnow
from app.decorators import auditar, registrar_errores
from app.models.branch import Branch
from app.models.enums import PedidoEstado
from app.models.order import Order, OrderItem, OrderItemIngredient
from app.repositories.menu_repository import MenuRepository
from app.repositories.order_repository import OrderRepository

# Transiciones permitidas. CANCELADO solo antes de preparar; PREPARADO → VENDIDO; REGISTRADO → VENDIDO
# (venta directa) también se permite y cuenta como consumo igual que PREPARADO.
_TRANSICIONES = {
    PedidoEstado.REGISTRADO: {PedidoEstado.PREPARADO, PedidoEstado.VENDIDO, PedidoEstado.CANCELADO},
    PedidoEstado.PREPARADO: {PedidoEstado.VENDIDO},
    PedidoEstado.VENDIDO: set(),
    PedidoEstado.CANCELADO: set(),
}


class PedidoService:
    """Registro de pedidos (requerimiento 2). El descuento de inventario es diario (A2)."""

    def __init__(self, db: Session):
        self.db = db
        self.repository = OrderRepository(db)
        self.menu = MenuRepository(db)

    @registrar_errores
    @auditar("CREAR_PEDIDO", "Pedido")
    def create_order(
        self, *, branch_id: int, waiter_id: int | None, items: list[tuple[int, int]],
        table_label: str | None = None, actor_id: int | None = None,
    ) -> Order:
        branch = self.db.get(Branch, branch_id)
        if not branch or not branch.is_active:
            raise ValueError("La sucursal no existe o está inactiva.")
        mesa = (table_label or "").strip()
        if not mesa:
            raise ValueError("Indica la mesa del pedido.")
        if not items:
            raise ValueError("El pedido debe tener al menos un plato.")

        cantidades: "OrderedDict[int, int]" = OrderedDict()
        for dish_id, qty in items:
            if qty <= 0:
                raise ValueError("Las cantidades deben ser mayores que cero.")
            cantidades[dish_id] = cantidades.get(dish_id, 0) + qty

        order = Order(branch_id=branch_id, waiter_id=waiter_id, table_label=mesa)
        total = Decimal(0)
        for dish_id, qty in cantidades.items():
            dish = self.menu.get_dish(dish_id)
            if not dish:
                raise ValueError(f"El plato {dish_id} no existe.")
            if not dish.is_active:
                raise ValueError(f"El plato «{dish.name}» no está disponible.")
            if dish.branch_id != branch_id:
                raise ValueError(f"El plato «{dish.name}» no pertenece a esta sucursal.")
            linea = OrderItem(dish_id=dish_id, quantity=qty, unit_price=dish.price)
            # Copia de la receta vigente: si luego cambia la receta, este pedido descuenta lo que se usó.
            for receta in dish.ingredients:
                unidad = receta.unit or receta.ingredient.unit
                linea.ingredients.append(OrderItemIngredient(
                    ingredient_id=receta.ingredient_id, quantity=Decimal(str(receta.quantity)), unit=unidad))
            order.items.append(linea)
            total += Decimal(str(dish.price)) * qty
        order.total = total
        self.repository.add(order)
        self.db.commit()
        return order

    @registrar_errores
    @auditar("CAMBIAR_ESTADO_PEDIDO", "Pedido",
             detalle=lambda o: f"pedido_id={o.id}, estado={o.status}")
    def change_status(self, order_id: int, nuevo_estado: str, *, branch_id: int | None = None,
                      actor_id: int | None = None) -> Order:
        """REGISTRADO → PREPARADO → VENDIDO, o CANCELADO desde REGISTRADO.

        No toca el inventario: el descuento diario toma los pedidos PREPARADO/VENDIDO sin procesar,
        así que un pedido que pasa de PREPARADO a VENDIDO no se descuenta dos veces.
        """
        order = self.repository.get(order_id)
        if not order or (branch_id is not None and order.branch_id != branch_id):
            raise ValueError("El pedido no existe.")
        if nuevo_estado not in _TRANSICIONES:
            raise ValueError(f"Estado de pedido desconocido: {nuevo_estado}.")
        if nuevo_estado not in _TRANSICIONES[order.status]:
            raise ValueError(f"No se puede pasar un pedido de {order.status} a {nuevo_estado}.")
        ahora = utcnow()
        order.status = nuevo_estado
        if nuevo_estado == PedidoEstado.PREPARADO:
            order.prepared_at = ahora
        elif nuevo_estado == PedidoEstado.VENDIDO:
            order.sold_at = ahora
            order.prepared_at = order.prepared_at or ahora   # venta directa: también se preparó
        elif nuevo_estado == PedidoEstado.CANCELADO:
            order.cancelled_at = ahora
        self.db.commit()
        return order

    def list_orders(self, branch_id: int | None = None, limit: int = 100,
                    waiter_id: int | None = None) -> list[Order]:
        return self.repository.list_orders(branch_id, limit, waiter_id)


def cantidad_en_unidad_base(cantidad, unidad: str, ingrediente) -> Decimal:
    """Cantidad (ya multiplicada por el pedido) expresada en la unidad base del ingrediente."""
    return convertir(cantidad, unidad, ingrediente.unit)
