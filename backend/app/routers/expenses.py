from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import or_
from sqlalchemy.orm import Session, joinedload

from app.audit import record_audit
from app.db import for_update, get_db
from app.models import Contribution, Expense, ExpensePayer, ExpenseShare, FundTransaction, User, new_uuid
from app.schemas import (
    ExpenseConvertScopeRequest,
    ExpenseCreateRequest,
    ExpenseOut,
    ExpensePayerInput,
    ExpenseRefundRequest,
    ExpenseUpdateRequest,
    ExpenseVoidRequest,
    ReconcileExpenseRequest,
)
from app.security import get_current_user, require_trip_member, require_trip_organizer
from app.services import (
    _recon_status,
    assert_trip_participants,
    assert_within_budget,
    build_advance_allocations,
    compute_shares_or_400,
    derive_funding_source,
    expense_snapshot,
    expense_to_out,
)

router = APIRouter(prefix="/trips/{trip_id}/expenses", tags=["expenses"])


def _load_expense(db: Session, trip_id: str, expense_id: str, *, lock: bool = False) -> Expense:
    if lock:
        # Lock the base expense row first (PostgreSQL forbids FOR UPDATE on outer-joined queries).
        locked = for_update(
            db, db.query(Expense.id).filter(Expense.id == expense_id, Expense.trip_id == trip_id)
        ).first()
        if not locked:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Expense not found.")
    exp = (
        db.query(Expense)
        .options(
            joinedload(Expense.payers),
            joinedload(Expense.shares),
            joinedload(Expense.advance_allocations),
        )
        .filter(Expense.id == expense_id, Expense.trip_id == trip_id)
        .first()
    )
    if not exp:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Expense not found.")
    return exp


@router.get("", response_model=list[ExpenseOut])
def list_expenses(
    trip_id: str,
    scope: str | None = None,
    include_voided: bool = False,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ExpenseOut]:
    require_trip_member(db, trip_id, user.id)
    q = (
        db.query(Expense)
        .options(
            joinedload(Expense.payers),
            joinedload(Expense.shares),
            joinedload(Expense.advance_allocations),
        )
        .filter(Expense.trip_id == trip_id)
    )
    if scope == "personal":
        q = q.filter(Expense.scope == "personal", Expense.owner_id == user.id)
    elif scope == "shared":
        q = q.filter(Expense.scope == "shared")
    elif scope is None:
        # Personal expenses stay private to their owner.
        q = q.filter(or_(Expense.scope == "shared", Expense.owner_id == user.id))
    else:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="scope must be 'personal' or 'shared'.")

    if not include_voided:
        q = q.filter(Expense.status == "posted")
    rows = q.order_by(Expense.expense_date.desc(), Expense.created_at.desc()).all()
    return [expense_to_out(db, e) for e in rows]


