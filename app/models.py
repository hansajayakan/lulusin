import json
from datetime import datetime, timezone
from sqlalchemy import false, true
from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import relationship
from app.database import Base


def utcnow():
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String(150), unique=True, index=True, nullable=False)
    full_name = Column(String(120), nullable=False)
    nim = Column(String(20), unique=True, index=True, nullable=False)
    program_studi = Column(String(80), nullable=False, default="Teknik Informatika")
    role = Column(String(30), nullable=False, default="mahasiswa")
    password_hash = Column(String(255), nullable=False)
    is_active = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    last_login_at = Column(DateTime(timezone=True), nullable=True)

    chat_sessions = relationship("ChatSession", back_populates="user", cascade="all, delete-orphan")
    document_checks = relationship("DocumentCheck", back_populates="user", cascade="all, delete-orphan")
    sessions = relationship("UserSession", back_populates="user", cascade="all, delete-orphan")


class ChatSession(Base):
    __tablename__ = "chat_sessions"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    title = Column(String(200), nullable=False, default="Konsultasi SOP Baru")
    topic_scope = Column(String(30), nullable=False, default="all")
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    user = relationship("User", back_populates="chat_sessions")
    messages = relationship(
        "ChatMessage",
        back_populates="session",
        cascade="all, delete-orphan",
        order_by="ChatMessage.created_at",
    )


class ChatMessage(Base):
    __tablename__ = "chat_messages"

    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(Integer, ForeignKey("chat_sessions.id", ondelete="CASCADE"), nullable=False, index=True)
    sender = Column(String(20), nullable=False)  # 'user' | 'assistant'
    content = Column(Text, nullable=False)
    citations_json = Column(Text, nullable=True)
    top_similarity = Column(Float, nullable=True)
    response_time_ms = Column(Integer, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    session = relationship("ChatSession", back_populates="messages")


class DocumentCheck(Base):
    __tablename__ = "document_checks"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    filename = Column(String(255), nullable=False)
    doc_type = Column(String(20), nullable=False)  # 'magang' | 'skripsi'
    total_paragraphs = Column(Integer, nullable=False, default=0)
    total_words = Column(Integer, nullable=False, default=0)
    total_issues = Column(Integer, nullable=False, default=0)
    layout_issues = Column(Integer, nullable=False, default=0)
    font_spacing_issues = Column(Integer, nullable=False, default=0)
    typo_issues = Column(Integer, nullable=False, default=0)
    italic_issues = Column(Integer, nullable=False, default=0)
    compliance_score = Column(Float, nullable=False, default=100.0)
    profile_id = Column(Integer, ForeignKey("format_profiles.id", ondelete="SET NULL"), nullable=True, index=True)
    profile_name = Column(String(120), nullable=True)  # salinan nama profil saat pemeriksaan (tetap ada bila profil dihapus)
    summary_json = Column(Text, nullable=True)
    checked_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    user = relationship("User", back_populates="document_checks")
    issues = relationship(
        "CheckIssue",
        back_populates="document_check",
        cascade="all, delete-orphan",
        order_by="CheckIssue.id",
    )

    @property
    def body_detected(self) -> bool:
        """False bila judul bab tidak ditemukan, sehingga ukuran font dan spasi isi tidak diperiksa."""
        return not self.summary_json or json.loads(self.summary_json).get("body_detected", True)

    @property
    def print_status(self) -> str:
        """
        'belum'  : ada temuan format (tata letak, font, spasi)
        'tinjau' : tanpa temuan format, tetapi ada temuan bahasa atau bagian yang tidak bisa diperiksa
        'lolos'  : tidak ada temuan pada hal yang diperiksa
        """
        if self.layout_issues or self.font_spacing_issues:
            return "belum"
        if self.typo_issues or self.italic_issues or not self.body_detected:
            return "tinjau"
        return "lolos"


class CheckIssue(Base):
    __tablename__ = "check_issues"

    id = Column(Integer, primary_key=True, index=True)
    check_id = Column(Integer, ForeignKey("document_checks.id", ondelete="CASCADE"), nullable=False, index=True)
    category = Column(String(40), nullable=False)  # 'Tata Letak', 'Font & Spasi', 'Typo KBBI', 'Istilah Asing'
    severity = Column(String(20), nullable=False, default="warning")
    location = Column(String(100), nullable=False)
    found_value = Column(Text, nullable=False)
    expected_standard = Column(Text, nullable=False)
    suggestion = Column(Text, nullable=False)
    context_snippet = Column(Text, nullable=True)

    document_check = relationship("DocumentCheck", back_populates="issues")


class UserSession(Base):
    """Sesi login di sisi server. Dapat dicabut (logout / dicabut Admin) kapan saja."""
    __tablename__ = "user_sessions"

    id = Column(Integer, primary_key=True, index=True)
    token_id = Column(String(64), unique=True, index=True, nullable=False)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    last_seen_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    revoked_at = Column(DateTime(timezone=True), nullable=True)
    revoked_reason = Column(String(60), nullable=True)  # 'logout' | 'admin' | 'akun_dinonaktifkan' | ...
    ip_address = Column(String(64), nullable=True)
    user_agent = Column(String(255), nullable=True)

    user = relationship("User", back_populates="sessions")


class GuidelineDocument(Base):
    """Berkas pedoman (PDF) yang menjadi basis pengetahuan Chatbot RAG."""
    __tablename__ = "guideline_documents"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String(200), nullable=False)
    category = Column(String(30), nullable=False, index=True)  # 'magang' | 'skripsi'
    version_label = Column(String(60), nullable=True)           # mis. '2024/2025'
    origin = Column(String(20), nullable=False, default="upload")  # 'bawaan' | 'upload'
    original_filename = Column(String(255), nullable=True)
    stored_filename = Column(String(255), nullable=True)
    file_size = Column(Integer, nullable=False, default=0)
    page_count = Column(Integer, nullable=False, default=0)
    chunk_count = Column(Integer, nullable=False, default=0)
    status = Column(String(20), nullable=False, default="active", index=True)  # 'active' | 'archived'
    uploaded_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    uploaded_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    archived_at = Column(DateTime(timezone=True), nullable=True)

    chunks = relationship("KnowledgeChunk", cascade="all, delete-orphan", passive_deletes=True)
    uploaded_by = relationship("User", foreign_keys=[uploaded_by_id])


