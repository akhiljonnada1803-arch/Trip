import uuid


def _auth_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _register(client, name: str, email: str, password: str = "secret1234"):
    r = client.post(
        "/auth/register",
        json={"full_name": name, "email": email, "password": password},
    )
    assert r.status_code == 201, r.text
    return r.json()


def test_end_to_end_trip_ledger_mvp(client):
    alice = _register(client, "Alice", "alice@example.com")
    bob = _register(client, "Bob", "bob@example.com")
    charlie = _register(client, "Charlie", "charlie@example.com")
    outsider = _register(client, "Eve", "eve@example.com")

    alice_h = _auth_headers(alice["access_token"])
    bob_h = _auth_headers(bob["access_token"])
    charlie_h = _auth_headers(charlie["access_token"])
    eve_h = _auth_headers(outsider["access_token"])

    # Create trip
    trip_r = client.post(
        "/trips",
        headers=alice_h,
        json={
            "name": "Gokarna Weekend",
            "destination": "Gokarna",
            "start_date": "2026-12-28",
            "end_date": "2026-12-30",
        },
    )
    assert trip_r.status_code == 201, trip_r.text
    trip_id = trip_r.json()["id"]

    # Unauthorized outsider cannot view trip
    assert client.get(f"/trips/{trip_id}", headers=eve_h).status_code == 403

    # Invite Bob & Charlie; revoke a third invitation
    inv_b = client.post(f"/trips/{trip_id}/invitations", headers=alice_h, json={}).json()
    inv_c = client.post(f"/trips/{trip_id}/invitations", headers=alice_h, json={}).json()
    inv_rev = client.post(f"/trips/{trip_id}/invitations", headers=alice_h, json={}).json()
    assert client.post(
        f"/trips/{trip_id}/invitations/{inv_rev['id']}/revoke", headers=alice_h
    ).status_code == 200
    assert client.post(
        "/invitations/accept", headers=eve_h, json={"token": inv_rev["token"]}
    ).status_code == 400

    assert client.post(
        "/invitations/accept", headers=bob_h, json={"token": inv_b["token"]}
    ).status_code == 200
    assert client.post(
        "/invitations/accept", headers=charlie_h, json={"token": inv_c["token"]}
    ).status_code == 200

    # Non-organizer cannot invite
    assert client.post(f"/trips/{trip_id}/invitations", headers=bob_h, json={}).status_code == 403

    # Commitment (tent ₹350/person, advance ₹140/person) + contributions must NOT double-count!
    a_id, b_id, c_id = alice["user"]["id"], bob["user"]["id"], charlie["user"]["id"]
    com_r = client.post(
        f"/trips/{trip_id}/commitments",
        headers=alice_h,
        json={
            "description": "Tent accommodation",
            "expected_date": "2026-12-28",
            "participants": [
                {"user_id": a_id, "expected_share_paise": 35_000, "required_advance_paise": 14_000},
                {"user_id": b_id, "expected_share_paise": 35_000, "required_advance_paise": 14_000},
                {"user_id": c_id, "expected_share_paise": 35_000, "required_advance_paise": 14_000},
            ],
        },
    )
    assert com_r.status_code == 201, com_r.text
    com_id = com_r.json()["id"]

    ctr = client.post(
        f"/trips/{trip_id}/contributions",
        headers=bob_h,
        json={
            "commitment_id": com_id,
            "contributor_id": b_id,
            "receiver_id": a_id,
            "amount_paise": 14_000,
            "contribution_date": "2026-12-27",
            "payment_reference": "ADV-B-01",
        },
    )
    assert ctr.status_code == 201, ctr.text
    coms = client.get(f"/trips/{trip_id}/commitments", headers=alice_h).json()
    assert coms[0]["status"] == "partially_funded"
    assert coms[0]["total_contributed_paise"] == 14_000

    # Balance MUST still be 0 for everyone after an advance contribution.
    bal0 = client.get(f"/trips/{trip_id}/balances", headers=alice_h).json()
    assert all(b["net_balance_paise"] == 0 for b in bal0["balances"])

    # Offline-style expense creation with client UUID & idempotency key (equal split ₹100)
    offline_id = str(uuid.uuid4())
    idem_key = f"exp-{uuid.uuid4()}"
    exp_payload = {
        "id": offline_id,
        "idempotency_key": idem_key,
        "title": "Beach snacks",
        "category": "food",
        "total_amount_paise": 10_000,
        "expense_date": "2026-12-28",
        "split_method": "equal",
        "payers": [{"user_id": a_id, "amount_paise": 10_000}],
        "participant_ids": [a_id, b_id, c_id],
    }
    e1 = client.post(f"/trips/{trip_id}/expenses", headers=alice_h, json=exp_payload)
    e1_retry = client.post(f"/trips/{trip_id}/expenses", headers=alice_h, json=exp_payload)
    assert e1.status_code == 201
    assert e1_retry.status_code == 201
    assert e1.json()["id"] == e1_retry.json()["id"] == offline_id
    assert len(client.get(f"/trips/{trip_id}/expenses", headers=alice_h).json()) == 1

    # Multi-payer expense with exact split: Hotel ₹4,000 (A pays ₹2,500, B pays ₹1,500)
    e2 = client.post(
        f"/trips/{trip_id}/expenses",
        headers=bob_h,
        json={
            "title": "Hotel Stay",
            "category": "accommodation",
            "total_amount_paise": 400_000,
            "expense_date": "2026-12-28",
            "split_method": "exact",
            "payers": [
                {"user_id": a_id, "amount_paise": 250_000},
                {"user_id": b_id, "amount_paise": 150_000},
            ],
            "shares": [
                {"user_id": a_id, "share_paise": 150_000},
                {"user_id": b_id, "share_paise": 150_000},
                {"user_id": c_id, "share_paise": 100_000},
            ],
        },
    )
    assert e2.status_code == 201, e2.text
    hotel_id = e2.json()["id"]

    # Member C cannot edit Bob's expense; organizer Alice can (with version bump + audit).
    edit_body = {
        "expected_version": 1,
        "reason": "Corrected dinner note",
        "title": "Hotel Stay (incl. breakfast)",
        "category": "accommodation",
        "total_amount_paise": 400_000,
        "expense_date": "2026-12-28",
        "split_method": "exact",
        "payers": [
            {"user_id": a_id, "amount_paise": 250_000},
            {"user_id": b_id, "amount_paise": 150_000},
        ],
        "shares": [
            {"user_id": a_id, "share_paise": 150_000},
            {"user_id": b_id, "share_paise": 150_000},
            {"user_id": c_id, "share_paise": 100_000},
        ],
    }
    assert client.put(f"/trips/{trip_id}/expenses/{hotel_id}", headers=charlie_h, json=edit_body).status_code == 403
    assert client.put(f"/trips/{trip_id}/expenses/{hotel_id}", headers=alice_h, json=edit_body).status_code == 200

    # Stale offline edit (expected_version=1 when server is v2) -> 409 conflict logged!
    conflict = client.put(f"/trips/{trip_id}/expenses/{hotel_id}", headers=bob_h, json=edit_body)
    assert conflict.status_code == 409
    assert conflict.json()["detail"]["code"] == "VERSION_CONFLICT"

    # Voiding beach snacks and attempting stale edit -> EDIT_ON_VOIDED conflict preserved.
    assert client.post(
        f"/trips/{trip_id}/expenses/{offline_id}/void",
        headers=alice_h,
        json={"expected_version": 1, "reason": "Duplicate bill"},
    ).status_code == 200
    void_conflict = client.put(
        f"/trips/{trip_id}/expenses/{offline_id}",
        headers=alice_h,
        json={
            **edit_body,
            "expected_version": 1,
            "title": "Should not resurrect",
            "total_amount_paise": 10_000,
            "split_method": "equal",
            "payers": [{"user_id": a_id, "amount_paise": 10_000}],
            "participant_ids": [a_id, b_id, c_id],
            "shares": [],
        },
    )
    assert void_conflict.status_code == 409
    assert void_conflict.json()["detail"]["code"] == "EDIT_ON_VOIDED"

    # Percentage split expense: Cab ₹1,000 split 50% / 30% / 20%
    e3 = client.post(
        f"/trips/{trip_id}/expenses",
        headers=charlie_h,
        json={
            "title": "Airport Cab",
            "category": "transportation",
            "total_amount_paise": 100_000,
            "expense_date": "2026-12-28",
            "split_method": "percentage",
            "payers": [{"user_id": c_id, "amount_paise": 100_000}],
            "shares": [
                {"user_id": a_id, "percentage_bps": 5000},
                {"user_id": b_id, "percentage_bps": 3000},
                {"user_id": c_id, "percentage_bps": 2000},
            ],
        },
    )
    assert e3.status_code == 201, e3.text

    # Expected balances (snacks voided, advances excluded):
    # Hotel: A +1000, B 0, C -1000
    # Cab: A -500, B -300, C +800
    # Net: A +500, B -300, C -200 (sum == 0)
    bal = client.get(f"/trips/{trip_id}/balances", headers=alice_h).json()
    assert bal["total_net_paise"] == 0
    bal_map = {b["user_id"]: b["net_balance_paise"] for b in bal["balances"]}
    assert bal_map == {a_id: 50_000, b_id: -30_000, c_id: -20_000}

    # Record repayment B -> A ₹300; sender cannot confirm, receiver must confirm!
    st_r = client.post(
        f"/trips/{trip_id}/settlements",
        headers=bob_h,
        json={
            "from_user_id": b_id,
            "to_user_id": a_id,
            "amount_paise": 30_000,
            "payment_reference": "UPI-REF-123",
        },
    )
    assert st_r.status_code == 201
    st_id = st_r.json()["id"]
    assert st_r.json()["status"] == "recorded"

    # Unconfirmed repayment does not affect net balances yet.
    bal_pending = client.get(f"/trips/{trip_id}/balances", headers=alice_h).json()
    assert {b["user_id"]: b["net_balance_paise"] for b in bal_pending["balances"]}[b_id] == -30_000

    assert client.post(
        f"/trips/{trip_id}/settlements/{st_id}/confirm",
        headers=bob_h,
        json={"decision": "confirmed"},
    ).status_code == 403

    confirm_r = client.post(
        f"/trips/{trip_id}/settlements/{st_id}/confirm",
        headers=alice_h,
        json={"decision": "confirmed", "note": "Received"},
    )
    assert confirm_r.status_code == 200
    assert confirm_r.json()["status"] == "confirmed"

    bal_after = client.get(f"/trips/{trip_id}/balances", headers=alice_h).json()
    assert {b["user_id"]: b["net_balance_paise"] for b in bal_after["balances"]} == {
        a_id: 20_000,
        b_id: 0,
        c_id: -20_000,
    }

    # Removing Charlie preserves financial history in balances & blocks Charlie from access.
    assert client.delete(f"/trips/{trip_id}/members/{c_id}", headers=alice_h).status_code == 200
    assert client.get(f"/trips/{trip_id}/balances", headers=charlie_h).status_code == 403
    bal_post_remove = client.get(f"/trips/{trip_id}/balances", headers=alice_h).json()
    charlie_row = next(b for b in bal_post_remove["balances"] if b["user_id"] == c_id)
    assert charlie_row["member_status"] == "removed"
    assert charlie_row["net_balance_paise"] == -20_000

    # Dashboard, group report, individual report, audit logs all succeed & reconcile.
    dash = client.get(f"/trips/{trip_id}/dashboard", headers=alice_h).json()
    assert dash["total_actual_expenses_paise"] == 500_000
    assert dash["total_contributions_paise"] == 14_000
    group = client.get(f"/trips/{trip_id}/reports/group", headers=alice_h).json()
    assert group["category_spending_paise"] == {"accommodation": 400_000, "transportation": 100_000}
    indiv = client.get(f"/trips/{trip_id}/reports/individual", headers=bob_h).json()
    assert indiv["total_contributions_paise"] == 14_000
    assert indiv["net_balance_paise"] == 0
    logs = client.get(f"/trips/{trip_id}/audit-logs", headers=alice_h).json()
    assert any(l["entity_type"] == "sync_conflict" for l in logs)

    # Complete and reopen trip
    assert client.post(f"/trips/{trip_id}/status", headers=alice_h, json={"status": "completed"}).status_code == 200
    assert client.post(f"/trips/{trip_id}/status", headers=alice_h, json={"status": "active", "reason": "Late bill"}).status_code == 200

    # Password recovery flow
    rec = client.post("/auth/recover", json={"email": "bob@example.com"}).json()
    assert "reset_token" in rec
    assert client.post(
        "/auth/reset-password",
        json={"email": "bob@example.com", "reset_token": rec["reset_token"], "new_password": "newpassword123"},
    ).status_code == 200
    assert client.post("/auth/login", json={"email": "bob@example.com", "password": "newpassword123"}).status_code == 200