@router.get("/{expense_id}", response_model=ExpenseOut)
def get_expense(
    trip_id: str,
    expense_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ExpenseOut:
    require_trip_member(db, trip_id, user.id)
    exp = _load_expense(db, trip_id, expense_id)
    if exp.scope == "personal" and exp.owner_id != user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cannot view another member's personal expense.")
    return expense_to_out(db, exp)


@router.post("", response_model=ExpenseOut, status_code=status.HTTP_201_CREATED)
def create_expense(
    trip_id: str,
    payload: ExpenseCreateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ExpenseOut:
    require_trip_member(db, trip_id, user.id)

    # Idempotency check so offline retries never duplicate financial records.
    if payload.idempotency_key:
        existing = (
            db.query(Expense)
            .options(
                joinedload(Expense.payers),
                joinedload(Expense.shares),
                joinedload(Expense.advance_allocations),
            )
            .filter(Expense.idempotency_key == payload.idempotency_key)
            .first()
        )
        if existing:
            if existing.trip_id != trip_id:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Idempotency key already used for a different trip.",
                )
            return expense_to_out(db, existing)

    if payload.id:
        existing_id = db.get(Expense, payload.id)
        if existing_id:
            if existing_id.trip_id == trip_id:
                return expense_to_out(db, _load_expense(db, trip_id, payload.id))
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Expense ID conflict.")

    expense_id = payload.id or new_uuid()
    owner_id = payload.owner_id or user.id

    if payload.scope == "personal":
        if owner_id != user.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Personal expenses can only be created for yourself.",
            )
        if payload.advance_allocations:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Trip advances cannot be allocated to a personal expense.",
            )
        # Enforce 100% owner payer & 100% owner share so no liabilities leak to other members.
        payer_pairs = [(owner_id, payload.total_amount_paise)]
        effective_split_method = "exact"
        _, computed_shares = compute_shares_or_400(
            total_amount_paise=payload.total_amount_paise,
            split_method="equal",
            payers=[ExpensePayerInput(user_id=owner_id, amount_paise=payload.total_amount_paise)],
            participant_ids=[owner_id],
            shares=[],
        )
        allocs = []
        funding_source = "direct"
    else:
        alloc_total = sum(a.amount_paise for a in payload.advance_allocations)
        payer_pairs, computed_shares = compute_shares_or_400(
            total_amount_paise=payload.total_amount_paise,
            split_method=payload.split_method,
            payers=payload.payers,
            participant_ids=payload.participant_ids,
            shares=payload.shares,
            allocated_advance_paise=alloc_total,
        )
        involved_ids = {uid for uid, _ in payer_pairs} | {s.user_id for s in computed_shares}
        assert_trip_participants(db, trip_id, involved_ids, active_only=True)
        effective_split_method = payload.split_method
        allocs = []
        funding_source = "direct"

    assert_within_budget(
        db,
        trip_id=trip_id,
        scope=payload.scope,
        owner_id=owner_id,
        new_amount_paise=payload.total_amount_paise,
    )

    exp = Expense(
        id=expense_id,
        trip_id=trip_id,
        scope=payload.scope,
        owner_id=owner_id,
        funding_source=funding_source,
        title=payload.title.strip(),
        description=payload.description,
        category=payload.category,
        total_amount_paise=payload.total_amount_paise,
        expense_date=payload.expense_date,
        split_method=effective_split_method,
        is_refund=False,
        status="posted",
        version=1,
        idempotency_key=payload.idempotency_key,
        created_by=user.id,
        updated_by=user.id,
    )
    for uid, amt in payer_pairs:
        exp.payers.append(ExpensePayer(user_id=uid, amount_paise=amt))
    for s in computed_shares:
        exp.shares.append(
            ExpenseShare(user_id=s.user_id, share_paise=s.share_paise, percentage_bps=s.percentage_bps)
        )
    db.add(exp)
    db.flush()

    if payload.scope == "shared" and payload.advance_allocations:
        allocs = build_advance_allocations(
            db,
            trip_id=trip_id,
            expense_id=exp.id,
            alloc_inputs=payload.advance_allocations,
            actor_id=user.id,
        )
        for aa in allocs:
            db.add(aa)
        exp.funding_source = derive_funding_source(bool(payer_pairs), allocs)
        db.flush()

    record_audit(
        db,
        trip_id=trip_id,
        entity_type="personal_expense" if exp.scope == "personal" else "expense",
        entity_id=exp.id,
        action="created",
        actor_id=user.id,
        new_value=expense_snapshot(exp),
    )
    db.commit()
    db.expire(exp, ["advance_allocations"])
    return expense_to_out(db, _load_expense(db, trip_id, exp.id))


