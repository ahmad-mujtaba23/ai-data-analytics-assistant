from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import exists, select, update
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.models.dataset import Dataset
from app.models.user import User
from app.schemas.user import ActiveDatasetUpdate, UserResponse

router = APIRouter()


@router.get("/me", response_model=UserResponse)
def get_me(current_user: User = Depends(get_current_user)) -> User:
    return current_user


@router.patch("/me/active-dataset", response_model=UserResponse)
def set_active_dataset(
    payload: ActiveDatasetUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> User:
    if payload.dataset_id is not None:
        owned = db.scalar(
            select(
                exists().where(
                    Dataset.id == payload.dataset_id,
                    Dataset.user_id == current_user.id,
                )
            )
        )
        if not owned:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Dataset not found",
            )

    db.execute(
        update(User)
        .where(User.id == current_user.id)
        .values(last_active_dataset_id=payload.dataset_id)
    )
    db.commit()
    db.refresh(current_user)
    return current_user