class AdminAuditLog(Base):
    """Jejak audit tindakan Admin (hapus akun, ubah peran, arsip pedoman, dst.)."""
    __tablename__ = "admin_audit_logs"

    id = Column(Integer, primary_key=True, index=True)
    admin_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    admin_email = Column(String(150), nullable=False)
    action = Column(String(60), nullable=False, index=True)
    target = Column(String(200), nullable=True)
    detail = Column(Text, nullable=True)
    ip_address = Column(String(64), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)


class KnowledgeChunk(Base):
    __tablename__ = "knowledge_chunks"

    id = Column(Integer, primary_key=True, index=True)
    chunk_uid = Column(String(100), unique=True, nullable=False)
    guideline_id = Column(
        Integer, ForeignKey("guideline_documents.id", ondelete="CASCADE"), nullable=True, index=True
    )
    is_active = Column(Boolean, nullable=False, default=True, server_default=true())
    source_doc = Column(String(150), nullable=False)
    category = Column(String(30), nullable=False, index=True)
    page_number = Column(Integer, nullable=False)
    section_title = Column(String(200), nullable=True)
    content = Column(Text, nullable=False)
    embedding_json = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class FormatProfile(Base):
    """Standar format penulisan dokumen per program studi (dipakai Document Quality Checker)."""
    __tablename__ = "format_profiles"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(120), nullable=False, unique=True)
    program_studi = Column(String(80), nullable=True)  # bila diisi: dipilih otomatis untuk mahasiswa prodi ini
    description = Column(Text, nullable=True)           # mis. rujukan pedoman: 'Pedoman Skripsi FTI 2024/2025'
    margin_left_cm = Column(Float, nullable=False, default=3.0)
    margin_right_cm = Column(Float, nullable=False, default=2.5)
    margin_top_cm = Column(Float, nullable=False, default=2.5)
    margin_bottom_cm = Column(Float, nullable=False, default=2.5)
    tolerance_cm = Column(Float, nullable=False, default=0.05)
    font_size_pt = Column(Float, nullable=False, default=12.0)
    line_spacing = Column(Float, nullable=False, default=2.0)
    fonts_skripsi = Column(String(200), nullable=False, default="Times New Roman, Roman, Arial")
    fonts_magang = Column(String(200), nullable=False, default="Times New Roman")
    is_default = Column(Boolean, nullable=False, default=False, server_default=false())
    is_active = Column(Boolean, nullable=False, default=True, server_default=true())
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)
