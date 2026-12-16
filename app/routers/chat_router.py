import json
from datetime import datetime, timezone
from typing import Optional
from fastapi import APIRouter, Depends, Form, Query, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session
from app.auth import require_user
from app.config import BASE_DIR, settings
from app.database import get_db
from app.models import ChatMessage, ChatSession, User
from app.services.llm_guard import RateLimiter
from app.services.rag_service import rag_service

chat_limiter = RateLimiter(settings.CHAT_RATE_LIMIT_PER_MIN)

router = APIRouter(tags=["Chatbot RAG"])
VALID_SCOPES = ("all", "magang", "skripsi")
MAX_MESSAGE_CHARS = 2000
DEFAULT_TITLE = "Konsultasi SOP Baru"
templates = Jinja2Templates(directory=str(BASE_DIR / "app" / "templates"))


def _format_messages(messages):
    formatted = []
    for m in messages:
        citations = []
        if m.citations_json:
            try:
                citations = json.loads(m.citations_json)
            except Exception:
                citations = []
        formatted.append({
            "id": m.id,
            "sender": m.sender,
            "content": m.content,
            "citations": citations,
            "top_similarity": m.top_similarity,
            "response_time_ms": m.response_time_ms,
            "created_at": m.created_at,
        })
    return formatted


@router.get("/chatbot", response_class=HTMLResponse)
async def chatbot_page(
    request: Request,
    session_id: Optional[int] = Query(default=None),
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
):
    sessions = (
        db.query(ChatSession)
        .filter(ChatSession.user_id == user.id)
        .order_by(ChatSession.updated_at.desc())
        .all()
    )
    active_session = None
    if session_id:
        active_session = (
            db.query(ChatSession)
            .filter(ChatSession.id == session_id, ChatSession.user_id == user.id)
            .first()
        )
    elif sessions:
        active_session = sessions[0]

    messages = _format_messages(active_session.messages) if active_session else []
    if session_id and not active_session:
        # Sesi tidak ditemukan / bukan milik pengguna -> kembali ke halaman chatbot default
        return RedirectResponse(url="/chatbot", status_code=303)

    return templates.TemplateResponse(
        request=request,
        name="chatbot.html",
        context={
            "user": user,
            "active_nav": "chatbot",
            "app_name": settings.APP_NAME,
            "sessions": sessions,
            "active_session": active_session,
            "messages": messages,
            "llm_provider": settings.LLM_PROVIDER,
            "active_scope": active_session.topic_scope if active_session else "all",
            "max_message_chars": MAX_MESSAGE_CHARS,
        },
    )


@router.post("/api/chat/new")
async def new_chat_session(
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
):
    session = ChatSession(
        user_id=user.id,
        title=DEFAULT_TITLE,
        topic_scope="all",
        created_at=datetime.now(timezone.utc),
        updated_at=datetime.now(timezone.utc),
    )
    db.add(session)
    db.commit()
    db.refresh(session)
    return RedirectResponse(url=f"/chatbot?session_id={session.id}", status_code=303)


@router.post("/api/chat/send", response_class=HTMLResponse)
async def send_chat_message(
    request: Request,
    message: str = Form(...),
    session_id: Optional[str] = Form(default=None),
    topic_scope: str = Form(default="all"),
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
):
    clean_msg = message.strip()
    if len(clean_msg) < 2:
        return HTMLResponse("")
    if len(clean_msg) > MAX_MESSAGE_CHARS:
        clean_msg = clean_msg[:MAX_MESSAGE_CHARS]
    if topic_scope not in VALID_SCOPES:
        topic_scope = "all"

    wait_s = chat_limiter.check(user.id)
    if wait_s:
        # Status 200 agar HTMX tetap menampilkan pesan di area obrolan; pesan pengguna tidak disimpan
        return HTMLResponse(
            '<div class="p-3 rounded-xl bg-amber-50 border border-amber-200 text-amber-800 text-xs">'
            f"Terlalu banyak pesan dalam waktu singkat. Silakan tunggu sekitar {int(wait_s) + 1} detik, lalu kirim ulang pertanyaan Anda."
            "</div>"
        )

    sess_obj = None
    if session_id and session_id.isdigit():
        sess_obj = (
            db.query(ChatSession)
            .filter(ChatSession.id == int(session_id), ChatSession.user_id == user.id)
            .first()
        )

    is_new_session = sess_obj is None or sess_obj.title == DEFAULT_TITLE
    if not sess_obj:
        title = clean_msg[:55] + ("..." if len(clean_msg) > 55 else "")
        sess_obj = ChatSession(
            user_id=user.id,
            title=title,
            topic_scope=topic_scope,
            created_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
        )
        db.add(sess_obj)
        db.commit()
        db.refresh(sess_obj)
    else:
        if sess_obj.title == DEFAULT_TITLE:
            sess_obj.title = clean_msg[:55] + ("..." if len(clean_msg) > 55 else "")
        sess_obj.topic_scope = topic_scope
        sess_obj.updated_at = datetime.now(timezone.utc)

    # Riwayat percakapan sesi ini (maks. 6 pesan terakhir) dibawa ke pipeline RAG agar pertanyaan lanjutan paham konteks
    history = [
        {"sender": m.sender, "content": m.content}
        for m in (
            db.query(ChatMessage)
            .filter(ChatMessage.session_id == sess_obj.id)
            .order_by(ChatMessage.created_at.desc(), ChatMessage.id.desc())
            .limit(6)
            .all()
        )[::-1]
    ]

    # Simpan pesan pengguna
    user_msg = ChatMessage(
        session_id=sess_obj.id,
        sender="user",
        content=clean_msg,
        created_at=datetime.now(timezone.utc),
    )
    db.add(user_msg)
    db.commit()
    db.refresh(user_msg)

    # Jalankan pipeline RAG (Cosine Similarity + LLM / Local Synthesizer)
    rag_result = await rag_service.answer(clean_msg, topic_scope=topic_scope, history=history)

    bot_msg = ChatMessage(
        session_id=sess_obj.id,
        sender="assistant",
        content=rag_result["answer"],
        citations_json=json.dumps(rag_result["citations"], ensure_ascii=False),
        top_similarity=rag_result["top_similarity"],
        response_time_ms=rag_result["response_time_ms"],
        created_at=datetime.now(timezone.utc),
    )
    db.add(bot_msg)
    sess_obj.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(bot_msg)

    sessions = None
    if is_new_session:
        # Perbarui daftar riwayat di sidebar (HTMX out-of-band swap) tanpa reload halaman
        sessions = (
            db.query(ChatSession)
            .filter(ChatSession.user_id == user.id)
            .order_by(ChatSession.updated_at.desc())
            .all()
        )
    return templates.TemplateResponse(
        request=request,
        name="partials/chat_messages.html",
        context={
            "pair_messages": _format_messages([user_msg, bot_msg]),
            "session_id": sess_obj.id,
            "sessions": sessions,
            "active_session": sess_obj,
        },
    )


@router.delete("/api/chat/session/{session_id}", response_class=HTMLResponse)
async def delete_chat_session(
    session_id: int,
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
):
    sess = (
        db.query(ChatSession)
        .filter(ChatSession.id == session_id, ChatSession.user_id == user.id)
        .first()
    )
    if sess:
        db.delete(sess)
        db.commit()
    resp = HTMLResponse("")
    resp.headers["HX-Redirect"] = "/chatbot"
    return resp
