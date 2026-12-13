from sqlalchemy.orm import Session, joinedload

from app.models.brand import Brand
from app.models.category import Category
from app.models.ingredient import Ingredient
from app.models.dish import Dish
from app.models.dish_ingredient import DishIngredient


class MenuRepository:

    def __init__(self, db: Session):
        self.db = db

    def get_dishes(self, branch_id: int | None = None):
        """Con `branch_id` devuelve solo los platos de esa sucursal (cada sucursal tiene su propio menú)."""
        query = (
            self.db.query(Dish)
            .options(
                joinedload(Dish.category),
                joinedload(Dish.ingredients).joinedload(DishIngredient.ingredient)
            )
        )
        if branch_id is not None:
            query = query.filter(Dish.branch_id == branch_id)
        return query.order_by(Dish.name).all()

    def get_dish(self, dish_id: int):
        return (
            self.db.query(Dish)
            .options(
                joinedload(Dish.category),
                joinedload(Dish.ingredients).joinedload(DishIngredient.ingredient)
            )
            .filter(Dish.id == dish_id)
            .first()
        )

    def get_category(self, category_id: int):
        return self.db.query(Category).filter(
            Category.id == category_id,
            Category.is_active == True
        ).first()

    def get_ingredient(self, ingredient_id: int):
        return self.db.query(Ingredient).filter(
            Ingredient.id == ingredient_id,
            Ingredient.is_active == True
        ).first()

    def create_dish(self, dish):
        self.db.add(dish)
        self.db.commit()
        self.db.refresh(dish)
        return dish

    def save(self):
        self.db.commit()

    def rollback(self):
        self.db.rollback()

    def delete_dish(self, dish):
        self.db.delete(dish)
        self.db.commit()

    def get_categories(self):
        return self.db.query(Category).filter(
            Category.is_active == True
        ).all()

    def get_ingredients(self, category_id: int | None = None):
        query = self.db.query(Ingredient).filter(Ingredient.is_active == True)
        if category_id is not None:
            query = query.filter(Ingredient.category_id == category_id)
        return query.order_by(Ingredient.name).all()

    def get_brand(self, brand_id: int):
        return self.db.query(Brand).filter(Brand.id == brand_id, Brand.is_active == True).first()

    def get_brands(self):
        return self.db.query(Brand).filter(Brand.is_active == True).order_by(Brand.name).all()

    def create_brand(self, brand):
        self.db.add(brand)
        self.db.commit()
        self.db.refresh(brand)
        return brand

    def create_category(self, category):
        self.db.add(category)
        self.db.commit()
        self.db.refresh(category)
        return category

    def create_ingredient(self, ingredient):
        self.db.add(ingredient)
        self.db.commit()
        self.db.refresh(ingredient)
        return ingredient