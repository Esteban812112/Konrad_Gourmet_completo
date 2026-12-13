from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.parameter import Parameter


class ParameterRepository:
    def __init__(self, db: Session):
        self.db = db

    def get(self, key: str) -> Parameter | None:
        return self.db.get(Parameter, key)

    def list_all(self) -> list[Parameter]:
        return list(self.db.scalars(select(Parameter).order_by(Parameter.key)).all())

    def add(self, parameter: Parameter) -> None:
        self.db.add(parameter)
