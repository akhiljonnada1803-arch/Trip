from datetime import datetime, timedelta, timezone

from app.models import User
from app.rate_limit import reset_rate_limiter
from app.security import hash_reset_token


def _reg(client, name: str, email: str, password: str = "password123"):
    r = client.post("/auth/register", json={"full_name": name, "email": email, "password": password})
    assert r.status_code == 201, r.text
    data = r.json()
    return data["user"]["id"], {"Authorization": f"Bearer {data['access_token']}"}


def _setup_two_trips(client):
    reset_rate_limiter()
    a_id, ah = _reg(client, "Alice", "p5-alice@ex.com")
    b_id, bh = _reg(client, "Bob", "p5-bob@ex.com")
    c_id, ch = _reg(client, "Outsider", "p5-eve@ex.com")
    t1 = client.post(
        "/trips", headers=ah, json={"name": "Trip 1", "destination": "Araku", "start_date": "2026-12-27", "end_date": "2026-12-29"}
    ).json()["id"]
    inv = client.post(f"/trips/{t1}/invitations", headers=ah, json={}).json()
    client.post("/invitations/accept", headers=bh, json={"token": inv["token"]})
    t2 = client.post(
        "/trips", headers=ch, json={"name": "Trip 2", "destination": "Goa", "start_date": "2026-12-27", "end_date": "2026-12-29"}
    ).json()["id"]
    return t1, t2, (a_id, ah), (b_id, bh), (c_id, ch)


def test_void_expense_reverses_common_fund_and_direct_advances(client):
    tid, _, (a_id, ah), (b_id, bh), _ = _setup_two_trips(client)

    # Create common fund, Alice & Bob contribute ₹500 each, pay provider ₹600.
    client.post(f"/trips/{tid}/fund", headers=ah, json={"name": "Pool"})
    client.post(f"/trips/{tid}/fund/contributions", headers=ah, json={"member_id": a_id, "amount_paise": 50_000, "tx_date": "2026-12-27"})
    client.post(f"/trips/{tid}/fund/contributions", headers=bh, json={"member_id": b_id, "amount_paise": 50_000, "tx_date": "2026-12-27"})
    fp = client.post(
        f"/trips/{tid}/fund/provider-payments",
        headers=ah,
        json={"provider_name": "Resort", "amount_paise": 60_000, "tx_date": "2026-12-27"},
    ).json()

    # Bob also pays ₹400 direct advance to Cab.
    da = client.post(
        f"/trips/{tid}/contributions",
        headers=bh,
        json={
            "contributor_id": b_id,
            "amount_paise": 40_000,
            "advance_type": "direct_provider",
            "provider_name": "Cab Co",
            "contribution_date": "2026-12-27",
        },
    ).json()

    # Record ₹1,000 shared expense reconciling BOTH advances completely.
    exp = client.post(
        f"/trips/{tid}/expenses",
        headers=ah,
        json={
            "title": "Stay + Cab",
            "category": "accommodation",
            "total_amount_paise": 100_000,
            "expense_date": "2026-12-28",
            "split_method": "equal",
            "payers": [],
            "participant_ids": [a_id, b_id],
            "advance_allocations": [
                {"source_type": "common_fund", "fund_transaction_id": fp["id"], "amount_paise": 60_000},
                {"source_type": "direct_provider", "contribution_id": da["id"], "amount_paise": 40_000},
            ],
        },
    )
    assert exp.status_code == 201, exp.text
    eid = exp.json()["id"]

    # Voiding the expense MUST reverse both allocations back to unreconciled!
    v = client.post(
        f"/trips/{tid}/expenses/{eid}/void",
        headers=ah,
        json={"expected_version": 1, "reason": "Booking cancelled"},
    )
    assert v.status_code == 200, v.text
    assert v.json()["status"] == "voided"
    assert v.json()["advance_allocations"] == []

    # Double-void rejected.
    assert client.post(
        f"/trips/{tid}/expenses/{eid}/void",
        headers=ah,
        json={"expected_version": 2, "reason": "Retry"},
    ).status_code == 400

    # Verify both sources are cleanly back to unreconciled / ₹0 reconciled.
    fund = client.get(f"/trips/{tid}/fund", headers=ah).json()
    fp_after = next(t for t in fund["transactions"] if t["id"] == fp["id"])
    assert fp_after["reconciled_paise"] == 0
    assert fp_after["reconciliation_status"] == "unreconciled"

    ctrs = client.get(f"/trips/{tid}/contributions", headers=bh).json()
    da_after = next(c for c in ctrs if c["id"] == da["id"])
    assert da_after["reconciled_paise"] == 0
    assert da_after["reconciliation_status"] == "unreconciled"

    # Balances reconcile to zero, and audit trail records reversed_allocations.
    bals = client.get(f"/trips/{tid}/balances", headers=ah).json()
    assert bals["total_net_paise"] == 0
    assert all(b["net_balance_paise"] == 0 for b in bals["balances"])
    logs = client.get(f"/trips/{tid}/audit-logs", headers=ah).json()
    void_log = next(l for l in logs if l["entity_id"] == eid and l["action"] == "voided")
    assert "reversed_allocations" in (void_log["new_value"] or "")


