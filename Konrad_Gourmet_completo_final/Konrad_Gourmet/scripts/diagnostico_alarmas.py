"""Explica por qué una alarma de inventario enviaría (o no) un correo. SOLO LEE: no modifica nada.

Uso (desde la carpeta del proyecto):   python scripts/diagnostico_alarmas.py
Guárdalo como scripts/diagnostico_alarmas.py.
"""
import sys
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import select  # noqa: E402

from app import models  # noqa: F401,E402
from app.core.config import settings  # noqa: E402
from app.core.database import SessionLocal  # noqa: E402
from app.models.branch import Branch  # noqa: E402
from app.models.inventory import Alarm, InventoryItem  # noqa: E402
from app.models.order import Order  # noqa: E402
from app.models.system_log import EmailLog  # noqa: E402
from app.models.user import User  # noqa: E402
from app.services.parameter_service import ParameterService  # noqa: E402

print("Base de datos que usa la app:", settings.database_url)
print("EMAIL_BACKEND:", settings.email_backend)

with SessionLocal() as db:
    umbral = ParameterService(db).get_decimal("umbral_alarma_inventario")
    print(f"Umbral de alarma: {umbral} %\n")

    print("1) Jefes de cocina ACTIVOS por sucursal (son los destinatarios de la alarma)")
    sucursales = db.scalars(select(Branch).order_by(Branch.id)).all()
    for b in sucursales:
        jefes = db.scalars(select(User).where(User.role == "jefe_cocina", User.is_active.is_(True),
                                              User.branch_id == b.id)).all()
        print(f"   - {b.name} (id {b.id}):", ", ".join(j.email for j in jefes) if jefes else "SIN JEFE DE COCINA -> no se envía nada")
    sin_sucursal = db.scalars(select(User).where(User.role == "jefe_cocina", User.branch_id.is_(None))).all()
    for j in sin_sucursal:
        print(f"   ! {j.email} es jefe de cocina pero NO tiene sucursal asignada: no recibe alarmas")

    print("\n2) Inventario (stock actual vs. referencia)")
    items = db.scalars(select(InventoryItem).order_by(InventoryItem.branch_id, InventoryItem.id)).all()
    if not items:
        print("   (vacío: no hay inventario cargado)")
    for i in items:
        ref, act = Decimal(str(i.reference_qty)), Decimal(str(i.current_qty))
        pct = (act / ref * 100) if ref > 0 else None
        marca = "BAJO el umbral" if pct is not None and pct <= umbral else "ok"
        print(f"   - sucursal {i.branch_id} | {i.ingredient.name}: {act} / {ref}"
              + (f" = {pct:.0f} %" if pct is not None else "") + f"  -> {marca}")

    print("\n3) Alarmas abiertas (mientras exista una abierta NO se crea otra ni se envía otro correo)")
    abiertas = db.scalars(select(Alarm).where(Alarm.is_resolved.is_(False))).all()
    if not abiertas:
        print("   (ninguna)")
    for a in abiertas:
        print(f"   - sucursal {a.branch_id} | {a.ingredient.name} | {a.created_at:%Y-%m-%d %H:%M} UTC | {a.message}")

    print("\n4) Pedidos listos para descontar (PREPARADO/VENDIDO sin procesar)")
    pendientes = db.scalars(select(Order).where(Order.processed_at.is_(None),
                                                Order.status.in_(("PREPARADO", "VENDIDO")))).all()
    print("   ", len(pendientes), "pedido(s)")

    print("\n5) Últimos correos registrados")
    correos = db.scalars(select(EmailLog).order_by(EmailLog.id.desc()).limit(8)).all()
    if not correos:
        print("   (ninguno: la aplicación nunca intentó enviar un correo con esta base de datos)")
    for c in correos:
        estado = "ENTREGADO" if c.delivered else f"FALLÓ: {c.error}"
        print(f"   - {c.sent_at:%Y-%m-%d %H:%M} UTC -> {c.to_address} | {c.subject} | {estado}")
