import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.models.conversation import Conversation
from app.models.dataset import Dataset
from app.models.user import User
from app.schemas.chat import (
    ChatRequest,
    ChatResponse,
    ConversationListResponse,
    ConversationResponse,
)

router = APIRouter()


@router.post("/{dataset_id}/chat", response_model=ChatResponse)
def chat_with_dataset(
    dataset_id: uuid.UUID,
    _payload: ChatRequest,
    _current_user: User = Depends(get_current_user),
    _db: Session = Depends(get_db),
) -> ChatResponse:
    raise HTTPException(
        status_code=status.HTTP_501_NOT_IMPLEMENTED,
        detail="Chat is available in Phase 4",
    )


@router.get("/{dataset_id}/conversations", response_model=ConversationListResponse)
def list_conversations(
    dataset_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
) -> ConversationListResponse:
    dataset = db.scalar(
        select(Dataset).where(
            Dataset.id == dataset_id,
            Dataset.user_id == current_user.id,
        )
    )
    if not dataset:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Dataset not found",
        )

    conversations = db.scalars(
        select(Conversation)
        .where(
            Conversation.dataset_id == dataset_id,
            Conversation.user_id == current_user.id,
        )
        .order_by(Conversation.created_at.desc())
        .offset(skip)
        .limit(limit)
    ).all()

    total = db.scalar(
        select(func.count())
        .select_from(Conversation)
        .where(
            Conversation.dataset_id == dataset_id,
            Conversation.user_id == current_user.id,
        )
    )

    return ConversationListResponse(
        conversations=[
            ConversationResponse.model_validate(c) for c in conversations
        ],
        total=total or 0,
    )