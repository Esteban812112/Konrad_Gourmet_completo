from sqlalchemy import inspect, text
from sqlalchemy.engine import Engine

# (tabla, columna, definición). Se agregan solo si faltan; los datos existentes no se tocan.
_COLUMNAS_NUEVAS = [
    ("users", "branch_id", "INTEGER REFERENCES branches(id)"),
    ("ingredients", "category_id", "INTEGER REFERENCES categories(id)"),
    ("food_request_items", "brand_id", "INTEGER REFERENCES brands(id)"),
    ("quotations", "deadline", "DATE"),
    ("dishes", "branch_id", "INTEGER REFERENCES branches(id)"),
    # Grupo 1 · paso 1 (modelos). Todas nullable/con valor por defecto para no romper datos existentes.
    ("dish_ingredients", "unit", "VARCHAR(30)"),
    ("orders", "prepared_at", "TIMESTAMP"),
    ("orders", "sold_at", "TIMESTAMP"),
    ("orders", "cancelled_at", "TIMESTAMP"),
    ("food_requests", "suggested_total", "NUMERIC(14, 2)"),
    ("food_requests", "suggested_total_at", "TIMESTAMP"),
    ("food_request_items", "standard_unit_price", "NUMERIC(14, 2)"),
    ("quotation_items", "brand_id", "INTEGER REFERENCES brands(id)"),
    ("quotations", "email_status", "VARCHAR(20) NOT NULL DEFAULT 'PENDIENTE'"),
    ("quotations", "email_error", "VARCHAR(255)"),
    ("quotations", "email_sent_at", "TIMESTAMP"),
]


def ensure_columns(engine: Engine) -> None:
    """create_all no altera tablas existentes: agrega columnas nuevas de forma idempotente.

    Solución mínima para la demo; para producción usar Alembic.
    """
    inspector = inspect(engine)
    tablas = set(inspector.get_table_names())
    for tabla, columna, definicion in _COLUMNAS_NUEVAS:
        if tabla not in tablas:
            continue
        existentes = {c["name"] for c in inspector.get_columns(tabla)}
        if columna not in existentes:
            with engine.begin() as conn:
                conn.execute(text(f"ALTER TABLE {tabla} ADD COLUMN {columna} {definicion}"))


def migrar_datos_grupo1(db) -> dict:
    """Datos anteriores al Grupo 1 (idempotente; se llama desde app.init_db).

    - Platos sin sucursal ("generales"): ahora cada plato pertenece a una sucursal. Se asignan a la primera
      sucursal activa y se COPIAN (con receta) a las demás, para que ninguna pierda su menú.
    - Pedidos sin mesa: quedan con «SIN MESA».
    - Pedidos que no están en el ciclo de vida nuevo: ya descontados quedan VENDIDO; los demás, REGISTRADO.
    """
    from sqlalchemy import select, update

    from app.models.branch import Branch
    from app.models.dish import Dish
    from app.models.dish_ingredient import DishIngredient
    from app.models.order import Order

    resumen = {"platos_asignados": 0, "platos_copiados": 0}
    sucursales = list(db.scalars(select(Branch).where(Branch.is_active.is_(True)).order_by(Branch.id)).all())
    huerfanos = list(db.scalars(select(Dish).where(Dish.branch_id.is_(None))).all()) if sucursales else []
    for plato in huerfanos:
        plato.branch_id = sucursales[0].id
        resumen["platos_asignados"] += 1
        for sucursal in sucursales[1:]:
            copia = Dish(name=plato.name, description=plato.description, price=plato.price,
                         category_id=plato.category_id, is_active=plato.is_active, branch_id=sucursal.id)
            for r in plato.ingredients:
                copia.ingredients.append(DishIngredient(ingredient_id=r.ingredient_id, quantity=r.quantity, unit=r.unit))
            db.add(copia)
            resumen["platos_copiados"] += 1
    db.execute(update(Order).where(Order.table_label.is_(None)).values(table_label="SIN MESA"))
    db.execute(update(Order).where(Order.processed_at.is_not(None), Order.status == "REGISTRADO")
               .values(status="VENDIDO"))
    db.commit()
    return resumen
