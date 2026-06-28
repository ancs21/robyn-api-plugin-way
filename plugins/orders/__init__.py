"""Orders plugin — place-order as a saga: reserve -> charge -> confirm.

If any step fails, completed steps are undone in reverse (release stock, refund).
Shows the saga pattern on this design: the runner is imported (pure logic),
the stores the steps mutate arrive via DI.
"""

import json

from robyn import Request, SubRouter

from core.saga import SagaError, run_saga

router = SubRouter(__file__, prefix="/api/orders")


@router.post("/")
def place_order(request: Request, global_dependencies):
    inventory = global_dependencies["inventory"]    # {sku: qty}
    payments = global_dependencies["payments"]       # list of charge records
    orders = global_dependencies["order_store"]      # {id: order}

    body = json.loads(request.body or "{}")
    sku = body["sku"]
    qty = int(body.get("qty", 1))
    amount = int(body.get("amount", 0))

    def reserve(_results):
        if inventory.get(sku, 0) < qty:
            raise ValueError(f"out of stock: {sku}")
        inventory[sku] -= qty
        return {"sku": sku, "qty": qty}

    def release(res):
        inventory[res["sku"]] += res["qty"]

    def charge(_results):
        if amount <= 0:
            raise ValueError("payment declined")
        cid = len(payments) + 1
        payments.append({"id": cid, "amount": amount})
        return {"charge_id": cid, "amount": amount}

    def refund(chg):
        payments.append({"id": None, "refund_of": chg["charge_id"], "amount": -chg["amount"]})

    def confirm(results):
        oid = max(orders, default=0) + 1
        orders[oid] = {"id": oid, "sku": sku, "qty": qty, "charge": results[1]["charge_id"]}
        return {"order_id": oid}

    steps = [
        ("reserve", reserve, release),
        ("charge", charge, refund),
        ("confirm", confirm, lambda r: None),  # final step: nothing to compensate
    ]

    try:
        results = run_saga(steps)
        return orders[results[2]["order_id"]]
    except SagaError as e:
        # 200 with an error body; set Response(status_code=409/402) when
        # the caller needs real HTTP codes.
        return {"error": str(e), "failed_step": e.failed_step}


def register(app):
    app.inject_global(
        inventory={"widget": 5},  # seed stock; real app loads from a DB dep
        payments=[],
        order_store={},
    )
    app.include_router(router)
