from sqlalchemy import Boolean, Column, ForeignKey, Integer, String
from sqlalchemy.orm import relationship

from app.core.database import Base


class Ingredient(Base):
    """Producto. Pertenece a una categoría (lista desplegable dependiente: categoría → producto)."""

    __tablename__ = "ingredients"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(120), unique=True, nullable=False)
    unit = Column(String(30), nullable=False)
    is_active = Column(Boolean, default=True)
    # Nullable para no romper datos existentes: los productos antiguos quedan "sin categoría".
    category_id = Column(Integer, ForeignKey("categories.id"), nullable=True, index=True)

    category = relationship("Category")