def test_cross_trip_unauthorized_and_personal_isolation(client):
    t1, t2, (a_id, ah), (b_id, bh), (c_id, ch) = _setup_two_trips(client)

    # Alice creates a personal expense in Trip 1.
    p = client.post(
        f"/trips/{t1}/expenses",
        headers=ah,
        json={"scope": "personal", "title": "Private Gift", "category": "shopping", "total_amount_paise": 25_000, "expense_date": "2026-12-28"},
    ).json()

    # Outsider Eve (member of Trip 2 only) cannot access ANY Trip 1 endpoint.
    for path in (
        f"/trips/{t1}",
        f"/trips/{t1}/expenses",
        f"/trips/{t1}/expenses/{p['id']}",
        f"/trips/{t1}/balances",
        f"/trips/{t1}/tickets",
        f"/trips/{t1}/stops",
        f"/trips/{t1}/memories",
        f"/trips/{t1}/reports/group",
        f"/trips/{t1}/audit-logs",
    ):
        assert client.get(path, headers=ch).status_code == 403, f"Expected 403 on {path}"

    # Non-organizer Bob cannot perform organizer-only actions.
    assert client.patch(f"/trips/{t1}", headers=bh, json={"name": "Hack"}).status_code == 403
    assert client.delete(f"/trips/{t1}", headers=bh).status_code == 403
    assert client.post(f"/trips/{t1}/status", headers=bh, json={"status": "completed"}).status_code == 403
    assert client.post(f"/trips/{t1}/invitations", headers=bh, json={}).status_code == 403
    assert client.get(f"/trips/{t1}/invitations", headers=bh).status_code == 403
    assert client.post(f"/trips/{t1}/fund", headers=bh, json={"name": "Pool"}).status_code == 403

    # Bob cannot see, get, edit, convert, void, or refund Alice's personal expense.
    assert client.get(f"/trips/{t1}/expenses", headers=bh).json() == []
    assert client.get(f"/trips/{t1}/expenses/{p['id']}", headers=bh).status_code == 403
    assert client.post(
        f"/trips/{t1}/expenses/{p['id']}/convert-scope",
        headers=bh,
        json={"expected_version": 1, "target_scope": "shared", "participant_ids": [a_id, b_id]},
    ).status_code == 403
    assert client.post(
        f"/trips/{t1}/expenses/{p['id']}/void", headers=bh, json={"expected_version": 1, "reason": "No"}
    ).status_code == 403
    assert client.post(
        f"/trips/{t1}/expenses/{p['id']}/refund",
        headers=bh,
        json={"total_amount_paise": 5_000, "expense_date": "2026-12-28", "payers": [{"user_id": a_id, "amount_paise": 5_000}], "participant_ids": [a_id]},
    ).status_code == 403
    logs_bob = client.get(f"/trips/{t1}/audit-logs", headers=bh).json()
    assert not any(l["entity_type"] == "personal_expense" for l in logs_bob)


def test_duplicate_settlement_confirmation_rejected(client):
    tid, _, (a_id, ah), (b_id, bh), _ = _setup_two_trips(client)
    st = client.post(
        f"/trips/{tid}/settlements",
        headers=bh,
        json={"from_user_id": b_id, "to_user_id": a_id, "amount_paise": 10_000},
    ).json()
    assert client.post(f"/trips/{tid}/settlements/{st['id']}/confirm", headers=ah, json={"decision": "confirmed"}).status_code == 200
    assert client.post(f"/trips/{tid}/settlements/{st['id']}/confirm", headers=ah, json={"decision": "confirmed"}).status_code == 400


def test_reset_token_hashed_expiry_and_single_use(client):
    reset_rate_limiter()
    _reg(client, "Hash User", "hash-u@ex.com")
    rec = client.post("/auth/recover", json={"email": "hash-u@ex.com"}).json()
    raw_token = rec["reset_token"]

    # Confirm DB stores SHA-256 hash, NOT plaintext token.
    from app.db import get_db

    db_gen = client.app.dependency_overrides[get_db]()
    db = next(db_gen)
    try:
        u = db.query(User).filter(User.email == "hash-u@ex.com").first()
        assert u.reset_token != raw_token
        assert u.reset_token == hash_reset_token(raw_token)
        # Wrong token rejected.
        assert client.post(
            "/auth/reset-password", json={"email": "hash-u@ex.com", "reset_token": "wrong", "new_password": "newpassword123"}
        ).status_code == 400
        # Valid token succeeds once, then reuse is rejected.
        assert client.post(
            "/auth/reset-password", json={"email": "hash-u@ex.com", "reset_token": raw_token, "new_password": "newpassword123"}
        ).status_code == 200
        assert client.post(
            "/auth/reset-password", json={"email": "hash-u@ex.com", "reset_token": raw_token, "new_password": "anotherpassword123"}
        ).status_code == 400
        # Expired token rejected.
        expired_raw = "expired-tok-value"
        u.reset_token = hash_reset_token(expired_raw)
        u.reset_token_expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
        db.commit()
        assert client.post(
            "/auth/reset-password", json={"email": "hash-u@ex.com", "reset_token": expired_raw, "new_password": "anotherpassword123"}
        ).status_code == 400
    finally:
        db.close()


def test_auth_and_invite_rate_limiting(client):
    reset_rate_limiter()
    # Login limited to 10 attempts / 60s per IP+email.
    for _ in range(10):
        r = client.post("/auth/login", json={"email": "brute@ex.com", "password": "wrong"})
        assert r.status_code == 401
    limited = client.post("/auth/login", json={"email": "brute@ex.com", "password": "wrong"})
    assert limited.status_code == 429
    assert "Retry-After" in limited.headers

    # Recover limited to 5 attempts / 300s per IP+email.
    for _ in range(5):
        assert client.post("/auth/recover", json={"email": "spam@ex.com"}).status_code == 200
    assert client.post("/auth/recover", json={"email": "spam@ex.com"}).status_code == 429

    # Invite accept limited to 10 attempts / 60s per IP+user.
    reset_rate_limiter()
    _, ah = _reg(client, "Inviter", "inv-lim@ex.com")
    for _ in range(10):
        assert client.post("/invitations/accept", headers=ah, json={"token": "bad-token"}).status_code == 404
    assert client.post("/invitations/accept", headers=ah, json={"token": "bad-token"}).status_code == 429
