from sqlalchemy.exc import IntegrityError

from app.decorators import auditar, registrar_errores
from app.models.branch import Branch
from app.models.dish import Dish
from app.models.dish_ingredient import DishIngredient
from app.models.brand import Brand
from app.models.category import Category
from app.models.ingredient import Ingredient

from app.core.units import son_compatibles
from app.repositories.menu_repository import MenuRepository


class MenuService:

    def __init__(self, db):
        self.db = db
        self.repository = MenuRepository(db)

    def list_dishes(self, branch_id: int | None = None):
        return self.repository.get_dishes(branch_id)

    def get_dish(self, dish_id):
        dish = self.repository.get_dish(dish_id)

        if not dish:
            raise ValueError("El plato no existe")

        return dish

    @staticmethod
    def _receta(ingredient, item) -> DishIngredient:
        """Línea de receta; la unidad debe ser compatible con la unidad base del ingrediente."""
        unit = (getattr(item, "unit", None) or "").strip() or ingredient.unit
        if not son_compatibles(unit, ingredient.unit):
            raise ValueError(
                f"La unidad «{unit}» no es compatible con la unidad base de «{ingredient.name}» ({ingredient.unit})."
            )
        return DishIngredient(ingredient_id=ingredient.id, quantity=item.quantity, unit=unit)

    @registrar_errores
    @auditar("CREAR_PLATO", "Plato")
    def create_dish(self, data, *, branch_id=None, actor_id=None):

        category = self.repository.get_category(
            data.category_id
        )

        if not category:
            raise ValueError("Categoría no válida")

        if not data.ingredients:
            raise ValueError(
                "El plato debe tener al menos un ingrediente"
            )

        if branch_id is None:
            raise ValueError("El plato debe pertenecer a una sucursal.")
        branch = self.db.get(Branch, branch_id)
        if not branch or not branch.is_active:
            raise ValueError("La sucursal no existe o está inactiva")

        dish = Dish(
            name=data.name.strip(),
            description=data.description,
            price=data.price,
            category_id=data.category_id,
            branch_id=branch_id,
            is_active=True
        )

        for item in data.ingredients:

            ingredient = self.repository.get_ingredient(
                item.ingredient_id
            )

            if not ingredient:
                raise ValueError(
                    f"Ingrediente {item.ingredient_id} no válido"
                )

            dish.ingredients.append(self._receta(ingredient, item))

        try:
            return self.repository.create_dish(dish)
        except Exception:
            self.repository.rollback()
            raise

    @registrar_errores
    @auditar("ACTUALIZAR_PLATO", "Plato")
    def update_dish(self, dish_id, data, *, actor_id=None):

        dish = self.get_dish(dish_id)

        try:
            if data.name is not None:
                dish.name = data.name.strip()

            if data.description is not None:
                dish.description = data.description

            if data.price is not None:
                dish.price = data.price

            if data.category_id is not None:
                category = self.repository.get_category(
                    data.category_id
                )

                if not category:
                    raise ValueError("Categoría no válida")

                dish.category_id = data.category_id

            if data.ingredients is not None:

                dish.ingredients.clear()

                for item in data.ingredients:

                    ingredient = self.repository.get_ingredient(
                        item.ingredient_id
                    )

                    if not ingredient:
                        raise ValueError(
                            "Ingrediente no válido"
                        )

                    dish.ingredients.append(self._receta(ingredient, item))

            self.repository.save()
            return dish

        except Exception:
            self.repository.rollback()
            raise

    @registrar_errores
    @auditar("CAMBIAR_ESTADO_PLATO", "Plato")
    def toggle_dish(self, dish_id, *, actor_id=None):

        dish = self.get_dish(dish_id)

        dish.is_active = not dish.is_active

        try:
            self.repository.save()
            return dish
        except Exception:
            self.repository.rollback()
            raise

    def list_categories(self):
        return self.repository.get_categories()

    def list_ingredients(self, category_id: int | None = None):
        return self.repository.get_ingredients(category_id)

    def list_brands(self):
        return self.repository.get_brands()

    @registrar_errores
    @auditar("CREAR_MARCA", "Marca")
    def create_brand(self, data, *, actor_id=None):
        brand = Brand(name=data.name.strip())
        try:
            return self.repository.create_brand(brand)
        except IntegrityError:
            self.repository.rollback()
            raise ValueError("Ya existe una marca con ese nombre") from None
        except Exception:
            self.repository.rollback()
            raise

    @registrar_errores
    @auditar("CREAR_CATEGORIA", "Categoria")
    def create_category(self, data, *, actor_id=None):

        category = Category(
            name=data.name.strip(),
            description=data.description
        )

        try:
            return self.repository.create_category(category)
        except IntegrityError:
            self.repository.rollback()
            raise ValueError("Ya existe una categoría con ese nombre") from None
        except Exception:
            self.repository.rollback()
            raise

    @registrar_errores
    @auditar("CREAR_INGREDIENTE", "Ingrediente")
    def create_ingredient(self, data, *, actor_id=None):

        category_id = getattr(data, "category_id", None)
        if category_id is not None and not self.repository.get_category(category_id):
            raise ValueError("Categoría no válida")

        ingredient = Ingredient(
            name=data.name.strip(),
            unit=data.unit.strip(),
            category_id=category_id,
        )

        try:
            return self.repository.create_ingredient(
                ingredient
            )
        except IntegrityError:
            self.repository.rollback()
            raise ValueError("Ya existe un ingrediente con ese nombre") from None
        except Exception:
            self.repository.rollback()
            raise