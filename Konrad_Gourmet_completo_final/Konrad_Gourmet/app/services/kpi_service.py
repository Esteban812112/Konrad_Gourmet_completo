from datetime import timedelta
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.units import a_unidad_de_familia, familia
from app.core.utils import utcnow
from app.models.branch import Branch
from app.models.dish import Dish
from app.models.enums import CotizacionEstado, PedidoEstado
from app.models.food_request import FoodRequest, FoodRequestItem
from app.models.ingredient import Ingredient
from app.models.inventory import Alarm
from app.models.order import Order, OrderItem
from app.models.purchasing import PurchaseOrder, Quotation, QuotationItem, Supplier


class KpiService:
    """Indicadores del tablero BAM para el Director comercial (requerimiento 8)."""

    def __init__(self, db: Session):
        self.db = db

    def summary(self, *, days: int = 30, branch_id: int | None = None) -> dict:
        desde = utcnow() - timedelta(days=days)

        def filtrar(consulta, columna_sucursal):
            return consulta.where(columna_sucursal == branch_id) if branch_id is not None else consulta

        base = filtrar(select(Order).where(Order.created_at >= desde), Order.branch_id).subquery()
        pedidos, ventas = self.db.execute(
            select(func.count(base.c.id), func.coalesce(func.sum(base.c.total), 0))
        ).one()
        ventas = Decimal(str(ventas))

        por_dia = self.db.execute(
            filtrar(
                select(func.date(Order.created_at), func.count(Order.id), func.sum(Order.total))
                .where(Order.created_at >= desde),
                Order.branch_id,
            ).group_by(func.date(Order.created_at)).order_by(func.date(Order.created_at))
        ).all()

        top = self.db.execute(
            filtrar(
                select(Dish.name, func.sum(OrderItem.quantity).label("unidades"))
                .join(OrderItem, OrderItem.dish_id == Dish.id)
                .join(Order, Order.id == OrderItem.order_id)
                .where(Order.created_at >= desde),
                Order.branch_id,
            ).group_by(Dish.name).order_by(func.sum(OrderItem.quantity).desc()).limit(5)
        ).all()

        pendientes = self.db.scalar(
            filtrar(select(func.count(Order.id)).where(
                Order.processed_at.is_(None), Order.status.in_(PedidoEstado.CONSUMEN_INVENTARIO)), Order.branch_id)
        )
        alarmas = self.db.scalar(
            filtrar(select(func.count(Alarm.id)).where(Alarm.is_resolved.is_(False)), Alarm.branch_id)
        )
        solicitudes = self.db.execute(
            filtrar(select(FoodRequest.status, func.count(FoodRequest.id)), FoodRequest.branch_id).group_by(FoodRequest.status)
        ).all()
        cotizaciones = self.db.execute(
            select(Quotation.status, func.count(Quotation.id)).group_by(Quotation.status)
        ).all()
        oc_cantidad, oc_total = self.db.execute(
            select(func.count(PurchaseOrder.id), func.coalesce(func.sum(PurchaseOrder.total), 0))
        ).one()

        return {
            "periodo_dias": days,
            "pedidos": pedidos,
            "ventas_totales": ventas,
            "ticket_promedio": (ventas / pedidos) if pedidos else Decimal(0),
            "ventas_por_dia": [{"fecha": str(f), "pedidos": c, "ventas": Decimal(str(v or 0))} for f, c, v in por_dia],
            "platos_mas_vendidos": [{"plato": n, "unidades": int(u)} for n, u in top],
            "pedidos_pendientes_de_descuento": pendientes or 0,
            "alarmas_inventario_abiertas": alarmas or 0,
            "solicitudes_por_estado": {s: c for s, c in solicitudes},
            "cotizaciones_por_estado": {s: c for s, c in cotizaciones},
            "ordenes_compra": {"cantidad": oc_cantidad, "total": Decimal(str(oc_total))},
            "kpis_negocio": self.business_kpis(),
        }

    # --- KPIs definidos en el enunciado (req. 6) -------------------------------------------
    # Ventanas fijas: "último mes" = 30 días y "último año" = 365 días, independientes del
    # filtro `days` del tablero (periodos móviles, no mes/año calendario). "Demanda" = cantidad total
    # solicitada en las solicitudes de alimentos, en unidades comparables (supuesto Grupo 1, ver docs).
    VENTANA_MES = 30
    VENTANA_ANIO = 365

    def business_kpis(self) -> dict:
        ahora = utcnow()
        productos = self.ranking_productos(ahora - timedelta(days=self.VENTANA_MES))
        sucursales = self._ranking_sucursales(ahora - timedelta(days=self.VENTANA_MES))
        proveedores = self._ranking_proveedores(ahora - timedelta(days=self.VENTANA_ANIO))
        return {
            "producto_mayor_demanda_mes": productos[0] if productos else None,
            "ranking_productos_mes": productos,
            "restaurante_mayor_demanda_mes": sucursales[0] if sucursales else None,
            "ranking_sucursales_mes": sucursales,
            "proveedor_mejores_precios_anio": proveedores[0] if proveedores else None,
            "ranking_proveedores_anio": proveedores,
        }

    def ranking_productos(self, desde) -> list[dict]:
        """Producto de mayor demanda = mayor CANTIDAD TOTAL solicitada en el periodo.

        Las cantidades se normalizan a la unidad de referencia de su familia (kg, l, unidad) para sumarlas y
        compararlas; productos de familias distintas no se comparan entre sí (no tiene sentido kg vs litros),
        así que el ranking se ordena dentro de cada familia y se muestra el nº de solicitudes de cada producto.
        """
        filas = self.db.execute(
            select(Ingredient.id, Ingredient.name, Ingredient.unit,
                   func.count(func.distinct(FoodRequest.id)), func.sum(FoodRequestItem.quantity))
            .join(FoodRequestItem, FoodRequestItem.ingredient_id == Ingredient.id)
            .join(FoodRequest, FoodRequest.id == FoodRequestItem.request_id)
            .where(FoodRequest.created_at >= desde)
            .group_by(Ingredient.id, Ingredient.name, Ingredient.unit)
        ).all()
        productos = []
        for _id, nombre, unidad, solicitudes, cantidad in filas:
            normalizada, unidad_ref = a_unidad_de_familia(cantidad, unidad)
            productos.append({"producto": nombre, "unidad": unidad, "solicitudes": int(solicitudes),
                              "cantidad": Decimal(str(cantidad)), "cantidad_normalizada": normalizada,
                              "unidad_comparable": unidad_ref, "familia": familia(unidad)})
        return self._ordenar_por_familia(productos, "producto")

    def _ranking_sucursales(self, desde) -> list[dict]:
        """Sucursal de mayor demanda = mayor cantidad total solicitada (misma normalización que los productos).

        Como una sucursal pide productos de varias familias, la cantidad se suma por familia; el ranking principal
        usa la familia con más cantidad solicitada en total (la dominante). Se muestran también el nº de
        solicitudes y la cantidad por familia.
        """
        filas = self.db.execute(
            select(Branch.id, Branch.name, Ingredient.unit, func.sum(FoodRequestItem.quantity))
            .join(FoodRequest, FoodRequest.branch_id == Branch.id)
            .join(FoodRequestItem, FoodRequestItem.request_id == FoodRequest.id)
            .join(Ingredient, Ingredient.id == FoodRequestItem.ingredient_id)
            .where(FoodRequest.created_at >= desde)
            .group_by(Branch.id, Branch.name, Ingredient.unit)
        ).all()
        solicitudes = dict(self.db.execute(
            select(FoodRequest.branch_id, func.count(FoodRequest.id)).where(FoodRequest.created_at >= desde)
            .group_by(FoodRequest.branch_id)).all())
        por_sucursal: dict[int, dict] = {}
        for sid, nombre, unidad, cantidad in filas:
            normalizada, unidad_ref = a_unidad_de_familia(cantidad, unidad)
            registro = por_sucursal.setdefault(sid, {
                "sucursal": nombre, "solicitudes": int(solicitudes.get(sid, 0)), "por_familia": {}})
            fam = registro["por_familia"].setdefault(familia(unidad), {"cantidad": Decimal(0), "unidad": unidad_ref})
            fam["cantidad"] += normalizada
        if not por_sucursal:
            return []
        totales: dict[str, Decimal] = {}
        for registro in por_sucursal.values():
            for fam, dato in registro["por_familia"].items():
                totales[fam] = totales.get(fam, Decimal(0)) + dato["cantidad"]
        dominante = max(totales, key=lambda f: (totales[f], f))
        ranking = []
        for registro in por_sucursal.values():
            principal = registro["por_familia"].get(dominante, {"cantidad": Decimal(0), "unidad": ""})
            ranking.append({**registro, "familia": dominante, "cantidad": principal["cantidad"],
                            "unidad": principal["unidad"]})
        ranking.sort(key=lambda r: (-r["cantidad"], -r["solicitudes"], r["sucursal"]))
        return ranking[:5]

    @staticmethod
    def _ordenar_por_familia(productos: list[dict], clave_nombre: str) -> list[dict]:
        """Ordena de mayor a menor cantidad normalizada. El primero es el de la familia con más demanda total."""
        if not productos:
            return []
        totales: dict[str, Decimal] = {}
        for p in productos:
            totales[p["familia"]] = totales.get(p["familia"], Decimal(0)) + p["cantidad_normalizada"]
        dominante = max(totales, key=lambda f: (totales[f], f))
        productos.sort(key=lambda p: (p["familia"] != dominante, -p["cantidad_normalizada"], -p["solicitudes"], p[clave_nombre]))
        return productos[:5]

    def _ranking_proveedores(self, desde) -> list[dict]:
        """Proveedor con mejores precios: índice ponderado (ofrecido ÷ estándar del Ministerio × 100).

        Solo cuentan cotizaciones OPCIONADAS validadas en la ventana: las RECHAZADAS son caras y las
        SOSPECHOSAS no son confiables. Menor índice = mejor precio (100 = igual al Ministerio).
        """
        filas = self.db.execute(
            select(Supplier.name, QuotationItem.quantity, QuotationItem.offered_unit_price,
                   QuotationItem.standard_unit_price)
            .join(Quotation, Quotation.supplier_id == Supplier.id)
            .join(QuotationItem, QuotationItem.quotation_id == Quotation.id)
            .where(
                Quotation.status == CotizacionEstado.OPCIONADA,
                Quotation.validated_at >= desde,
                QuotationItem.offered_unit_price.is_not(None),
                QuotationItem.standard_unit_price.is_not(None),
            )
        ).all()
        acumulado: dict[str, list[Decimal]] = {}
        for nombre, cantidad, ofrecido, estandar in filas:
            total = acumulado.setdefault(nombre, [Decimal(0), Decimal(0), Decimal(0)])
            cantidad = Decimal(str(cantidad))
            total[0] += Decimal(str(ofrecido)) * cantidad
            total[1] += Decimal(str(estandar)) * cantidad
            total[2] += 1
        ranking = [
            {"proveedor": n, "indice_precio": (t[0] / t[1] * 100).quantize(Decimal("0.01")), "lineas": int(t[2])}
            for n, t in acumulado.items() if t[1] > 0
        ]
        return sorted(ranking, key=lambda r: (r["indice_precio"], r["proveedor"]))
