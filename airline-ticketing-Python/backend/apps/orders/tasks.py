from __future__ import annotations

from celery import shared_task

from apps.orders.services import TicketingService


@shared_task(bind=True, autoretry_for=(Exception,), retry_backoff=True, retry_kwargs={"max_retries": 3})
def issue_order_tickets_task(self, order_id: int):
    return TicketingService.issue_order_tickets(order_id)