@router.put("/{expense_id}", response_model=ExpenseOut)
def update_expense(
    trip_id: str,
    expense_id: str,
    payload: ExpenseUpdateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ExpenseOut:
    membership = require_trip_member(db, trip_id, user.id)
    exp = _load_expense(db, trip_id, expense_id, lock=True)

    if exp.scope == "personal":
        if exp.owner_id != user.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only the owner can edit a personal expense.",
            )
    elif exp.created_by != user.id and membership.role != "organizer":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the creator or trip organizer can edit this expense.",
        )

    # Preserve edit-vs-delete/void conflicts instead of silently overwriting.
    if exp.status == "voided":
        record_audit(
            db,
            trip_id=trip_id,
            entity_type="sync_conflict",
            entity_id=exp.id,
            action="edit_on_voided",
            actor_id=user.id,
            reason=payload.reason or "Attempted edit on voided expense",
            previous_value=expense_snapshot(exp),
            new_value=payload.model_dump(mode="json"),
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "EDIT_ON_VOIDED",
                "message": "Expense was voided; conflict logged and not silently recreated.",
                "server_record": expense_snapshot(exp),
            },
        )

    if exp.version != payload.expected_version:
        record_audit(
            db,
            trip_id=trip_id,
            entity_type="sync_conflict",
            entity_id=exp.id,
            action="version_mismatch",
            actor_id=user.id,
            reason=payload.reason or f"Expected v{payload.expected_version}, found v{exp.version}",
            previous_value=expense_snapshot(exp),
            new_value=payload.model_dump(mode="json"),
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "VERSION_CONFLICT",
                "message": f"Expense was updated elsewhere (server v{exp.version}, expected v{payload.expected_version}).",
                "server_record": expense_snapshot(exp),
            },
        )

    if exp.scope == "personal":
        payer_pairs = [(exp.owner_id or user.id, payload.total_amount_paise)]
        _, computed_shares = compute_shares_or_400(
            total_amount_paise=payload.total_amount_paise,
            split_method="equal",
            payers=[ExpensePayerInput(user_id=exp.owner_id or user.id, amount_paise=payload.total_amount_paise)],
            participant_ids=[exp.owner_id or user.id],
            shares=[],
        )
        effective_split_method = "exact"
    else:
        alloc_total = sum(a.amount_paise for a in exp.advance_allocations)
        payer_pairs, computed_shares = compute_shares_or_400(
            total_amount_paise=payload.total_amount_paise,
            split_method=payload.split_method,
            payers=payload.payers,
            participant_ids=payload.participant_ids,
            shares=payload.shares,
            allocated_advance_paise=alloc_total,
        )
        involved_ids = {uid for uid, _ in payer_pairs} | {s.user_id for s in computed_shares}
        assert_trip_participants(db, trip_id, involved_ids, active_only=False)
        effective_split_method = payload.split_method

    assert_within_budget(
        db,
        trip_id=trip_id,
        scope=exp.scope,
        owner_id=exp.owner_id,
        new_amount_paise=payload.total_amount_paise,
        exclude_expense_id=exp.id,
    )

    prev = expense_snapshot(exp)
    exp.title = payload.title.strip()
    exp.description = payload.description
    exp.category = payload.category
    exp.total_amount_paise = payload.total_amount_paise
    exp.expense_date = payload.expense_date
    exp.split_method = effective_split_method
    exp.version += 1
    exp.updated_by = user.id

    db.query(ExpensePayer).filter(ExpensePayer.expense_id == exp.id).delete()
    db.query(ExpenseShare).filter(ExpenseShare.expense_id == exp.id).delete()
    db.flush()
    for uid, amt in payer_pairs:
        db.add(ExpensePayer(expense_id=exp.id, user_id=uid, amount_paise=amt))
    for s in computed_shares:
        db.add(
            ExpenseShare(
                expense_id=exp.id,
                user_id=s.user_id,
                share_paise=s.share_paise,
                percentage_bps=s.percentage_bps,
            )
        )
    db.flush()
    db.refresh(exp)
    record_audit(
        db,
        trip_id=trip_id,
        entity_type="personal_expense" if exp.scope == "personal" else "expense",
        entity_id=exp.id,
        action="updated",
        actor_id=user.id,
        reason=payload.reason,
        previous_value=prev,
        new_value=expense_snapshot(exp),
    )
    db.commit()
    db.expire(exp, ["advance_allocations"])
    return expense_to_out(db, _load_expense(db, trip_id, exp.id))


