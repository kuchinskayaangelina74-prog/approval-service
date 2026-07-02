from pydantic import BaseModel, Field, ConfigDict
from typing import List, Optional
from datetime import datetime
from .models import SourceType, ApprovalStatus


class ApprovalRequestCreate(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    source_type: SourceType = Field(..., alias="sourceType")
    source_id: str = Field(..., alias="sourceId")
    title: str = Field(...)  
    description: Optional[str] = Field(None, alias="description")
    reviewer_user_ids: List[str] = Field(..., alias="reviewerUserIds")


class DecisionPayload(BaseModel):
    reason: Optional[str] = None


class ApprovalRequestResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    id: str
    workspace_id: str
    source_type: SourceType = Field(..., alias="sourceType")
    source_id: str = Field(..., alias="sourceId")
    title: str
    description: Optional[str] = None
    reviewer_user_ids: List[str] = Field(..., alias="reviewerUserIds")
    status: ApprovalStatus
    resolution_comment: Optional[str] = None
    resolution_reason: Optional[str] = None
    resolved_by: Optional[str] = None
    created_at: datetime
    updated_at: datetime


class ApprovalHistoryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    request_id: str
    user_id: str
    old_status: Optional[ApprovalStatus] = None
    new_status: ApprovalStatus
    created_at: datetime








        