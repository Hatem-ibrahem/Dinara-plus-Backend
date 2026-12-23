from sqlalchemy.orm import Session
from app.models.models import Order
from app.utils.common import next_code, notify_org


def create_order(db: Session, *, buyer_org_id, supplier_org_id, summary, quantity, unit, total, currency="EGP",
                 quote_id=None, thread_id=None) -> Order:
    order = Order(order_code=next_code(db, "order_code_seq", "ORD"), buyer_org_id=buyer_org_id,
                  supplier_org_id=supplier_org_id, item_summary_ar=summary, quantity=quantity, unit=unit,
                  total_amount=total, currency_code=currency, quote_id=quote_id, thread_id=thread_id)
    db.add(order)
    db.flush()
    notify_org(db, supplier_org_id, "order", f"أمر شراء جديد {order.order_code}", summary)
    return order