@router.post("/{expense_id}/convert-scope", response_model=ExpenseOut)
def convert_expense_scope(
    trip_id: str,
    expense_id: str,
    payload: ExpenseConvertScopeRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ExpenseOut:
    membership = require_trip_member(db, trip_id, user.id)
    exp = _load_expense(db, trip_id, expense_id)

    if exp.status != "posted" or exp.is_refund:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only posted non-refund expenses can change scope.",
        )
    if exp.scope == "personal":
        if exp.owner_id != user.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only the owner can convert a personal expense to shared.",
            )
    elif exp.created_by != user.id and membership.role != "organizer":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the creator or organizer can convert a shared expense to personal.",
        )

    if exp.version != payload.expected_version:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Version conflict (server v{exp.version}, expected v{payload.expected_version}).",
        )
    if exp.scope == payload.target_scope:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Expense is already {payload.target_scope}.",
        )

    prev = expense_snapshot(exp)
    if payload.target_scope == "personal":
        if exp.advance_allocations:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot convert an expense funded by trip advances to personal.",
            )
        has_refunds = db.query(Expense).filter(
            Expense.refund_of_expense_id == exp.id, Expense.status == "posted"
        ).first()
        if has_refunds:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot convert an expense that already has refunds to personal.",
            )
        target_owner = payload.owner_id or exp.owner_id or user.id
        if target_owner != user.id and membership.role != "organizer":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Cannot assign a personal expense to another member.",
            )
        assert_trip_participants(db, trip_id, {target_owner}, active_only=False)
        assert_within_budget(
            db,
            trip_id=trip_id,
            scope="personal",
            owner_id=target_owner,
            new_amount_paise=exp.total_amount_paise,
            exclude_expense_id=exp.id,
        )
        exp.scope = "personal"
        exp.owner_id = target_owner
        exp.funding_source = "direct"
        exp.split_method = "exact"
        payer_pairs = [(target_owner, exp.total_amount_paise)]
        _, computed_shares = compute_shares_or_400(
            total_amount_paise=exp.total_amount_paise,
            split_method="equal",
            payers=[ExpensePayerInput(user_id=target_owner, amount_paise=exp.total_amount_paise)],
            participant_ids=[target_owner],
            shares=[],
        )
    else:
        assert_within_budget(
            db,
            trip_id=trip_id,
            scope="shared",
            owner_id=None,
            new_amount_paise=exp.total_amount_paise,
            exclude_expense_id=exp.id,
        )
        default_payers = payload.payers or [
            ExpensePayerInput(user_id=exp.owner_id or user.id, amount_paise=exp.total_amount_paise)
        ]
        payer_pairs, computed_shares = compute_shares_or_400(
            total_amount_paise=exp.total_amount_paise,
            split_method=payload.split_method,
            payers=default_payers,
            participant_ids=payload.participant_ids,
            shares=payload.shares,
        )
        involved_ids = {uid for uid, _ in payer_pairs} | {s.user_id for s in computed_shares}
        assert_trip_participants(db, trip_id, involved_ids, active_only=True)
        exp.scope = "shared"
        exp.split_method = payload.split_method

    db.query(ExpensePayer).filter(ExpensePayer.expense_id == exp.id).delete()
    db.query(ExpenseShare).filter(ExpenseShare.expense_id == exp.id).delete()
    db.flush()
    for uid, amt in payer_pairs:
        db.add(ExpensePayer(expense_id=exp.id, user_id=uid, amount_paise=amt))
    for s in computed_shares:
        db.add(
            ExpenseShare(
                expense_id=exp.id,
                user_id=s.user_id,
                share_paise=s.share_paise,
                percentage_bps=s.percentage_bps,
            )
        )
    exp.version += 1
    exp.updated_by = user.id
    db.flush()
    db.refresh(exp)
    record_audit(
        db,
        trip_id=trip_id,
        entity_type="expense",
        entity_id=exp.id,
        action="scope_converted",
        actor_id=user.id,
        reason=payload.reason,
        previous_value=prev,
        new_value=expense_snapshot(exp),
    )
    db.commit()
    db.expire(exp, ["advance_allocations"])
    return expense_to_out(db, _load_expense(db, trip_id, exp.id))


