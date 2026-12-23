from uuid import UUID
from fastapi import APIRouter, Depends
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session
from app.core.dependencies import CurrentUser, Page, current_user, paging
from app.core.errors import not_found
from app.db.session import get_db
from app.models.models import Notification
from app.utils.common import ok, paginate, to_dict

router = APIRouter(prefix="/notifications", tags=["Notifications"])


@router.get("")
def index(unread_only: bool = False, page: Page = Depends(paging), user: CurrentUser = Depends(current_user),
          db: Session = Depends(get_db)):
    s = select(Notification).where(Notification.recipient_user_id == user.id)
    if unread_only:
        s = s.where(~Notification.is_read)
    return paginate(db, s.order_by(Notification.created_at.desc()), page, to_dict)


@router.get("/unread-count")
def unread_count(user: CurrentUser = Depends(current_user), db: Session = Depends(get_db)):
    return ok({"count": db.scalar(select(func.count()).select_from(Notification).where(
        Notification.recipient_user_id == user.id, ~Notification.is_read))})


@router.post("/read-all")
def read_all(user: CurrentUser = Depends(current_user), db: Session = Depends(get_db)):
    db.execute(update(Notification).where(Notification.recipient_user_id == user.id).values(is_read=True))
    db.commit()
    return ok(message="تم تعليم الكل كمقروء")


@router.post("/{notification_id}/read")
def read(notification_id: UUID, user: CurrentUser = Depends(current_user), db: Session = Depends(get_db)):
    n = db.get(Notification, notification_id)
    if not n or n.recipient_user_id != user.id:
        raise not_found()
    n.is_read = True
    db.commit()
    return ok(to_dict(n))
