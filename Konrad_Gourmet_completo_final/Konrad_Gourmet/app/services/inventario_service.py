from collections import defaultdict
from dataclasses import dataclass, field
from decimal import Decimal

from sqlalchemy.orm import Session

from app.core.logger import get_logger
from app.core.utils import utcnow
from app.decorators import auditar, registrar_errores
from app.factories.notificador import NotificadorFactory
from app.models.branch import Branch
from app.models.ingredient import Ingredient
from app.core.units import convertir
from app.models.enums import FaltanteMotivo
from app.models.inventory import Alarm, InventoryItem, InventoryShortage
from app.repositories.inventory_repository import InventoryRepository
from app.services.parameter_service import ParameterService


@dataclass
class DescuentoResumen:
    pedidos_procesados: int = 0
    ingredientes_descontados: int = 0
    alarmas_nuevas: int = 0
    sin_inventario: list[str] = field(default_factory=list)
    faltantes: list[str] = field(default_factory=list)
    faltantes_registrados: int = 0
    id = None  # compatibilidad con @auditar


class InventarioService:
    """Inventario por sucursal e ingrediente, descuento diario y alarma (requerimiento 4)."""

    def __init__(self, db: Session):
        self.db = db
        self.repository = InventoryRepository(db)
        self.parametros = ParameterService(db)

    def list_items(self, branch_id: int | None = None) -> list[InventoryItem]:
        return self.repository.list_items(branch_id)

    def list_shortages(self, branch_id: int | None = None, only_open: bool = True) -> list[InventoryShortage]:
        return self.repository.list_shortages(branch_id, only_open)

    def count_open_alarms(self, branch_id: int | None = None) -> int:
        return self.repository.count_open_alarms(branch_id)

    def list_alarms(self, branch_id: int | None = None, only_open: bool = True) -> list[Alarm]:
        return self.repository.list_alarms(branch_id, only_open)

    def _bajo_umbral(self, item: InventoryItem) -> bool:
        umbral = self.parametros.get_decimal("umbral_alarma_inventario")
        return item.reference_qty > 0 and item.current_qty <= item.reference_qty * umbral / Decimal(100)

    def _crear_alarmas_stock_bajo(self, branch_id: int | None = None) -> list[tuple[Alarm, InventoryItem]]:
        """Crea alarmas para existencias que ya están bajo el umbral, aunque no haya pedidos nuevos."""
        nuevas: list[tuple[Alarm, InventoryItem]] = []
        umbral = self.parametros.get_decimal("umbral_alarma_inventario")
        for item in self.repository.list_items(branch_id):
            if not self._bajo_umbral(item):
                continue
            if self.repository.open_alarm(item.branch_id, item.ingredient_id) is not None:
                continue
            porcentaje = item.current_qty / item.reference_qty * Decimal(100)
            mensaje = (
                f"Stock bajo de {item.ingredient.name}: {item.current_qty} "
                f"({porcentaje:.1f}% de la referencia {item.reference_qty}; "
                f"umbral {umbral}%). Se requiere reposición."
            )
            alarma = self.repository.add_alarm(Alarm(
                branch_id=item.branch_id,
                ingredient_id=item.ingredient_id,
                message=mensaje,
            ))
            nuevas.append((alarma, item))
        return nuevas

    @registrar_errores
    @auditar("AJUSTAR_INVENTARIO", "Inventario")
    def set_stock(
        self, *, branch_id: int, ingredient_id: int, current_qty, reference_qty=None, actor_id: int | None = None
    ) -> InventoryItem:
        current_qty = Decimal(str(current_qty))
        if current_qty < 0:
            raise ValueError("La cantidad no puede ser negativa.")
        if reference_qty is not None and Decimal(str(reference_qty)) <= 0:
            raise ValueError("El stock de referencia debe ser mayor que cero.")
        if not self.db.get(Branch, branch_id):
            raise ValueError("La sucursal no existe.")
        if not self.db.get(Ingredient, ingredient_id):
            raise ValueError("El ingrediente no existe.")
        item = self.repository.get_item(branch_id, ingredient_id)
        if item is None:
            if reference_qty is None:
                raise ValueError("Para un ingrediente nuevo en inventario indica el stock de referencia.")
            item = self.repository.add_item(
                InventoryItem(branch_id=branch_id, ingredient_id=ingredient_id,
                              current_qty=current_qty, reference_qty=Decimal(str(reference_qty)))
            )
        else:
            item.current_qty = current_qty
            if reference_qty is not None:
                item.reference_qty = Decimal(str(reference_qty))
        # Crear una alarma cuando el stock queda en el umbral o por debajo.
        # Se evita duplicar alarmas abiertas para el mismo producto y sucursal.
        nuevas: list[tuple[Alarm, InventoryItem | None]] = []
        if self._bajo_umbral(item):
            alarma = self.repository.open_alarm(branch_id, ingredient_id)
            if alarma is None:
                umbral = self.parametros.get_decimal("umbral_alarma_inventario")
                porcentaje = (item.current_qty / item.reference_qty * Decimal(100)) if item.reference_qty > 0 else Decimal(0)
                mensaje = (
                    f"Stock bajo de {item.ingredient.name}: {item.current_qty} "
                    f"({porcentaje:.1f}% de la referencia {item.reference_qty}; "
                    f"umbral {umbral}%). Se requiere reposición."
                )
                nueva = self.repository.add_alarm(
                    Alarm(
                        branch_id=branch_id,
                        ingredient_id=ingredient_id,
                        message=mensaje,
                    )
                )
                nuevas.append((nueva, item))
        else:
            # Si se repuso el stock por encima del umbral, resolver la alarma abierta.
            alarma = self.repository.open_alarm(branch_id, ingredient_id)
            if alarma:
                alarma.is_resolved = True
            # Con el stock repuesto, los faltantes de ese producto dejan de estar pendientes.
            for faltante in self.repository.open_shortages(branch_id, ingredient_id):
                faltante.is_resolved = True
                faltante.resolved_at = utcnow()

        self.db.commit()

        # Enviar notificación después de guardar la alarma.
        if nuevas:
            self._notificar(nuevas)

        return item

    @registrar_errores
    @auditar(
        "DESCUENTO_DIARIO", "Inventario",
        detalle=lambda r: (f"pedidos={r.pedidos_procesados}, descontados={r.ingredientes_descontados}, "
                           f"alarmas={r.alarmas_nuevas}, faltantes={r.faltantes_registrados}"),
    )
    def run_daily_discount(self, *, branch_id: int | None = None, up_to=None, actor_id: int | None = None) -> DescuentoResumen:
        """Descuenta el consumo de los pedidos PREPARADO/VENDIDO aún no procesados (idempotente).

        - Usa la copia de la receta guardada en cada pedido (no la receta actual) y convierte las unidades
          a la unidad base del ingrediente.
        - El inventario nunca queda negativo: lo que no alcanza se guarda como faltante persistente
          (InventoryShortage), con alarma y correo al jefe de cocina.
        - Un ingrediente sin registro de inventario también genera faltante y alarma; ese consumo no se
          da por descontado en silencio.
        """
        resumen = DescuentoResumen()
        pedidos = self.repository.pending_orders(branch_id, up_to)
        if not pedidos:
            # También revisa el stock existente: no debe depender de que haya pedidos para alertar.
            nuevas = self._crear_alarmas_stock_bajo(branch_id)
            resumen.alarmas_nuevas = len(nuevas)
            if nuevas:
                self.db.commit()
                self._notificar(nuevas)
            return resumen

        tocados: dict[tuple[int, int], dict] = {}   # (sucursal, ingrediente) → {"nombre", "faltante", "sin_registro"}
        for pedido in pedidos:                      # en orden de llegada: el stock disponible se reparte así
            for (ingrediente, cantidad) in self._consumo_del_pedido(pedido):
                clave = (pedido.branch_id, ingrediente.id)
                estado = tocados.setdefault(clave, {"nombre": ingrediente.name, "faltante": False, "sin_registro": False})
                item = self.repository.get_item(*clave)
                if item is None:
                    estado["sin_registro"] = True
                    self.repository.add_shortage(InventoryShortage(
                        branch_id=pedido.branch_id, ingredient_id=ingrediente.id, order_id=pedido.id,
                        missing_qty=cantidad, reason=FaltanteMotivo.SIN_INVENTARIO))
                    resumen.faltantes_registrados += 1
                    etiqueta = f"{ingrediente.name} (sucursal {pedido.branch_id})"
                    if etiqueta not in resumen.sin_inventario:
                        resumen.sin_inventario.append(etiqueta)
                    continue
                descontado = min(item.current_qty, cantidad)
                faltante = cantidad - descontado
                item.current_qty = item.current_qty - descontado
                resumen.ingredientes_descontados += 1
                if faltante > 0:
                    estado["faltante"] = True
                    self.repository.add_shortage(InventoryShortage(
                        branch_id=pedido.branch_id, ingredient_id=ingrediente.id, order_id=pedido.id,
                        missing_qty=faltante, reason=FaltanteMotivo.STOCK_INSUFICIENTE))
                    resumen.faltantes_registrados += 1
                    if ingrediente.name not in resumen.faltantes:
                        resumen.faltantes.append(ingrediente.name)

        nuevas: list[tuple[Alarm, InventoryItem | None]] = []
        umbral = self.parametros.get_decimal("umbral_alarma_inventario")
        for (sucursal, ingrediente_id), estado in tocados.items():
            item = self.repository.get_item(sucursal, ingrediente_id)
            if self.repository.open_alarm(sucursal, ingrediente_id) is not None:
                continue   # nunca dos alarmas abiertas para el mismo producto y sucursal
            if item is None:
                mensaje = f"Sin registro de inventario de {estado['nombre']}: el consumo no pudo descontarse."
            elif estado["faltante"]:
                mensaje = (f"Faltante de {estado['nombre']}: el stock llegó a {item.current_qty} y no alcanzó "
                           f"para cubrir los pedidos (referencia {item.reference_qty}).")
            elif self._bajo_umbral(item):
                mensaje = (f"Stock de {estado['nombre']} en {item.current_qty} "
                           f"(≤ {umbral}% de la referencia {item.reference_qty})")
            else:
                continue
            nuevas.append((self.repository.add_alarm(
                Alarm(branch_id=sucursal, ingredient_id=ingrediente_id, message=mensaje)), item))

        # Completa alertas para productos que ya estaban bajo el umbral aunque no aparezcan en estos pedidos.
        existentes = {(a.branch_id, a.ingredient_id) for a, _ in nuevas}
        for alarma, item in self._crear_alarmas_stock_bajo(branch_id):
            clave = (alarma.branch_id, alarma.ingredient_id)
            if clave not in existentes:
                nuevas.append((alarma, item))
                existentes.add(clave)

        ahora = utcnow()
        for pedido in pedidos:
            pedido.processed_at = ahora   # los faltantes ya quedaron guardados, nada se pierde
        resumen.pedidos_procesados = len(pedidos)
        resumen.alarmas_nuevas = len(nuevas)
        self.db.commit()

        self._notificar(nuevas)
        return resumen

    def _consumo_del_pedido(self, pedido) -> list[tuple[Ingredient, Decimal]]:
        """(ingrediente, cantidad en unidad base) del pedido, agregando platos y líneas repetidas.

        Pedidos anteriores a la copia de recetas no tienen snapshot: se usa la receta actual del plato.
        """
        acumulado: dict[int, list] = {}
        for linea in pedido.items:
            if linea.ingredients:
                fuentes = [(r.ingredient, r.quantity, r.unit) for r in linea.ingredients]
            else:
                fuentes = [(r.ingredient, r.quantity, r.unit or r.ingredient.unit) for r in linea.dish.ingredients]
            for ingrediente, cantidad, unidad in fuentes:
                en_base = convertir(Decimal(str(cantidad)) * linea.quantity, unidad, ingrediente.unit)
                fila = acumulado.setdefault(ingrediente.id, [ingrediente, Decimal(0)])
                fila[1] += en_base
        return [(i, c) for i, c in acumulado.values()]

    def _notificar(self, alarmas: list[tuple[Alarm, InventoryItem]]) -> None:
        """Correo al Jefe de cocina; un fallo de notificación nunca revierte el descuento."""
        for alarma, _item in alarmas:
            try:
                notificador = NotificadorFactory.crear("correo", self.db)
                for jefe in self.repository.kitchen_chiefs(alarma.branch_id):
                    notificador.enviar(jefe.email, alarma.message, asunto="Alarma de inventario")
            except Exception:
                get_logger().exception("No se pudo notificar la alarma %s", alarma.id)