@router.post("/{expense_id}/reconcile", response_model=ExpenseOut)
def reconcile_expense_advances(
    trip_id: str,
    expense_id: str,
    payload: ReconcileExpenseRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ExpenseOut:
    membership = require_trip_member(db, trip_id, user.id)
    exp = _load_expense(db, trip_id, expense_id)
    if exp.scope != "shared" or exp.status != "posted" or exp.is_refund:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only posted shared non-refund expenses can reconcile trip advances.",
        )
    if exp.created_by != user.id and membership.role != "organizer":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the creator or organizer can reconcile advances for this expense.",
        )

    current_direct = sum(p.amount_paise for p in exp.payers)
    current_alloc = sum(a.amount_paise for a in exp.advance_allocations)
    new_alloc_total = sum(a.amount_paise for a in payload.allocations)
    if current_direct + current_alloc + new_alloc_total > exp.total_amount_paise:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Expense is already fully funded; duplicate or over-reconciliation rejected.",
        )

    prev = expense_snapshot(exp)
    created = build_advance_allocations(
        db,
        trip_id=trip_id,
        expense_id=exp.id,
        alloc_inputs=payload.allocations,
        actor_id=user.id,
    )
    for aa in created:
        db.add(aa)
    db.flush()
    db.refresh(exp)
    exp.funding_source = derive_funding_source(bool(exp.payers), exp.advance_allocations)
    exp.version += 1
    exp.updated_by = user.id
    record_audit(
        db,
        trip_id=trip_id,
        entity_type="expense",
        entity_id=exp.id,
        action="advances_reconciled",
        actor_id=user.id,
        previous_value=prev,
        new_value=expense_snapshot(exp),
    )
    db.commit()
    db.expire(exp, ["advance_allocations"])
    return expense_to_out(db, _load_expense(db, trip_id, exp.id))


@router.post("/{expense_id}/void", response_model=ExpenseOut)
def void_expense(
    trip_id: str,
    expense_id: str,
    payload: ExpenseVoidRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ExpenseOut:
    require_trip_organizer(db, trip_id, user.id)
    exp = _load_expense(db, trip_id, expense_id, lock=True)
    if exp.scope == "personal" and exp.owner_id != user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cannot void another member's personal expense.")
    if exp.status == "voided":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Expense is already voided.")
    if exp.version != payload.expected_version:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Version conflict (server v{exp.version}, expected v{payload.expected_version}).",
        )
    prev = expense_snapshot(exp)

    # Transactionally reverse any active advance allocations so reconciled balances never stay stuck.
    reversed_allocations: list[dict] = []
    for aa in list(exp.advance_allocations):
        if aa.source_type == "common_fund" and aa.fund_transaction_id:
            ft = for_update(
                db,
                db.query(FundTransaction).filter(
                    FundTransaction.id == aa.fund_transaction_id,
                    FundTransaction.trip_id == trip_id,
                ),
            ).first()
            if ft:
                ft.reconciled_paise = max(0, ft.reconciled_paise - aa.amount_paise)
                ft.reconciliation_status = _recon_status(
                    ft.amount_paise, ft.reconciled_paise, ft.refunded_paise
                )
        elif aa.source_type == "direct_provider" and aa.contribution_id:
            ctr = for_update(
                db,
                db.query(Contribution).filter(
                    Contribution.id == aa.contribution_id,
                    Contribution.trip_id == trip_id,
                ),
            ).first()
            if ctr:
                ctr.reconciled_paise = max(0, ctr.reconciled_paise - aa.amount_paise)
                ctr.reconciliation_status = _recon_status(
                    ctr.amount_paise, ctr.reconciled_paise, ctr.refunded_paise
                )
        reversed_allocations.append(
            {
                "id": aa.id,
                "source_type": aa.source_type,
                "fund_transaction_id": aa.fund_transaction_id,
                "contribution_id": aa.contribution_id,
                "amount_paise": aa.amount_paise,
            }
        )
        db.delete(aa)

    if reversed_allocations:
        db.flush()
        exp.funding_source = "direct"

    exp.status = "voided"
    exp.version += 1
    exp.updated_by = user.id
    new_snap = expense_snapshot(exp)
    if reversed_allocations:
        new_snap["reversed_allocations"] = reversed_allocations
    record_audit(
        db,
        trip_id=trip_id,
        entity_type="personal_expense" if exp.scope == "personal" else "expense",
        entity_id=exp.id,
        action="voided",
        actor_id=user.id,
        reason=payload.reason,
        previous_value=prev,
        new_value=new_snap,
    )
    db.commit()
    db.expire(exp, ["advance_allocations"])
    return expense_to_out(db, _load_expense(db, trip_id, exp.id))


