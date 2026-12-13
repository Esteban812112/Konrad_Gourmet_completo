from fastapi import APIRouter, Depends, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.soap.protocol import MAX_BYTES, build_fault
from app.soap.service import SoapService
from app.soap.wsdl import build_wsdl

router = APIRouter(prefix="/soap", tags=["SOAP"], include_in_schema=False)

XML = "text/xml; charset=utf-8"


@router.get("")
def wsdl(request: Request):
    """Contrato del servicio (WSDL). Lo consumen clientes como zeep, SoapUI o .NET."""
    endpoint = str(request.base_url).rstrip("/") + "/soap"
    return Response(build_wsdl(endpoint), media_type=XML)


@router.post("")
async def soap_endpoint(request: Request, db: Session = Depends(get_db)):
    if int(request.headers.get("content-length") or 0) > MAX_BYTES:
        return Response(build_fault("El mensaje supera el tamaño permitido."), status_code=500, media_type=XML)
    body = await request.body()
    status, xml = await run_in_threadpool(SoapService(db).handle, body)
    return Response(xml, status_code=status, media_type=XML)
