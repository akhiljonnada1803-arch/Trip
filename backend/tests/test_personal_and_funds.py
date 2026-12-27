import uuid

import pytest

from app.finance import (
    FinanceError,
    LedgerExpense,
    LedgerSettlement,
    allocate_pro_rata_largest_remainder,
    calculate_balances,
)


def _h(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _setup_trip(client):
    def reg(name, email):
        r = client.post("/auth/register", json={"full_name": name, "email": email, "password": "password123"})
        assert r.status_code == 201, r.text
        return r.json()

    a = reg("Alice", f"alice-{uuid.uuid4().hex[:6]}@ex.com")
    b = reg("Bob", f"bob-{uuid.uuid4().hex[:6]}@ex.com")
    c = reg("Charlie", f"charlie-{uuid.uuid4().hex[:6]}@ex.com")
    ah, bh, ch = _h(a["access_token"]), _h(b["access_token"]), _h(c["access_token"])

    trip = client.post(
        "/trips",
        headers=ah,
        json={"name": "Ladakh", "destination": "Leh", "start_date": "2026-12-28", "end_date": "2027-01-03"},
    ).json()
    tid = trip["id"]
    for h in (bh, ch):
        inv = client.post(f"/trips/{tid}/invitations", headers=ah, json={}).json()
        assert client.post("/invitations/accept", headers=h, json={"token": inv["token"]}).status_code == 200
    return tid, (a["user"]["id"], ah), (b["user"]["id"], bh), (c["user"]["id"], ch)


def test_pro_rata_fund_allocation_largest_remainder():
    # Alice=600, Bob=400; allocate 500 -> 300, 200
    assert allocate_pro_rata_largest_remainder(50_000, {"b": 40_000, "a": 60_000}) == {
        "a": 30_000,
        "b": 20_000,
    }
    # Tie-breaker on 100 across 3 equal pools -> ascending user_id gets +1
    assert allocate_pro_rata_largest_remainder(100, {"c": 100, "a": 100, "b": 100}) == {
        "a": 34,
        "b": 33,
        "c": 33,
    }
    with pytest.raises(FinanceError):
        allocate_pro_rata_largest_remainder(1000, {"a": 400, "b": 400})


def test_personal_expense_allocation_privacy_and_scope_conversion(client):
    tid, (a_id, ah), (b_id, bh), (c_id, ch) = _setup_trip(client)

    # Personal expense by Alice: 100% owner payer & share, private to Alice, 0 group liability.
    p = client.post(
        f"/trips/{tid}/expenses",
        headers=ah,
        json={
            "scope": "personal",
            "title": "Jacket",
            "category": "shopping",
            "total_amount_paise": 250_000,
            "expense_date": "2026-12-28",
        },
    )
    assert p.status_code == 201, p.text
    p_data = p.json()
    assert p_data["scope"] == "personal"
    assert p_data["owner_id"] == a_id
    assert p_data["payers"][0]["amount_paise"] == 250_000
    assert p_data["shares"][0]["share_paise"] == 250_000

    # Bob cannot see or fetch Alice's personal expense or see it in audit logs.
    assert client.get(f"/trips/{tid}/expenses", headers=bh).json() == []
    assert client.get(f"/trips/{tid}/expenses?scope=personal", headers=bh).json() == []
    assert client.get(f"/trips/{tid}/expenses/{p_data['id']}", headers=bh).status_code == 403
    assert len(client.get(f"/trips/{tid}/expenses?scope=personal", headers=ah).json()) == 1
    assert not any(l["entity_type"] == "personal_expense" for l in client.get(f"/trips/{tid}/audit-logs", headers=bh).json())

    # Group balances & spending remain zero.
    assert all(x["net_balance_paise"] == 0 for x in client.get(f"/trips/{tid}/balances", headers=ah).json()["balances"])
    assert client.get(f"/trips/{tid}/reports/group", headers=ah).json()["total_actual_spending_paise"] == 0
    assert client.get(f"/trips/{tid}/reports/individual", headers=ah).json()["personal_spending_paise"] == 250_000

    # Convert personal -> shared (equal across Alice & Bob): ₹2,500 -> ₹1,250 each.
    conv = client.post(
        f"/trips/{tid}/expenses/{p_data['id']}/convert-scope",
        headers=ah,
        json={
            "expected_version": 1,
            "target_scope": "shared",
            "split_method": "equal",
            "participant_ids": [a_id, b_id],
            "reason": "Actually shared rain gear",
        },
    )
    assert conv.status_code == 200, conv.text
    assert conv.json()["scope"] == "shared"
    assert conv.json()["version"] == 2
    assert len(client.get(f"/trips/{tid}/expenses?scope=shared", headers=bh).json()) == 1

    bal = {x["user_id"]: x["net_balance_paise"] for x in client.get(f"/trips/{tid}/balances", headers=ah).json()["balances"]}
    assert bal == {a_id: 125_000, b_id: -125_000, c_id: 0}

    # Convert back shared -> personal (must recalculate back to 100% owner & zero out group balance)
    conv_back = client.post(
        f"/trips/{tid}/expenses/{p_data['id']}/convert-scope",
        headers=ah,
        json={
            "expected_version": 2,
            "target_scope": "personal",
            "owner_id": a_id,
            "reason": "Alice kept it",
        },
    )
    assert conv_back.status_code == 200
    assert all(x["net_balance_paise"] == 0 for x in client.get(f"/trips/{tid}/balances", headers=ah).json()["balances"])
    assert any(l["action"] == "scope_converted" for l in client.get(f"/trips/{tid}/audit-logs", headers=ah).json())


def test_combined_common_fund_and_direct_provider_advances(client):
    """Combines common fund contributions, provider payment, unspent fund balance,
    direct provider advance, direct payer, refunds, duplicate reconciliation prevention,
    and confirmed settlement in ONE trip.
    """
    tid, (a_id, ah), (b_id, bh), (c_id, ch) = _setup_trip(client)

    # 1. Organizer creates common trip fund; member cannot create fund or pay providers.
    assert client.post(f"/trips/{tid}/fund", headers=bh, json={}).status_code == 403
    fund = client.post(f"/trips/{tid}/fund", headers=ah, json={"name": "Leh Pool"}).json()
    assert fund["current_balance_paise"] == 0

    # Alice contributes ₹600, Bob contributes ₹400 (total fund = ₹1,000).
    assert client.post(
        f"/trips/{tid}/fund/contributions",
        headers=ah,
        json={"member_id": a_id, "amount_paise": 60_000, "tx_date": "2026-12-27"},
    ).status_code == 201
    assert client.post(
        f"/trips/{tid}/fund/contributions",
        headers=bh,
        json={"member_id": b_id, "amount_paise": 40_000, "tx_date": "2026-12-27"},
    ).status_code == 201

    # Member cannot record someone else's contribution.
    assert client.post(
        f"/trips/{tid}/fund/contributions",
        headers=ch,
        json={"member_id": a_id, "amount_paise": 10_000, "tx_date": "2026-12-27"},
    ).status_code == 403

    # Unspent contributions MUST NOT enter settlement balances.
    assert all(x["net_balance_paise"] == 0 for x in client.get(f"/trips/{tid}/balances", headers=ah).json()["balances"])

    # 2. Organizer pays provider ₹500 from common fund (unreconciled advance).
    # Member cannot pay provider; overdraft rejected.
    assert client.post(
        f"/trips/{tid}/fund/provider-payments",
        headers=bh,
        json={"provider_name": "Camp", "amount_paise": 50_000, "tx_date": "2026-12-27"},
    ).status_code == 403
    assert client.post(
        f"/trips/{tid}/fund/provider-payments",
        headers=ah,
        json={"provider_name": "Camp", "amount_paise": 120_000, "tx_date": "2026-12-27"},
    ).status_code == 400
    fp = client.post(
        f"/trips/{tid}/fund/provider-payments",
        headers=ah,
        json={"provider_name": "Tent Camp", "amount_paise": 50_000, "tx_date": "2026-12-27"},
    ).json()
    assert fp["reconciliation_status"] == "unreconciled"

    # 3. Charlie pays ₹300 direct provider advance to Tent Camp (unreconciled).
    da = client.post(
        f"/trips/{tid}/contributions",
        headers=ch,
        json={
            "contributor_id": c_id,
            "advance_type": "direct_provider",
            "provider_name": "Tent Camp",
            "amount_paise": 30_000,
            "contribution_date": "2026-12-27",
        },
    ).json()
    assert da["reconciliation_status"] == "unreconciled"

    # Still NO settlement balance impact while both advances are unreconciled!
    assert all(x["net_balance_paise"] == 0 for x in client.get(f"/trips/{tid}/balances", headers=ah).json()["balances"])

    # 4. Actual Tent Camp expense ₹1,200 (equal share ₹400 each):
    #    - ₹500 reconciled from common fund provider_payment (pro-rata: Alice +300, Bob +200)
    #    - ₹300 reconciled from Charlie's direct_provider advance (credited ONCE to Charlie)
    #    - ₹400 paid directly by Bob at check-in
    exp = client.post(
        f"/trips/{tid}/expenses",
        headers=ah,
        json={
            "scope": "shared",
            "title": "Tent Camp",
            "category": "accommodation",
            "total_amount_paise": 120_000,
            "expense_date": "2026-12-28",
            "split_method": "equal",
            "payers": [{"user_id": b_id, "amount_paise": 40_000}],
            "participant_ids": [a_id, b_id, c_id],
            "advance_allocations": [
                {"source_type": "common_fund", "fund_transaction_id": fp["id"], "amount_paise": 50_000, "idempotency_key": "alloc-fp-1"},
                {"source_type": "direct_provider", "contribution_id": da["id"], "amount_paise": 30_000, "idempotency_key": "alloc-da-1"},
            ],
        },
    )
    assert exp.status_code == 201, exp.text
    exp_data = exp.json()
    assert exp_data["funding_source"] == "mixed"

    # Duplicate reconciliation MUST be rejected!
    dup = client.post(
        f"/trips/{tid}/expenses/{exp_data['id']}/reconcile",
        headers=ah,
        json={"allocations": [{"source_type": "direct_provider", "contribution_id": da["id"], "amount_paise": 30_000}]},
    )
    assert dup.status_code == 409

    # Expected balances:
    # Alice:   0 (direct) - 400 (share) + 300 (applied fund) = -100 (-10000)
    # Bob:   400 (direct) - 400 (share) + 200 (applied fund) = +200 (+20000)
    # Charlie: 300 (direct advance reconciled once) - 400 (share) = -100 (-10000)
    # Sum = 0!
    bal_resp = client.get(f"/trips/{tid}/balances", headers=ah).json()
    assert bal_resp["total_net_paise"] == 0
    bal_map = {x["user_id"]: x["net_balance_paise"] for x in bal_resp["balances"]}
    assert bal_map == {a_id: -10_000, b_id: 20_000, c_id: -10_000}

    # Cannot convert an advance-funded shared expense to personal.
    assert client.post(
        f"/trips/{tid}/expenses/{exp_data['id']}/convert-scope",
        headers=ah,
        json={"expected_version": 1, "target_scope": "personal"},
    ).status_code == 400

    # Fund overview shows ₹500 unspent (Alice ₹300, Bob ₹200), ₹500 applied, 0 unreconciled!
    f_ov = client.get(f"/trips/{tid}/fund", headers=bh).json()
    assert f_ov["current_balance_paise"] == 50_000
    assert f_ov["total_applied_to_expenses_paise"] == 50_000
    assert f_ov["total_unreconciled_payments_paise"] == 0
    unspent_map = {m["user_id"]: m["unspent_paise"] for m in f_ov["member_summaries"]}
    assert unspent_map == {a_id: 30_000, b_id: 20_000}

    # 5. Another provider payment ₹200 followed by ₹200 refund -> back to ₹500 cash & refunded status.
    fp2 = client.post(
        f"/trips/{tid}/fund/provider-payments",
        headers=ah,
        json={"provider_name": "Permit Office", "amount_paise": 20_000, "tx_date": "2026-12-28"},
    ).json()
    ref = client.post(
        f"/trips/{tid}/fund/refunds",
        headers=ah,
        json={"related_tx_id": fp2["id"], "amount_paise": 20_000, "tx_date": "2026-12-29", "note": "Cancelled"},
    )
    assert ref.status_code == 201
    f_ov2 = client.get(f"/trips/{tid}/fund", headers=ah).json()
    assert f_ov2["current_balance_paise"] == 50_000
    assert f_ov2["total_refunds_paise"] == 20_000

    # 6. Reports reflect fund balance, applied fund, and zero unreconciled direct advance.
    grp = client.get(f"/trips/{tid}/reports/group", headers=ah).json()
    assert grp["total_actual_spending_paise"] == 120_000
    assert grp["common_fund_balance_paise"] == 50_000
    assert grp["common_fund_applied_paise"] == 50_000
    assert grp["unreconciled_direct_advances_paise"] == 0

    indiv_a = client.get(f"/trips/{tid}/reports/individual", headers=ah).json()
    assert indiv_a["applied_fund_contributions_paise"] == 30_000
    assert indiv_a["unspent_fund_contributions_paise"] == 30_000
    assert indiv_a["net_balance_paise"] == -10_000

    # 7. Confirmed repayment Alice -> Bob ₹100 settles Alice to 0 and Bob to +100.
    st = client.post(
        f"/trips/{tid}/settlements",
        headers=ah,
        json={"from_user_id": a_id, "to_user_id": b_id, "amount_paise": 10_000},
    ).json()
    assert client.post(
        f"/trips/{tid}/settlements/{st['id']}/confirm",
        headers=bh,
        json={"decision": "confirmed"},
    ).status_code == 200
    bal_after = {x["user_id"]: x["net_balance_paise"] for x in client.get(f"/trips/{tid}/balances", headers=ah).json()["balances"]}
    assert bal_after == {a_id: 0, b_id: 10_000, c_id: -10_000}


def test_direct_provider_advance_refund_and_balance_invariant(client):
    tid, (a_id, ah), (b_id, bh), _ = _setup_trip(client)
    da = client.post(
        f"/trips/{tid}/contributions",
        headers=bh,
        json={"contributor_id": b_id, "advance_type": "direct_provider", "provider_name": "Kayak", "amount_paise": 30_000, "contribution_date": "2026-12-27"},
    ).json()
    # Refund ₹100 of unreconciled advance; ₹200 left unreconciled.
    r = client.post(f"/trips/{tid}/contributions/{da['id']}/refund", headers=bh, json={"amount_paise": 10_000, "reason": "Rain"})
    assert r.status_code == 200
    assert r.json()["refunded_paise"] == 10_000
    # Over-allocating ₹250 rejected (only ₹200 available).
    bad = client.post(
        f"/trips/{tid}/expenses",
        headers=ah,
        json={
            "title": "Kayak",
            "category": "activities",
            "total_amount_paise": 25_000,
            "expense_date": "2026-12-28",
            "split_method": "equal",
            "participant_ids": [a_id, b_id],
            "advance_allocations": [{"source_type": "direct_provider", "contribution_id": da["id"], "amount_paise": 25_000}],
        },
    )
    assert bad.status_code == 400

    # Unit check of calculate_balances with applied_fund_credits + confirmed repayment sign.
    res = calculate_balances(
        ["a", "b"],
        [LedgerExpense(payers=[("a", 500)], shares=[("a", 500), ("b", 500)], applied_fund_credits=[("b", 500)])],
        [LedgerSettlement("b", "a", 0, "confirmed")],
    )
    assert {x.user_id: x.net_balance_paise for x in res} == {"a": 0, "b": 0}


def test_trip_and_personal_budget_enforcement(client):
    tid, (a_id, ah), (b_id, bh), _ = _setup_trip(client)

    # Organizer sets trip shared budget = ₹1,000; member cannot change trip budget.
    assert client.patch(f"/trips/{tid}", headers=bh, json={"budget_paise": 50_000}).status_code == 403
    upd = client.patch(f"/trips/{tid}", headers=ah, json={"budget_paise": 100_000})
    assert upd.status_code == 200
    assert upd.json()["budget_paise"] == 100_000

    # Shared ₹700 fits; shared ₹400 exceeds ₹1,000 budget (remaining ₹300).
    e1 = client.post(
        f"/trips/{tid}/expenses",
        headers=ah,
        json={
            "scope": "shared",
            "title": "Hotel",
            "category": "accommodation",
            "total_amount_paise": 70_000,
            "expense_date": "2026-12-28",
            "split_method": "equal",
            "payers": [{"user_id": a_id, "amount_paise": 70_000}],
            "participant_ids": [a_id, b_id],
        },
    )
    assert e1.status_code == 201
    over = client.post(
        f"/trips/{tid}/expenses",
        headers=bh,
        json={
            "scope": "shared",
            "title": "Fancy Dinner",
            "category": "food",
            "total_amount_paise": 40_000,
            "expense_date": "2026-12-28",
            "split_method": "equal",
            "payers": [{"user_id": b_id, "amount_paise": 40_000}],
            "participant_ids": [a_id, b_id],
        },
    )
    assert over.status_code == 400
    assert "budget" in over.json()["detail"].lower()

    # Exact fit ₹300 succeeds -> remaining ₹0.
    e2 = client.post(
        f"/trips/{tid}/expenses",
        headers=bh,
        json={
            "scope": "shared",
            "title": "Cab",
            "category": "transportation",
            "total_amount_paise": 30_000,
            "expense_date": "2026-12-28",
            "split_method": "equal",
            "payers": [{"user_id": b_id, "amount_paise": 30_000}],
            "participant_ids": [a_id, b_id],
        },
    )
    assert e2.status_code == 201
    dash = client.get(f"/trips/{tid}/dashboard", headers=ah).json()
    assert dash["budget_paise"] == 100_000
    assert dash["budget_remaining_paise"] == 0

    # Personal budget enforced independently from trip budget!
    pb = client.patch(f"/trips/{tid}/members/me/budget", headers=ah, json={"personal_budget_paise": 50_000})
    assert pb.status_code == 200
    p_ok = client.post(
        f"/trips/{tid}/expenses",
        headers=ah,
        json={"scope": "personal", "title": "Shoes", "category": "shopping", "total_amount_paise": 30_000, "expense_date": "2026-12-28"},
    )
    assert p_ok.status_code == 201
    p_over = client.post(
        f"/trips/{tid}/expenses",
        headers=ah,
        json={"scope": "personal", "title": "Watch", "category": "shopping", "total_amount_paise": 25_000, "expense_date": "2026-12-28"},
    )
    assert p_over.status_code == 400

    # Converting personal ₹300 -> shared fails because shared budget has ₹0 left.
    conv_over = client.post(
        f"/trips/{tid}/expenses/{p_ok.json()['id']}/convert-scope",
        headers=ah,
        json={"expected_version": 1, "target_scope": "shared", "split_method": "equal", "participant_ids": [a_id, b_id]},
    )
    assert conv_over.status_code == 400

    # Refunding ₹200 frees ₹200 of shared budget room!
    ref = client.post(
        f"/trips/{tid}/expenses/{e1.json()['id']}/refund",
        headers=ah,
        json={
            "total_amount_paise": 20_000,
            "expense_date": "2026-12-29",
            "payers": [{"user_id": a_id, "amount_paise": 20_000}],
            "participant_ids": [a_id, b_id],
        },
    )
    assert ref.status_code == 201
    assert client.get(f"/trips/{tid}/dashboard", headers=ah).json()["budget_remaining_paise"] == 20_000

    # Now ₹200 shared expense fits!
    e3 = client.post(
        f"/trips/{tid}/expenses",
        headers=ah,
        json={
            "scope": "shared",
            "title": "Snacks",
            "category": "food",
            "total_amount_paise": 20_000,
            "expense_date": "2026-12-29",
            "split_method": "equal",
            "payers": [{"user_id": a_id, "amount_paise": 20_000}],
            "participant_ids": [a_id, b_id],
        },
    )
    assert e3.status_code == 201
    indiv = client.get(f"/trips/{tid}/reports/individual", headers=ah).json()
    assert indiv["personal_budget_paise"] == 50_000
    assert indiv["personal_budget_remaining_paise"] == 20_000


def test_trip_memories_with_photo_and_permissions(client):
    import base64

    tid, (a_id, ah), (b_id, bh), _ = _setup_trip(client)
    tiny_png = base64.b64encode(b"\x89PNG\r\n\x1a\nfake").decode("ascii")

    # Alice creates a memory with a photo; Bob can view it, cannot delete it.
    m = client.post(
        f"/trips/{tid}/memories",
        headers=ah,
        json={"caption": "Sunset at Pangong", "place": "Pangong Lake", "memory_date": "2026-12-29", "photo_base64": tiny_png, "mime_type": "image/png"},
    )
    assert m.status_code == 201, m.text
    mem_id = m.json()["id"]
    assert m.json()["photo_base64"] == tiny_png

    listed = client.get(f"/trips/{tid}/memories", headers=bh)
    assert listed.status_code == 200
    assert len(listed.json()) == 1
    assert listed.json()[0]["caption"] == "Sunset at Pangong"

    assert client.delete(f"/trips/{tid}/memories/{mem_id}", headers=bh).status_code == 403
    assert client.delete(f"/trips/{tid}/memories/{mem_id}", headers=ah).status_code == 200
    assert client.get(f"/trips/{tid}/memories", headers=ah).json() == []

    # Stop-wise memory upload + filter + invalid stop_id check.
    stop = client.post(f"/trips/{tid}/stops", headers=ah, json={"title": "Borra Caves"})
    assert stop.status_code == 201
    sid = stop.json()["id"]
    ms = client.post(
        f"/trips/{tid}/memories",
        headers=bh,
        json={"caption": "Inside the caves", "stop_id": sid, "memory_date": "2026-12-29", "photo_base64": tiny_png, "mime_type": "image/png"},
    )
    assert ms.status_code == 201, ms.text
    assert ms.json()["stop_id"] == sid and ms.json()["stop_title"] == "Borra Caves"
    assert len(client.get(f"/trips/{tid}/memories?stop_id={sid}", headers=ah).json()) == 1
    bad_stop = client.post(
        f"/trips/{tid}/memories",
        headers=ah,
        json={"caption": "Bad stop", "stop_id": "nonexistent-stop", "memory_date": "2026-12-29"},
    )
    assert bad_stop.status_code == 400
    assert client.delete(f"/trips/{tid}/memories/{ms.json()['id']}", headers=ah).status_code == 200


def test_trip_tickets_crud_and_permissions(client):
    import base64

    tid, (a_id, ah), (b_id, bh), _ = _setup_trip(client)
    tiny_jpg = base64.b64encode(b"\xff\xd8\xff\xe0fake").decode("ascii")

    t = client.post(
        f"/trips/{tid}/tickets",
        headers=ah,
        json={
            "title": "Vande Bharat",
            "ticket_type": "train",
            "provider": "IRCTC",
            "pnr_or_ref": "PNR2841920143",
            "travel_date": "2026-12-28",
            "travel_time": "06:30 AM",
            "notes": "Coach C4, Seat 21-22",
            "attachment_base64": tiny_jpg,
            "mime_type": "image/jpeg",
        },
    )
    assert t.status_code == 201, t.text
    ticket_id = t.json()["id"]
    assert t.json()["pnr_or_ref"] == "PNR2841920143"
    assert t.json()["attachment_base64"] == tiny_jpg

    listed = client.get(f"/trips/{tid}/tickets", headers=bh)
    assert listed.status_code == 200
    assert len(listed.json()) == 1

    assert client.delete(f"/trips/{tid}/tickets/{ticket_id}", headers=bh).status_code == 403
    assert client.delete(f"/trips/{tid}/tickets/{ticket_id}", headers=ah).status_code == 200
    assert client.get(f"/trips/{tid}/tickets", headers=ah).json() == []

    # Minimal PDF ticket without PNR/operator/time/notes.
    tiny_pdf = base64.b64encode(b"%PDF-1.4\n1 0 obj<<>>endobj\n%%EOF").decode("ascii")
    p = client.post(
        f"/trips/{tid}/tickets",
        headers=ah,
        json={
            "title": "BLR to Munnar Bus",
            "ticket_type": "bus",
            "travel_date": "2026-12-28",
            "attachment_base64": tiny_pdf,
            "mime_type": "application/pdf",
        },
    )
    assert p.status_code == 201, p.text
    assert p.json()["mime_type"] == "application/pdf"
    assert p.json()["attachment_base64"] == tiny_pdf
    assert p.json()["pnr_or_ref"] is None
    assert p.json()["provider"] is None

    # Unsupported mime type rejected.
    bad = client.post(
        f"/trips/{tid}/tickets",
        headers=ah,
        json={
            "title": "Bad file",
            "ticket_type": "other",
            "travel_date": "2026-12-28",
            "attachment_base64": tiny_pdf,
            "mime_type": "application/x-msdownload",
        },
    )
    assert bad.status_code == 400
    assert client.delete(f"/trips/{tid}/tickets/{p.json()['id']}", headers=ah).status_code == 200


def test_trip_stops_route_and_permissions(client):
    tid, (a_id, ah), (b_id, bh), _ = _setup_trip(client)

    s1 = client.post(f"/trips/{tid}/stops", headers=ah, json={"title": "Borra Caves", "scheduled_time": "Day 1 • 9 AM"})
    s2 = client.post(f"/trips/{tid}/stops", headers=bh, json={"title": "Coffee Museum"})
    assert s1.status_code == 201 and s2.status_code == 201
    assert s1.json()["stop_order"] < s2.json()["stop_order"]

    # Member toggles stop covered -> covered_at populated, then uncovered -> cleared.
    cov = client.patch(f"/trips/{tid}/stops/{s1.json()['id']}", headers=bh, json={"is_covered": True})
    assert cov.status_code == 200 and cov.json()["is_covered"] is True and cov.json()["covered_at"] is not None
    uncov = client.patch(f"/trips/{tid}/stops/{s1.json()['id']}", headers=ah, json={"is_covered": False})
    assert uncov.status_code == 200 and uncov.json()["is_covered"] is False and uncov.json()["covered_at"] is None

    # Non-author member cannot delete Alice's stop; organizer Alice can delete Bob's stop.
    assert client.delete(f"/trips/{tid}/stops/{s1.json()['id']}", headers=bh).status_code == 403
    assert client.delete(f"/trips/{tid}/stops/{s2.json()['id']}", headers=ah).status_code == 200
    assert len(client.get(f"/trips/{tid}/stops", headers=ah).json()) == 1

    # Reorder stops up/down.
    s3 = client.post(f"/trips/{tid}/stops", headers=ah, json={"title": "Chaparai"})
    moved = client.post(f"/trips/{tid}/stops/{s3.json()['id']}/move", headers=ah, json={"direction": "up"})
    assert moved.status_code == 200
    assert [x["id"] for x in moved.json()] == [s3.json()["id"], s1.json()["id"]]

    # Organizer can edit and delete trip; non-organizer cannot delete trip.
    assert client.delete(f"/trips/{tid}", headers=bh).status_code == 403
    upd = client.patch(f"/trips/{tid}", headers=ah, json={"name": "Araku Updated", "destination": "Araku Valley"})
    assert upd.status_code == 200 and upd.json()["name"] == "Araku Updated"
    assert client.delete(f"/trips/{tid}", headers=ah).status_code == 200
    assert tid not in [x["id"] for x in client.get("/trips", headers=ah).json()]
