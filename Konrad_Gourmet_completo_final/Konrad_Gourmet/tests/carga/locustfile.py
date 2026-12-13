"""Prueba de carga reducida con Locust (RNF-DES-01).

1. python scripts/crear_usuarios_carga.py          (o la variante con docker compose)
2. pip install -r requirements-carga.txt
3. locust -f tests/carga/locustfile.py --host https://localhost --headless -u 200 -r 20 -t 2m --csv resultados
   (sin --headless abre la interfaz en http://localhost:8089)

Modelo de tráfico (supuesto A8): predominan las operaciones de compras —crear y consultar
solicitudes, que son las "transacciones de compras" del enunciado— sobre pedidos y tablero.
"""
import os
import random

from locust import HttpUser, between, task
from locust.exception import StopUser

PASSWORD = os.getenv("LOAD_PASSWORD", "CargaTest1!")


class UsuarioKonrad(HttpUser):
    abstract = True
    wait_time = between(1, 3)
    rol = ""

    def on_start(self):
        self.client.verify = False        # certificado autofirmado de demostración
        r = self.client.post("/login", data={"email": f"carga_{self.rol}@carga.test", "password": PASSWORD}, name="/login")
        if r.status_code != 200:          # tras el redirect a /panel debe ser 200
            raise StopUser()
        self.preparar()

    def preparar(self):
        pass


class JefeCocina(UsuarioKonrad):
    """Crea solicitudes de alimentos (transacción de compras) y consulta las suyas."""
    rol, weight = "jefe_cocina", 4

    def preparar(self):
        self.productos = [p["id"] for p in self.client.get("/api/catalog/ingredients", name="/api/catalog/ingredients").json()]
        if not self.productos:
            raise StopUser()

    @task(3)
    def crear_solicitud(self):
        items = [{"ingredient_id": random.choice(self.productos), "quantity": str(random.randint(1, 20))}]
        self.client.post("/api/requests", json={"items": items}, name="POST /api/requests")

    @task(2)
    def consultar_solicitudes(self):
        self.client.get("/api/requests", name="GET /api/requests")


class AuxiliarCompras(UsuarioKonrad):
    """Consulta solicitudes pendientes y cotizaciones."""
    rol, weight = "auxiliar_compras", 3

    @task(3)
    def pendientes(self):
        self.client.get("/api/requests?status=PENDIENTE", name="GET /api/requests?status")

    @task(1)
    def cotizaciones(self):
        self.client.get("/api/quotations", name="GET /api/quotations")


class Mesero(UsuarioKonrad):
    rol, weight = "mesero", 3

    def preparar(self):
        self.platos = [d["id"] for d in self.client.get("/menu/api/dishes", name="/menu/api/dishes").json() if d["is_active"]]
        if not self.platos:
            raise StopUser()

    @task
    def registrar_pedido(self):
        items = [{"dish_id": random.choice(self.platos), "quantity": random.randint(1, 4)}]
        self.client.post("/api/orders", json={"items": items, "table_label": f"M{random.randint(1, 30)}"}, name="POST /api/orders")


class DirectorComercial(UsuarioKonrad):
    rol, weight = "director_comercial", 1

    @task
    def tablero(self):
        self.client.get("/api/kpi?days=30", name="GET /api/kpi")