def test_refund_over_http_and_over_refund_rejected(client):
    alice = _register(client, "Alice", "alice2@example.com")
    bob = _register(client, "Bob", "bob2@example.com")
    ah, bh = _auth_headers(alice["access_token"]), _auth_headers(bob["access_token"])
    a_id, b_id = alice["user"]["id"], bob["user"]["id"]

    trip_id = client.post(
        "/trips",
        headers=ah,
        json={"name": "Coorg", "destination": "Coorg", "start_date": "2026-12-28", "end_date": "2026-12-29"},
    ).json()["id"]
    inv = client.post(f"/trips/{trip_id}/invitations", headers=ah, json={}).json()
    client.post("/invitations/accept", headers=bh, json={"token": inv["token"]})

    exp = client.post(
        f"/trips/{trip_id}/expenses",
        headers=ah,
        json={
            "title": "Jeep safari",
            "category": "activities",
            "total_amount_paise": 200_000,
            "expense_date": "2026-12-28",
            "split_method": "equal",
            "payers": [{"user_id": a_id, "amount_paise": 200_000}],
            "participant_ids": [a_id, b_id],
        },
    ).json()

    # Over-refund rejected
    bad = client.post(
        f"/trips/{trip_id}/expenses/{exp['id']}/refund",
        headers=ah,
        json={
            "total_amount_paise": 250_000,
            "expense_date": "2026-12-29",
            "payers": [{"user_id": a_id, "amount_paise": 250_000}],
            "participant_ids": [a_id, b_id],
        },
    )
    assert bad.status_code == 400

    # Partial refund of ₹1,000 reduces A's receivable from +₹1,000 to +₹500
    ok = client.post(
        f"/trips/{trip_id}/expenses/{exp['id']}/refund",
        headers=ah,
        json={
            "total_amount_paise": 100_000,
            "expense_date": "2026-12-29",
            "reason": "Rain cancellation partial refund",
            "payers": [{"user_id": a_id, "amount_paise": 100_000}],
            "participant_ids": [a_id, b_id],
        },
    )
    assert ok.status_code == 201, ok.text
    bal = {
        b["user_id"]: b["net_balance_paise"]
        for b in client.get(f"/trips/{trip_id}/balances", headers=ah).json()["balances"]
    }
    assert bal == {a_id: 50_000, b_id: -50_000}

