from sqlalchemy import Column, Integer, String, Text, DateTime, ForeignKey, Boolean, JSON
from sqlalchemy.orm import relationship
from datetime import datetime, timezone
from .db import Base


class Project(Base):
    __tablename__ = "projects"
    id = Column(Integer, primary_key=True)
    owner_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    name = Column(String, nullable=False)
    description = Column(Text, default="")
    source_path = Column(Text, default="")
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc).replace(tzinfo=None))

    requirements = relationship("Requirement", back_populates="project", cascade="all,delete-orphan")
    tests = relationship("TestCase", back_populates="project", cascade="all,delete-orphan")
    runs = relationship("TestRun", back_populates="project", cascade="all,delete-orphan")
    memories = relationship("MemoryEntry", back_populates="project", cascade="all,delete-orphan")
    reports = relationship("Report", back_populates="project", cascade="all,delete-orphan")


class Requirement(Base):
    __tablename__ = "requirements"
    id = Column(Integer, primary_key=True)
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=False)
    req_id = Column(String, nullable=False)  # REQ-001
    type = Column(String, default="functional")  # functional | non-functional
    title = Column(String, nullable=False)
    description = Column(Text, default="")
    priority = Column(String, default="medium")
    status = Column(String, default="identified")
    ambiguities = Column(Text, default="")
    project = relationship("Project", back_populates="requirements")


class TestCase(Base):
    __tablename__ = "test_cases"
    id = Column(Integer, primary_key=True)
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=False)
    test_id = Column(String, nullable=False)  # TC-001
    name = Column(String, nullable=False)
    type = Column(String, default="functional")
    requirement_req_id = Column(String, default="")
    feature = Column(String, default="")
    preconditions = Column(Text, default="")
    test_data = Column(Text, default="")
    steps = Column(JSON, default=list)
    expected_result = Column(Text, default="")
    priority = Column(String, default="medium")
    status = Column(String, default="not_run")  # not_run|passed|failed|error
    script_path = Column(Text, default="")
    project = relationship("Project", back_populates="tests")


class TestRun(Base):
    __tablename__ = "test_runs"
    id = Column(Integer, primary_key=True)
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=False)
    status = Column(String, default="running")  # running|passed|failed|error|not_verified
    tool = Column(String, default="pytest")
    command = Column(Text, default="")
    stdout = Column(Text, default="")
    stderr = Column(Text, default="")
    summary = Column(JSON, default=dict)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc).replace(tzinfo=None))
    project = relationship("Project", back_populates="runs")
    anomalies = relationship("Anomaly", back_populates="run", cascade="all,delete-orphan")


class Anomaly(Base):
    __tablename__ = "anomalies"
    id = Column(Integer, primary_key=True)
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=False)
    run_id = Column(Integer, ForeignKey("test_runs.id"), nullable=True)
    test_name = Column(String, default="")
    severity = Column(String, default="medium")  # critical/high/medium/low/info
    kind = Column(String, default="failure")  # confirmed/probable/risk/recommendation
    message = Column(Text, default="")
    file_path = Column(Text, default="")
    line = Column(Integer, nullable=True)
    probable_cause = Column(Text, default="")
    suggestion = Column(Text, default="")
    confidence = Column(String, default="probable")  # confirmed/probable/hypothesis
    status = Column(String, default="open")
    detected_technology = Column(String, default="multi-technologie")
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc).replace(tzinfo=None))
    run = relationship("TestRun", back_populates="anomalies")


class MemoryEntry(Base):
    __tablename__ = "memory_entries"
    id = Column(Integer, primary_key=True)
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=False)
    fingerprint = Column(String, default="", index=True)
    error_type = Column(String, default="")
    description = Column(Text, default="")
    language = Column(String, default="python")
    file_path = Column(Text, default="")
    context = Column(Text, default="")
    cause = Column(Text, default="")
    proposed_solution = Column(Text, default="")
    validated_solution = Column(Text, default="")
    is_validated = Column(Boolean, default=False)
    occurrences = Column(Integer, default=1)
    first_seen = Column(DateTime, default=lambda: datetime.now(timezone.utc).replace(tzinfo=None))
    last_seen = Column(DateTime, default=lambda: datetime.now(timezone.utc).replace(tzinfo=None))
    history = Column(JSON, default=list)
    project = relationship("Project", back_populates="memories")


class Report(Base):
    __tablename__ = "reports"
    id = Column(Integer, primary_key=True)
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=False)
    title = Column(String, default="Rapport qualité TESTORA")
    content = Column(JSON, default=dict)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc).replace(tzinfo=None))
    project = relationship("Project", back_populates="reports")


class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True)
    email = Column(String(255), nullable=False, unique=True, index=True)
    password_hash = Column(String(255), nullable=True)
    google_sub = Column(String(255), nullable=True, unique=True)
    email_verified = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc).replace(tzinfo=None))


class AuthSession(Base):
    __tablename__ = "auth_sessions"
    token_hash = Column(String(64), primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    expires_at = Column(DateTime, nullable=False)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc).replace(tzinfo=None))


class AuthActionToken(Base):
    __tablename__ = "auth_action_tokens"
    token_hash = Column(String(64), primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    purpose = Column(String(32), nullable=False)
    expires_at = Column(DateTime, nullable=False)
    used_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc).replace(tzinfo=None))


class AuthOAuthState(Base):
    __tablename__ = "auth_oauth_states"
    state_hash = Column(String(64), primary_key=True)
    client = Column(String(16), nullable=False)
    expires_at = Column(DateTime, nullable=False)
    used_at = Column(DateTime, nullable=True)


class AuthHandoff(Base):
    __tablename__ = "auth_handoffs"
    code_hash = Column(String(64), primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    client = Column(String(16), nullable=False)
    expires_at = Column(DateTime, nullable=False)
    used_at = Column(DateTime, nullable=True)
