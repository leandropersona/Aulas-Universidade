"""ClassSync: local, synchronized PDF presentation server."""
from __future__ import annotations

import io
import os
import secrets
from contextlib import asynccontextmanager
from urllib.parse import quote, urlparse

import qrcode
from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.middleware.sessions import SessionMiddleware

if __package__:
    from .config import APP_DIR, HOST, PDF_DIR, PDF_PATH, PORT, local_ip, local_network_addresses
    from .schemas import PageChange
    from .state import ConnectionManager, PresentationState
else:
    from config import APP_DIR, HOST, PDF_DIR, PDF_PATH, PORT, local_ip, local_network_addresses
    from schemas import PageChange
    from state import ConnectionManager, PresentationState

state = PresentationState()
manager = ConnectionManager()
TEACHER_PASSWORD = os.getenv("CLASSYNC_PASSWORD")
# A process-local fallback is still cryptographically strong; explicitly setting
# this value keeps sessions valid across planned restarts.
SESSION_SECRET = os.getenv("CLASSYNC_SESSION_SECRET") or secrets.token_urlsafe(32)
COOKIE_SECURE = os.getenv("CLASSYNC_COOKIE_SECURE", "false").lower() == "true"
MAX_PDF_SIZE = 200 * 1024 * 1024
UPLOAD_CHUNK_SIZE = 1024 * 1024


@asynccontextmanager
async def lifespan(_: FastAPI):
    if not TEACHER_PASSWORD:
        raise RuntimeError("Defina CLASSYNC_PASSWORD com uma senha forte antes de iniciar o ClassSync.")
    PDF_DIR.mkdir(parents=True, exist_ok=True)
    state.has_pdf = PDF_PATH.exists()
    yield


app = FastAPI(title="ClassSync", lifespan=lifespan)
app.add_middleware(
    SessionMiddleware,
    secret_key=SESSION_SECRET,
    session_cookie="classsync_session",
    max_age=60 * 60 * 8,
    same_site="lax",
    https_only=COOKIE_SECURE,
)
app.mount("/static", StaticFiles(directory=APP_DIR / "static"), name="static")
templates = Jinja2Templates(directory=APP_DIR / "templates")


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "same-origin")
    response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
    return response


def safe_next(value: str | None) -> str:
    """Only allow redirects that stay in this application."""
    candidate = value or "/"
    parsed = urlparse(candidate)
    return candidate if candidate.startswith("/") and not candidate.startswith("//") and not parsed.scheme and not parsed.netloc else "/"


def require_teacher(request: Request, *, csrf: bool = False) -> None:
    if request.session.get("teacher") is not True:
        raise HTTPException(401, "Autenticação do professor necessária.")
    if csrf and not secrets.compare_digest(request.headers.get("X-CSRF-Token", ""), request.session.get("csrf_token", "")):
        raise HTTPException(403, "Token CSRF inválido.")


@app.get("/", response_class=HTMLResponse)
async def teacher_page(request: Request):
    if request.session.get("teacher") is not True:
        redirect_url = f"/login?next={quote(request.url.path, safe='')}"
        return RedirectResponse(redirect_url, status_code=307)
    return templates.TemplateResponse(request, "teacher.html", {"csrf_token": request.session["csrf_token"]})


@app.get("/aluno", response_class=HTMLResponse)
async def student_page(request: Request):
    return templates.TemplateResponse(request, "student.html")


@app.get("/projetor", response_class=HTMLResponse)
async def projector_page(request: Request):
    """Distraction-free synchronized view intended for the classroom projector."""
    return templates.TemplateResponse(request, "projector.html")


@app.get("/api/status")
async def status():
    return {
        "page": state.page,
        "version": state.version,
        "has_pdf": state.has_pdf,
        "students": await manager.students_count(),
    }


@app.get("/api/network")
async def network_address(request: Request):
    """LAN entry points; the teacher chooses the network used by students."""
    require_teacher(request)
    address = local_ip()
    addresses = local_network_addresses()
    if address != "127.0.0.1" and address not in addresses:
        addresses.insert(0, address)
    network_available = address != "127.0.0.1"
    networks = [
        {
            "address": candidate,
            "lan_url": f"http://{candidate}:{PORT}/aluno",
            "label": f"Hotspot deste notebook ({candidate})" if candidate == "10.42.0.1" else f"Rede local ({candidate})",
        }
        for candidate in addresses
    ]
    return {
        "lan_url": f"http://{address}:{PORT}/aluno",
        "network_available": network_available,
        "address": address,
        "networks": networks,
    }


