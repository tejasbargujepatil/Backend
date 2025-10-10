from sqlalchemy import Column, Integer, String, Boolean, DateTime, ForeignKey, JSON, Text
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from .database import Base

class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True, index=True)
    email = Column(String(255), unique=True, index=True, nullable=False)
    hashed_password = Column(String(255), nullable=False)
    is_active = Column(Boolean, default=True)
    is_admin = Column(Boolean, default=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class Project(Base):
    __tablename__ = "projects"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(255), nullable=False)
    owner_id = Column(Integer, ForeignKey("users.id"))
    meta_info = Column(JSON, default={})  # renamed from 'metadata'
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    owner = relationship("User")


class Target(Base):
    __tablename__ = "targets"
    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=False)
    hostname = Column(String(255), nullable=False)  # added length
    notes = Column(Text, nullable=True)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    project = relationship("Project")


class ScanJob(Base):
    __tablename__ = "scan_jobs"
    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("projects.id"))
    target_id = Column(Integer, ForeignKey("targets.id"))
    type = Column(String(255), nullable=False)  # added length
    status = Column(String(50), nullable=False, default="pending")  # added length
    queued_at = Column(DateTime(timezone=True), server_default=func.now())
    started_at = Column(DateTime(timezone=True))
    completed_at = Column(DateTime(timezone=True))
    meta = Column(JSON, default={})
    project = relationship("Project")
    target = relationship("Target")


class ScanResult(Base):
    __tablename__ = "scan_results"
    id = Column(Integer, primary_key=True, index=True)
    scan_id = Column(Integer, ForeignKey("scan_jobs.id"))
    vuln_type = Column(String(255))      # added length
    endpoint = Column(String(255))       # added length
    confidence = Column(Integer)         # 0--100
    evidence = Column(JSON, default={})  # sanitized evidence metadata
    raw = Column(JSON, default={})       # optional raw scanner output
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    scan = relationship("ScanJob")
