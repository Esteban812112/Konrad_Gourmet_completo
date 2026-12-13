from pathlib import Path
from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core.security import verify_password
from app.models.user import User
from app.routes._ui import branding_publico, page_context
router = APIRouter(tags=["Autenticación"])
BASE_DIR = Path(__file__).resolve().parent.parent
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))
@router.get("/login")
def login_page(request: Request, db: Session = Depends(get_db)):
    if request.session.get("user_id"): return RedirectResponse("/panel", status_code=303)
    return templates.TemplateResponse(request=request, name="login.html", context={"error": None, **branding_publico(db)})
@router.post("/login")
def login(request: Request, email: str = Form(...), password: str = Form(...), db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == email.strip().lower()).first()
    if not user or not user.is_active or not verify_password(password, user.password_hash):
        return templates.TemplateResponse(request=request, name="login.html", context={"error": "Correo o contraseña incorrectos.", **branding_publico(db)}, status_code=401)
    request.session.clear(); request.session["user_id"] = user.id
    return RedirectResponse("/panel", status_code=303)
@router.get("/panel")
def panel(request: Request, db: Session = Depends(get_db)):
    user_id = request.session.get("user_id")
    if not user_id: return RedirectResponse("/login", status_code=303)
    user = db.get(User, user_id)
    if not user or not user.is_active:
        request.session.clear(); return RedirectResponse("/login", status_code=303)
    return templates.TemplateResponse(request=request, name="panel.html", context=page_context(user, db))
@router.post("/logout")
def logout(request: Request):
    request.session.clear(); return RedirectResponse("/login", status_code=303)