@app.post("/api/pdf")
async def upload_pdf(request: Request, file: UploadFile = File(...)):
    """Replace the presentation atomically enough for a small local server."""
    require_teacher(request, csrf=True)
    if file.content_type not in {"application/pdf", "application/x-pdf"} and not file.filename.lower().endswith(".pdf"):
        raise HTTPException(415, "Envie um arquivo PDF.")
    content_length = request.headers.get("content-length")
    if content_length and content_length.isdigit() and int(content_length) > MAX_PDF_SIZE + UPLOAD_CHUNK_SIZE:
        raise HTTPException(413, "O PDF excede o limite de 200 MB.")

    temporary = PDF_DIR / f".presentation-{secrets.token_hex(16)}.upload"
    total_size = 0
    header = b""
    try:
        with temporary.open("xb") as destination:
            while chunk := await file.read(UPLOAD_CHUNK_SIZE):
                if not header:
                    header = chunk[:5]
                total_size += len(chunk)
                if total_size > MAX_PDF_SIZE:
                    raise HTTPException(413, "O PDF excede o limite de 200 MB.")
                destination.write(chunk)
        if not header.startswith(b"%PDF-"):
            raise HTTPException(415, "O arquivo enviado não parece ser um PDF válido.")
        temporary.replace(PDF_PATH)
    except Exception:
        temporary.unlink(missing_ok=True)
        raise
    finally:
        await file.close()
    state.has_pdf = True
    state.page = 1
    state.version += 1
    await manager.broadcast({"type": "pdf_updated", "page": 1, "version": state.version})
    return {"ok": True, "page": 1, "version": state.version}


@app.get("/pdf/current")
async def current_pdf():
    if not state.has_pdf or not PDF_PATH.exists():
        raise HTTPException(404, "Nenhuma apresentação foi enviada.")
    # FileResponse supports HTTP range requests, required by PDF.js for large PDFs.
    return FileResponse(PDF_PATH, media_type="application/pdf", filename="apresentacao.pdf")


@app.post("/api/page")
async def change_page(request: Request, change: PageChange):
    require_teacher(request, csrf=True)
    if not state.has_pdf:
        raise HTTPException(409, "Envie um PDF antes de mudar de página.")
    state.page = change.page
    await manager.broadcast({"type": "page_changed", "page": state.page, "version": state.version})
    return {"ok": True, "page": state.page}


@app.get("/api/qrcode")
async def qr_code(request: Request, url: str | None = None):
    """Return a PNG QR for the address students can use on the local network."""
    require_teacher(request)
    lan_url = f"http://{local_ip()}:{PORT}/aluno"

    # Old cached versions of the teacher page may still submit the address used
    # to start Uvicorn (0.0.0.0).  That is a bind address, never an address a
    # student's phone can reach, so always replace it with the LAN address.
    if url:
        parsed = urlparse(url)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise HTTPException(400, "URL inválida para o QR Code.")
        if parsed.hostname not in {"0.0.0.0", "::", "127.0.0.1", "localhost"}:
            lan_url = url

    image = qrcode.make(lan_url)
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return Response(buffer.getvalue(), media_type="image/png", headers={"Cache-Control": "no-store"})


@app.get("/login", response_class=HTMLResponse)
async def login_page(request: Request):
    return templates.TemplateResponse(request, "login.html", {"next": safe_next(request.query_params.get("next"))})


@app.post("/login")
async def login(request: Request, password: str = Form(...), next: str = Form("/")):
    if TEACHER_PASSWORD and secrets.compare_digest(password, TEACHER_PASSWORD):
        request.session.clear()
        request.session["teacher"] = True
        request.session["csrf_token"] = secrets.token_urlsafe(32)
        response = RedirectResponse(safe_next(next), status_code=303)
        return response
    return templates.TemplateResponse(request, "login.html", {"error": "Senha incorreta.", "next": safe_next(next)}, status_code=401)


@app.post("/logout")
async def logout(request: Request):
    require_teacher(request, csrf=True)
    request.session.clear()
    response = RedirectResponse("/login", status_code=307)
    return response


@app.websocket("/ws/{role}")
async def websocket_endpoint(websocket: WebSocket, role: str):
    if role not in {"teacher", "student"}:
        await websocket.close(code=1008)
        return
    if role == "teacher" and websocket.scope.get("session", {}).get("teacher") is not True:
        await websocket.close(code=1008)
        return
    await manager.connect(websocket, role)
    try:
        await websocket.send_json({
            "type": "state",
            "page": state.page,
            "version": state.version,
            "has_pdf": state.has_pdf,
            "students": await manager.students_count(),
        })
        await manager.broadcast({"type": "audience", "students": await manager.students_count()})
        # The server is authoritative. Clients may keep the socket open and send
        # heartbeats, but never dictate slide changes through this endpoint.
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        pass
    finally:
        await manager.disconnect(websocket)
        await manager.broadcast({"type": "audience", "students": await manager.students_count()})


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host=HOST, port=PORT)
