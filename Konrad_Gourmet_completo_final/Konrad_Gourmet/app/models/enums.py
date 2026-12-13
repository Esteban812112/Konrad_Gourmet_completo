class SolicitudEstado:
    PENDIENTE = "PENDIENTE"
    EN_TRAMITE = "EN_TRAMITE"


class CotizacionEstado:
    ENVIADA = "ENVIADA"
    RECHAZADA = "RECHAZADA"
    SOSPECHOSA = "SOSPECHOSA"
    OPCIONADA = "OPCIONADA"


class PedidoEstado:
    REGISTRADO = "REGISTRADO"
    PREPARADO = "PREPARADO"
    VENDIDO = "VENDIDO"
    CANCELADO = "CANCELADO"

    # Estados en los que el pedido ya consumió ingredientes (el descuento diario los toma
    # si todavía no fueron procesados). CANCELADO solo se permite antes de preparar.
    CONSUMEN_INVENTARIO = (PREPARADO, VENDIDO)


class EnvioEstado:
    """Resultado persistido del envío de la solicitud de cotización por correo."""

    PENDIENTE = "PENDIENTE"
    ENVIADO = "ENVIADO"
    FALLIDO = "FALLIDO"


class FaltanteMotivo:
    SIN_INVENTARIO = "SIN_INVENTARIO"          # el ingrediente no tiene registro de inventario en la sucursal
    STOCK_INSUFICIENTE = "STOCK_INSUFICIENTE"  # había registro pero no alcanzaba la cantidad


class OrdenCompraEstado:
    EMITIDA = "EMITIDA"
