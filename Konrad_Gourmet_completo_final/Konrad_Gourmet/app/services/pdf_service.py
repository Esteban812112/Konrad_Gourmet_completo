from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.core.config import settings


class PdfService:
    """Genera el PDF de la solicitud de cotización (A5: el archivo va al disco, la ruta a la BD)."""

    def __init__(self, base_dir: str | None = None):
        self.base_dir = Path(base_dir or settings.pdf_dir)

    def generar_cotizacion(self, quotation) -> str:
        self.base_dir.mkdir(parents=True, exist_ok=True)
        ruta = self.base_dir / f"cotizacion_{quotation.id}.pdf"
        estilos = getSampleStyleSheet()
        filas = [["Producto", "Marca", "Unidad", "Cantidad"]] + [
            [i.ingredient.name, i.brand.name if i.brand else "Sin marca", i.ingredient.unit, f"{i.quantity:g}"]
            for i in quotation.items
        ]
        tabla = Table(filas, hAlign="LEFT", colWidths=[190, 110, 70, 70])
        tabla.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#7a2433")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
            ("ALIGN", (3, 1), (3, -1), "RIGHT"),
        ]))
        contenido = [
            Paragraph(f"Solicitud de cotización N.º {quotation.id}", estilos["Title"]),
            Paragraph(f"Proveedor: {quotation.supplier.name}", estilos["Normal"]),
            Paragraph(f"Fecha (UTC): {quotation.created_at:%Y-%m-%d %H:%M}", estilos["Normal"]),
            Paragraph(
                "Fecha máxima para cotizar: "
                + (f"{quotation.deadline:%Y-%m-%d}" if quotation.deadline else "—"),
                estilos["Normal"],
            ),
            Spacer(1, 16),
            tabla,
            Spacer(1, 16),
            Paragraph("Por favor responda indicando el valor unitario ofrecido por cada producto.", estilos["Normal"]),
        ]
        SimpleDocTemplate(str(ruta), pagesize=A4, title=f"Cotización {quotation.id}").build(contenido)
        return str(ruta)
