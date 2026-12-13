from sqlalchemy import (
    Column, Integer, String, Text, Boolean,
    ForeignKey, Numeric
)
from sqlalchemy.orm import relationship
from app.core.database import Base


class Dish(Base):
    __tablename__ = "dishes"

    id = Column(Integer, primary_key=True, index=True)

    name = Column(String(150), nullable=False)
    description = Column(Text)

    price = Column(Numeric(12, 2), nullable=False)

    category_id = Column(
        Integer,
        ForeignKey("categories.id"),
        nullable=False
    )

    is_active = Column(Boolean, default=True)

    # Sucursal dueña del plato (obligatoria: cada jefe de cocina administra el menú de su sucursal).
    # En bases de datos anteriores la columna puede contener NULL (platos "generales"); ver
    # app/core/migrations.py. Los datos nuevos siempre llevan sucursal.
    branch_id = Column(Integer, ForeignKey("branches.id"), nullable=False, index=True)

    category = relationship("Category")

    ingredients = relationship(
        "DishIngredient",
        back_populates="dish",
        cascade="all, delete-orphan"
    )