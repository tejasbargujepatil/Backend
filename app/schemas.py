from pydantic import BaseModel, EmailStr
from typing import Optional, Dict, List

class Token(BaseModel):
    access_token: str
    token_type: str

class UserCreate(BaseModel):
    email: EmailStr
    password: str

class UserOut(BaseModel):
    id: int
    email: EmailStr
    is_admin: bool

    class Config:
        orm_mode = True

class ProjectCreate(BaseModel):
    name: str
    metadata: Optional[Dict] = {}

class ProjectOut(BaseModel):
    id: int
    name: str
    owner_id: int

    class Config:
        orm_mode = True

class TargetCreate(BaseModel):
    hostname: str
    notes: Optional[str] = None

class ScanCreate(BaseModel):
    target_id: int
    type: str

class ScanOut(BaseModel):
    id: int
    target_id: int
    status: str

    class Config:
        orm_mode = True

class ScanResultOut(BaseModel):
    id: int
    vuln_type: Optional[str]
    endpoint: Optional[str]
    confidence: Optional[int]
    evidence: Optional[dict]

    class Config:
        orm_mode = True
