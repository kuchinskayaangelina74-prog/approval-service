from sqlalchemy import text
from fastapi import FastAPI, Depends, Header, HTTPException, status, Path
from sqlalchemy.orm import Session
from typing import List, Optional
import uuid
from contextlib import asynccontextmanager

from .database import get_db, engine
from .models import ApprovalRequest, ApprovalHistory, Base
from .schemas import (
    ApprovalRequestCreate, 
    ApprovalRequestResponse, 
    ApprovalStatus, 
    DecisionPayload
)

@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    yield

app = FastAPI(title="Approval Service", lifespan=lifespan)

@app.get("/health", status_code=status.HTTP_200_OK)
def health_check():
    return {"status": "ok"}


@app.get("/ready", status_code=status.HTTP_200_OK)
def ready_check(db: Session = Depends(get_db)):
    try:
        db.execute(text("SELECT 1"))
        return {"status": "ready"}
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE, 
            detail="Database unavailable"
        )


def get_current_user(
    x_workspace_id: str = Header(..., alias="X-Workspace-Id"),
    x_user_id: str = Header(..., alias="X-User-Id"),
    x_user_permissions: Optional[str] = Header(None, alias="X-User-Permissions")
):
    return {
        "workspace_id": x_workspace_id,
        "user_id": x_user_id,
        "permissions": [p.strip() for p in x_user_permissions.split(",")] if x_user_permissions else []
    }

def verify_access(required_permission: str):
    def dependency(
        workspace_id: str = Path(..., description="ID воркспейса из URL"),
        user: dict = Depends(get_current_user)
    ):
        if user["workspace_id"] != workspace_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN, 
                detail="Access denied: Workspace mismatch"
            )
        if required_permission not in user["permissions"]:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN, 
                detail=f"Access denied: Missing required action '{required_permission}'"
            )
        return user
    return dependency


@app.post(
    "/api/v1/workspaces/{workspace_id}/approval-requests", 
    response_model=ApprovalRequestResponse, 
    status_code=status.HTTP_201_CREATED
)
def create_approval_request(
    workspace_id: str,
    request_data: ApprovalRequestCreate,
    x_idempotency_key: Optional[str] = Header(None, alias="X-Idempotency-Key"),
    db: Session = Depends(get_db),
    user: dict = Depends(verify_access("approval.create"))
):
    if x_idempotency_key:
        existing_request = db.query(ApprovalRequest).filter(
            ApprovalRequest.idempotency_key == x_idempotency_key
        ).first()
        if existing_request is not None:
            if existing_request.workspace_id != workspace_id:
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied")
            return existing_request

    new_request = ApprovalRequest(
        id=str(uuid.uuid4()),
        workspace_id=workspace_id,
        source_type=request_data.source_type,
        source_id=request_data.source_id,
        title=request_data.title,
        description=request_data.description,
        reviewer_user_ids=request_data.reviewer_user_ids,
        status=ApprovalStatus.pending,
        idempotency_key=x_idempotency_key
    )

    db.add(new_request)
    db.commit()
    db.refresh(new_request)

    history_log = ApprovalHistory(
        id=str(uuid.uuid4()),
        request_id=new_request.id,
        user_id=user["user_id"],
        old_status=None,
        new_status=ApprovalStatus.pending,
        payload={"message": "Request initial creation"}
    )
    db.add(history_log)
    db.commit()

    return new_request


@app.get(
    "/api/v1/workspaces/{workspace_id}/approval-requests", 
    response_model=List[ApprovalRequestResponse]
)
def get_approval_requests(
    workspace_id: str,
    db: Session = Depends(get_db),
    user: dict = Depends(verify_access("approval.read"))
):
    requests = db.query(ApprovalRequest).filter(
        ApprovalRequest.workspace_id == workspace_id
    ).all()
    return requests


@app.get(
    "/api/v1/workspaces/{workspace_id}/approval-requests/{request_id}", 
    response_model=ApprovalRequestResponse
)
def get_single_request(
    workspace_id: str,
    request_id: str,
    db: Session = Depends(get_db),
    user: dict = Depends(get_current_user)
):
    request = db.query(ApprovalRequest).filter(ApprovalRequest.id == request_id).first()
    if not request:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Request not found")
    
    if request.workspace_id != workspace_id or user["workspace_id"] != workspace_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied")
    
    if "approval.read" not in user["permissions"]:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied: Missing approval.read")
        
    return request


@app.post(
    "/api/v1/workspaces/{workspace_id}/approval-requests/{request_id}/approve", 
    response_model=ApprovalRequestResponse
)
def approve_request(
    workspace_id: str,
    request_id: str,
    db: Session = Depends(get_db),
    user: dict = Depends(verify_access("approval.decide"))
):
    request = _get_and_validate_request(db, workspace_id, request_id)
    
    if user["user_id"] not in request.reviewer_user_ids:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="You are not a reviewer for this request")
        
    return _update_status(db, request, ApprovalStatus.approved, user["user_id"], comment="Approved")


@app.post(
    "/api/v1/workspaces/{workspace_id}/approval-requests/{request_id}/reject", 
    response_model=ApprovalRequestResponse
)
def reject_request(
    workspace_id: str,
    request_id: str,
    payload: DecisionPayload,
    db: Session = Depends(get_db),
    user: dict = Depends(verify_access("approval.decide"))
):
    request = _get_and_validate_request(db, workspace_id, request_id)
    
    if user["user_id"] not in request.reviewer_user_ids:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="You are not a reviewer for this request")
        
    return _update_status(db, request, ApprovalStatus.rejected, user["user_id"], reason=payload.reason)


@app.post(
    "/api/v1/workspaces/{workspace_id}/approval-requests/{request_id}/cancel", 
    response_model=ApprovalRequestResponse
)
def cancel_request(
    workspace_id: str,
    request_id: str,
    payload: DecisionPayload,
    db: Session = Depends(get_db),
    user: dict = Depends(verify_access("approval.cancel"))
):
    request = _get_and_validate_request(db, workspace_id, request_id)
    return _update_status(db, request, ApprovalStatus.canceled, user["user_id"], reason=payload.reason)


def _get_and_validate_request(db: Session, workspace_id: str, request_id: str) -> ApprovalRequest:
    request = db.query(ApprovalRequest).filter(ApprovalRequest.id == request_id).first()
    if not request:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Request not found")
        
    if request.workspace_id != workspace_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied")

    if request.status in [ApprovalStatus.approved, ApprovalStatus.rejected, ApprovalStatus.canceled]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, 
            detail="Cannot change status of a finalized request"
        )
    return request


def _update_status(
    db: Session, 
    request: ApprovalRequest, 
    new_status: ApprovalStatus, 
    user_id: str, 
    comment: Optional[str] = None, 
    reason: Optional[str] = None
):
    old_status = request.status
    request.status = new_status
    request.resolved_by = user_id
    request.resolution_comment = comment
    request.resolution_reason = reason

    history_log = ApprovalHistory(
        id=str(uuid.uuid4()),
        request_id=request.id,
        user_id=user_id,
        old_status=old_status,
        new_status=new_status,
        payload={"comment": comment, "reason": reason}
    )
    
    db.add(history_log)
    db.commit()
    db.refresh(request)
    
    print(f"[EVENT] Request {request.id} status changed to {new_status} by {user_id}")
    
    return request