@router.post("/{expense_id}/refund", response_model=ExpenseOut, status_code=status.HTTP_201_CREATED)
def refund_expense(
    trip_id: str,
    expense_id: str,
    payload: ExpenseRefundRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ExpenseOut:
    require_trip_member(db, trip_id, user.id)
    original = _load_expense(db, trip_id, expense_id, lock=True)
    if original.scope == "personal" and original.owner_id != user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cannot refund another member's personal expense.")
    if original.is_refund or original.status == "voided":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only posted non-refund expenses can be refunded.",
        )
    if payload.idempotency_key:
        existing = (
            db.query(Expense)
            .options(joinedload(Expense.payers), joinedload(Expense.shares), joinedload(Expense.advance_allocations))
            .filter(Expense.idempotency_key == payload.idempotency_key)
            .first()
        )
        if existing:
            return expense_to_out(db, existing)

    existing_refunded = sum(
        r.total_amount_paise
        for r in db.query(Expense)
        .filter(Expense.refund_of_expense_id == original.id, Expense.status == "posted")
        .all()
    )
    if existing_refunded + payload.total_amount_paise > original.total_amount_paise:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Refund total exceeds the original expense amount.",
        )

    payer_pairs, computed_shares = compute_shares_or_400(
        total_amount_paise=payload.total_amount_paise,
        split_method=payload.split_method,
        payers=payload.payers,
        participant_ids=payload.participant_ids,
        shares=payload.shares,
    )
    involved_ids = {uid for uid, _ in payer_pairs} | {s.user_id for s in computed_shares}
    assert_trip_participants(db, trip_id, involved_ids, active_only=False)

    refund = Expense(
        id=payload.id or new_uuid(),
        trip_id=trip_id,
        scope=original.scope,
        owner_id=original.owner_id,
        funding_source="direct",
        title=(payload.title or f"Refund: {original.title}").strip(),
        description=payload.reason,
        category=original.category,
        total_amount_paise=payload.total_amount_paise,
        expense_date=payload.expense_date,
        split_method=payload.split_method,
        is_refund=True,
        refund_of_expense_id=original.id,
        status="posted",
        version=1,
        idempotency_key=payload.idempotency_key,
        created_by=user.id,
        updated_by=user.id,
    )
    for uid, amt in payer_pairs:
        refund.payers.append(ExpensePayer(user_id=uid, amount_paise=amt))
    for s in computed_shares:
        refund.shares.append(
            ExpenseShare(user_id=s.user_id, share_paise=s.share_paise, percentage_bps=s.percentage_bps)
        )
    db.add(refund)
    db.flush()
    record_audit(
        db,
        trip_id=trip_id,
        entity_type="personal_expense" if original.scope == "personal" else "expense",
        entity_id=refund.id,
        action="refund_created",
        actor_id=user.id,
        reason=payload.reason,
        new_value={**expense_snapshot(refund), "refund_of_expense_id": original.id},
    )
    db.commit()
    return expense_to_out(db, _load_expense(db, trip_id, refund.id))
