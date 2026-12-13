from sqlalchemy import (
    Column, Integer, ForeignKey, Numeric, String
)
from sqlalchemy.orm import relationship
from app.core.database import Base


class DishIngredient(Base):
    __tablename__ = "dish_ingredients"

    id = Column(Integer, primary_key=True, index=True)

    dish_id = Column(
        Integer,
        ForeignKey("dishes.id"),
        nullable=False
    )

    ingredient_id = Column(
        Integer,
        ForeignKey("ingredients.id"),
        nullable=False
    )

    quantity = Column(Numeric(12, 3), nullable=False)

    # Unidad en la que se expresa la cantidad de la receta. NULL = unidad base del ingrediente.
    unit = Column(String(30), nullable=True)

    dish = relationship(
        "Dish",
        back_populates="ingredients"
    )

    ingredient = relationship("Ingredient")