import enum
import uuid
from sqlalchemy import Column, String, DateTime, JSON, ForeignKey, Enum as SQLEnum, Index
from sqlalchemy.sql import func
from sqlalchemy.orm import relationship
from .database import Base

class SourceType(str, enum.Enum):
    publication = "publication"
    scenario = "scenario"
    edit = "edit"
    external = "external"


class ApprovalStatus(str, enum.Enum):
    pending = "pending"
    approved = "approved"
    rejected = "rejected"
    canceled = "canceled"


class ApprovalRequest(Base):
    __tablename__ = "approval_requests"

    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    workspace_id = Column(String, index=True, nullable=False) 
    
    source_type = Column(SQLEnum(SourceType), nullable=False)
    source_id = Column(String, nullable=False)
    title = Column(String, nullable=False)
    description = Column(String, nullable=True)
    
    reviewer_user_ids = Column(JSON, nullable=False)
    status = Column(SQLEnum(ApprovalStatus), default=ApprovalStatus.pending, nullable=False)
    
    resolution_comment = Column(String, nullable=True)
    resolution_reason = Column(String, nullable=True)
    resolved_by = Column(String, nullable=True) 
    
    idempotency_key = Column(String, unique=True, nullable=True)
    
    created_at = Column(DateTime(timezone=True), server_default=func.now(), default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), default=func.now(), onupdate=func.now())

    history = relationship("ApprovalHistory", back_populates="request", cascade="all, delete-orphan")

    __table_args__ = (
        Index('ix_workspace_request_composite', 'workspace_id', 'id'),
    )


class ApprovalHistory(Base):
    __tablename__ = "approval_history"

    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    request_id = Column(String, ForeignKey("approval_requests.id"), nullable=False)
    
    user_id = Column(String, nullable=False)
    old_status = Column(SQLEnum(ApprovalStatus), nullable=True)
    new_status = Column(SQLEnum(ApprovalStatus), nullable=False)
    
    payload = Column(JSON, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    request = relationship("ApprovalRequest", back_populates="history")
