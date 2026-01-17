from app.models.payment import Payment


def serialize_payment(payment: Payment) -> dict:
    return {
        "id": payment.id,
        "amount": float(payment.amount),
        "date": payment.date.isoformat(),
        "customer_id": payment.customer_id,
    }


def serialize_payments(payments: list) -> list[dict]:
    return [serialize_payment(payment) for payment in payments]
