from pydantic import BaseModel, Field, ConfigDict
from typing import List, Optional, Any, Literal
from datetime import datetime, timezone


class ProjectCreate(BaseModel):
    name: str
    description: str = ""
    source_path: str = ""


class ProjectUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None


class ProjectOut(BaseModel):
    id: int
    name: str
    description: str
    source_path: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class AuthRegisterRequest(BaseModel):
    email: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=12, max_length=256)
    password_confirmation: str = Field(min_length=12, max_length=256)


class AuthLoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=1, max_length=256)


class AuthEmailRequest(BaseModel):
    email: str = Field(min_length=3, max_length=255)


class AuthTokenRequest(BaseModel):
    token: str = Field(min_length=20, max_length=256)


class AuthPasswordResetRequest(BaseModel):
    token: str = Field(min_length=20, max_length=256)
    password: str = Field(min_length=12, max_length=256)


class AuthGoogleExchangeRequest(BaseModel):
    code: str = Field(min_length=20, max_length=256)
    client: Literal["web", "extension"]


class AuthExtensionHandoffRequest(BaseModel):
    scheme: Optional[Literal["vscode", "vscode-insiders", "vscodium", "cursor"]] = None


class AuthUserOut(BaseModel):
    id: int
    email: str
    email_verified: bool

    model_config = ConfigDict(from_attributes=True)


class RequirementOut(BaseModel):
    id: int
    project_id: int
    req_id: str
    type: str
    title: str
    description: str
    priority: str
    status: str
    ambiguities: str

    model_config = ConfigDict(from_attributes=True)


class TestCaseOut(BaseModel):
    id: int
    project_id: int
    test_id: str
    name: str
    type: str
    requirement_req_id: str
    feature: str
    preconditions: str
    test_data: str
    steps: List[Any] = []
    expected_result: str
    priority: str
    status: str
    script_path: str

    model_config = ConfigDict(from_attributes=True)


class AnomalyOut(BaseModel):
    id: int
    project_id: int
    run_id: Optional[int] = None
    test_name: str
    severity: str
    kind: str
    message: str
    file_path: str
    line: Optional[int] = None
    probable_cause: str
    suggestion: str
    confidence: str
    status: str
    created_at: datetime
    detected_technology: str = ""

    model_config = ConfigDict(from_attributes=True)


class MemoryOut(BaseModel):
    id: int
    project_id: int
    fingerprint: str
    error_type: str
    description: str
    language: str
    file_path: str
    context: str
    cause: str
    proposed_solution: str
    validated_solution: str
    is_validated: bool
    occurrences: int
    first_seen: datetime
    last_seen: datetime
    history: List[Any] = []

    model_config = ConfigDict(from_attributes=True)


class TestRunOut(BaseModel):
    id: int
    project_id: int
    status: str
    tool: str
    command: str
    stdout: str
    stderr: str
    summary: dict
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ReportOut(BaseModel):
    id: int
    project_id: int
    title: str
    content: dict
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ChatRequest(BaseModel):
    project_id: Optional[int] = None
    message: str
    context: dict = Field(default_factory=dict)
    auto_execute: bool = True


class AnalyzeSpecRequest(BaseModel):
    text: str


class AnalyzeCodeRequest(BaseModel):
    path: Optional[str] = None


class GenerateTestsRequest(BaseModel):
    requirement_ids: Optional[List[int]] = None
    target: Optional[str] = None


class RunTestsRequest(BaseModel):
    test_path: Optional[str] = None


class MemoryValidateRequest(BaseModel):
    validated_solution: str


class FreeDiagnoseRequest(BaseModel):
    message: str
    technology: str = ""
    source: str = ""
    file_path: str = ""


class AutomaticDiagnoseRequest(BaseModel):
    source: str = ""


class ProposeFixRequest(BaseModel):
    patched_code: Optional[str] = None
    target_file: str = ""
