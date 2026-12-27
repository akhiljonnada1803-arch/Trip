import json
from collections import defaultdict

from fastapi import HTTPException, status
from sqlalchemy.orm import Session, joinedload

from app.db import for_update
from app.finance import (
    FinanceError,
    LedgerExpense,
    LedgerSettlement,
    ShareResult,
    allocate_pro_rata_largest_remainder,
    calculate_balances,
    split_equal,
    split_exact,
    split_percentage,
    suggest_settlements,
    validate_payers,
)
from app.models import (
    AdvanceAllocation,
    AuditLog,
    Contribution,
    Expense,
    FundTransaction,
    Settlement,
    Trip,
    TripFund,
    TripMember,
    User,
)
from app.schemas import (
    AdvanceAllocationInput,
    AdvanceAllocationOut,
    AuditLogOut,
    BalancesResponse,
    ContributionOut,
    ExpenseOut,
    ExpensePayerInput,
    ExpensePayerOut,
    ExpenseShareInput,
    ExpenseShareOut,
    FundTransactionOut,
    MemberBalanceOut,
    SettlementOut,
    SuggestedSettlementOut,
    TripFundMemberSummaryOut,
    TripFundOverviewOut,
    TripOut,
)


def user_name_map(db: Session, user_ids: set[str]) -> dict[str, str]:
    if not user_ids:
        return {}
    rows = db.query(User.id, User.full_name).filter(User.id.in_(user_ids)).all()
    return {uid: name for uid, name in rows}


def assert_trip_participants(db: Session, trip_id: str, user_ids: set[str], *, active_only: bool = False) -> None:
    if not user_ids:
        return
    q = db.query(TripMember.user_id).filter(
        TripMember.trip_id == trip_id,
        TripMember.user_id.in_(user_ids),
    )
    if active_only:
        q = q.filter(TripMember.status == "active")
    found = {row[0] for row in q.all()}
    missing = user_ids - found
    if missing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Users are not eligible trip participants: {', '.join(sorted(missing))}",
        )


def compute_shares_or_400(
    *,
    total_amount_paise: int,
    split_method: str,
    payers: list[ExpensePayerInput],
    participant_ids: list[str],
    shares: list[ExpenseShareInput],
    allocated_advance_paise: int = 0,
) -> tuple[list[tuple[str, int]], list[ShareResult]]:
    payer_pairs = [(p.user_id, p.amount_paise) for p in payers]
    try:
        validate_payers(total_amount_paise, payer_pairs, allocated_advance_paise=allocated_advance_paise)
        if split_method == "equal":
            ids = participant_ids or [s.user_id for s in shares]
            computed = split_equal(total_amount_paise, ids)
        elif split_method == "exact":
            if any(s.share_paise is None for s in shares):
                raise FinanceError("Each exact share must include share_paise.")
            computed = split_exact(
                total_amount_paise, [(s.user_id, s.share_paise or 0) for s in shares]
            )
        elif split_method == "percentage":
            if any(s.percentage_bps is None for s in shares):
                raise FinanceError("Each percentage share must include percentage_bps (10000 = 100%).")
            computed = split_percentage(
                total_amount_paise, [(s.user_id, s.percentage_bps or 0) for s in shares]
            )
        else:
            raise FinanceError(f"Unsupported split method: {split_method}")
    except FinanceError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return payer_pairs, computed


def _recon_status(amount_paise: int, reconciled_paise: int, refunded_paise: int) -> str:
    if amount_paise > 0 and refunded_paise >= amount_paise:
        return "refunded"
    if reconciled_paise == 0:
        return "unreconciled"
    if reconciled_paise + refunded_paise >= amount_paise:
        return "reconciled"
    return "partially_reconciled"


def compute_fund_member_pools(db: Session, trip_id: str) -> tuple[dict[str, int], dict[str, int], dict[str, int]]:
    """Return (contributed_by_member, applied_by_member, unspent_by_member) in integer paise."""
    contributed: dict[str, int] = defaultdict(int)
    applied: dict[str, int] = defaultdict(int)

    for tx in db.query(FundTransaction).filter(
        FundTransaction.trip_id == trip_id, FundTransaction.tx_type == "contribution"
    ).all():
        if tx.member_id:
            contributed[tx.member_id] += tx.amount_paise

    allocs = (
        db.query(AdvanceAllocation)
        .join(Expense, AdvanceAllocation.expense_id == Expense.id)
        .filter(
            AdvanceAllocation.trip_id == trip_id,
            AdvanceAllocation.source_type == "common_fund",
            Expense.status == "posted",
        )
        .all()
    )
    for aa in allocs:
        if aa.member_credit_breakdown_json:
            breakdown = json.loads(aa.member_credit_breakdown_json)
            for uid, amt in breakdown.items():
                applied[uid] += int(amt)

    all_ids = set(contributed.keys()) | set(applied.keys())
    unspent = {uid: max(0, contributed[uid] - applied[uid]) for uid in all_ids}
    return dict(contributed), dict(applied), unspent


def build_advance_allocations(
    db: Session,
    *,
    trip_id: str,
    expense_id: str,
    alloc_inputs: list[AdvanceAllocationInput],
    actor_id: str,
) -> list[AdvanceAllocation]:
    """Validate and construct AdvanceAllocation rows (updates source reconciled counters in session)."""
    if not alloc_inputs:
        return []

    seen_fund_tx: set[str] = set()
    seen_ctr: set[str] = set()
    existing_allocs = db.query(AdvanceAllocation).filter(AdvanceAllocation.expense_id == expense_id).all()
    for ex in existing_allocs:
        if ex.fund_transaction_id:
            seen_fund_tx.add(ex.fund_transaction_id)
        if ex.contribution_id:
            seen_ctr.add(ex.contribution_id)

    _, _, unspent_pool = compute_fund_member_pools(db, trip_id)
    working_pool = dict(unspent_pool)
    created: list[AdvanceAllocation] = []

    if any(i.source_type == "common_fund" for i in alloc_inputs):
        # Serialize concurrent common-fund allocations on PostgreSQL.
        for_update(db, db.query(TripFund).filter(TripFund.trip_id == trip_id)).first()
        _, _, unspent_pool = compute_fund_member_pools(db, trip_id)
        working_pool = dict(unspent_pool)

    for inp in alloc_inputs:
        if inp.idempotency_key:
            dup = db.query(AdvanceAllocation).filter(
                AdvanceAllocation.idempotency_key == inp.idempotency_key
            ).first()
            if dup:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Duplicate advance allocation (idempotency key already reconciled).",
                )

        if inp.source_type == "common_fund":
            if not inp.fund_transaction_id or inp.contribution_id:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="common_fund allocation requires fund_transaction_id only.",
                )
            if inp.fund_transaction_id in seen_fund_tx:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="This fund transaction is already reconciled with this expense.",
                )
            ft = (
                for_update(
                    db,
                    db.query(FundTransaction).filter(
                        FundTransaction.id == inp.fund_transaction_id,
                        FundTransaction.trip_id == trip_id,
                    ),
                ).first()
            )
            if not ft or ft.tx_type != "provider_payment":
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Common fund provider payment not found.",
                )
            available = ft.amount_paise - ft.reconciled_paise - ft.refunded_paise
            if inp.amount_paise > available:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Cannot allocate {inp.amount_paise} paise; only {available} paise unreconciled.",
                )
            try:
                breakdown = allocate_pro_rata_largest_remainder(inp.amount_paise, working_pool)
            except FinanceError as exc:
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
            for uid, amt in breakdown.items():
                working_pool[uid] = working_pool.get(uid, 0) - amt

            ft.reconciled_paise += inp.amount_paise
            ft.reconciliation_status = _recon_status(ft.amount_paise, ft.reconciled_paise, ft.refunded_paise)
            seen_fund_tx.add(ft.id)
            created.append(
                AdvanceAllocation(
                    trip_id=trip_id,
                    expense_id=expense_id,
                    source_type="common_fund",
                    fund_transaction_id=ft.id,
                    amount_paise=inp.amount_paise,
                    member_credit_breakdown_json=json.dumps(breakdown, sort_keys=True),
                    idempotency_key=inp.idempotency_key,
                    created_by=actor_id,
                )
            )
        else:
            if not inp.contribution_id or inp.fund_transaction_id:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="direct_provider allocation requires contribution_id only.",
                )
            if inp.contribution_id in seen_ctr:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="This direct provider advance is already reconciled with this expense.",
                )
            ctr = (
                for_update(
                    db,
                    db.query(Contribution).filter(
                        Contribution.id == inp.contribution_id, Contribution.trip_id == trip_id
                    ),
                ).first()
            )
            if not ctr or ctr.advance_type != "direct_provider":
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Direct provider advance not found.",
                )
            available = ctr.amount_paise - ctr.reconciled_paise - ctr.refunded_paise
            if inp.amount_paise > available:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Cannot allocate {inp.amount_paise} paise; only {available} paise unreconciled.",
                )
            ctr.reconciled_paise += inp.amount_paise
            ctr.reconciliation_status = _recon_status(ctr.amount_paise, ctr.reconciled_paise, ctr.refunded_paise)
            seen_ctr.add(ctr.id)
            created.append(
                AdvanceAllocation(
                    trip_id=trip_id,
                    expense_id=expense_id,
                    source_type="direct_provider",
                    contribution_id=ctr.id,
                    amount_paise=inp.amount_paise,
                    member_credit_breakdown_json=json.dumps({ctr.contributor_id: inp.amount_paise}),
                    idempotency_key=inp.idempotency_key,
                    created_by=actor_id,
                )
            )
    return created


def derive_funding_source(has_direct_payers: bool, allocs: list[AdvanceAllocation]) -> str:
    if not allocs:
        return "direct"
    has_common_fund = any(a.source_type == "common_fund" for a in allocs)
    if has_common_fund and not has_direct_payers and all(a.source_type == "common_fund" for a in allocs):
        return "common_fund"
    if has_common_fund or any(a.source_type == "direct_provider" for a in allocs):
        return "mixed"
    return "direct"


def expense_snapshot(exp: Expense) -> dict:
    return {
        "id": exp.id,
        "scope": exp.scope,
        "owner_id": exp.owner_id,
        "funding_source": exp.funding_source,
        "title": exp.title,
        "description": exp.description,
        "category": exp.category,
        "total_amount_paise": exp.total_amount_paise,
        "expense_date": str(exp.expense_date),
        "split_method": exp.split_method,
        "is_refund": exp.is_refund,
        "status": exp.status,
        "version": exp.version,
        "payers": sorted(
            [{"user_id": p.user_id, "amount_paise": p.amount_paise} for p in exp.payers],
            key=lambda x: x["user_id"],
        ),
        "shares": sorted(
            [
                {
                    "user_id": s.user_id,
                    "share_paise": s.share_paise,
                    "percentage_bps": s.percentage_bps,
                }
                for s in exp.shares
            ],
            key=lambda x: x["user_id"],
        ),
        "advance_allocations": [
            {
                "id": a.id,
                "source_type": a.source_type,
                "fund_transaction_id": a.fund_transaction_id,
                "contribution_id": a.contribution_id,
                "amount_paise": a.amount_paise,
            }
            for a in exp.advance_allocations
        ],
    }


def expense_to_out(db: Session, exp: Expense) -> ExpenseOut:
    uids = {p.user_id for p in exp.payers} | {s.user_id for s in exp.shares}
    names = user_name_map(db, uids)
    return ExpenseOut(
        id=exp.id,
        trip_id=exp.trip_id,
        scope=exp.scope,
        owner_id=exp.owner_id,
        funding_source=exp.funding_source,
        title=exp.title,
        description=exp.description,
        category=exp.category,
        total_amount_paise=exp.total_amount_paise,
        expense_date=exp.expense_date,
        split_method=exp.split_method,
        is_refund=exp.is_refund,
        refund_of_expense_id=exp.refund_of_expense_id,
        status=exp.status,
        version=exp.version,
        payers=[
            ExpensePayerOut(
                user_id=p.user_id, full_name=names.get(p.user_id, "Unknown"), amount_paise=p.amount_paise
            )
            for p in sorted(exp.payers, key=lambda x: x.user_id)
        ],
        shares=[
            ExpenseShareOut(
                user_id=s.user_id,
                full_name=names.get(s.user_id, "Unknown"),
                share_paise=s.share_paise,
                percentage_bps=s.percentage_bps,
            )
            for s in sorted(exp.shares, key=lambda x: x.user_id)
        ],
        advance_allocations=[
            AdvanceAllocationOut(
                id=a.id,
                expense_id=a.expense_id,
                source_type=a.source_type,
                fund_transaction_id=a.fund_transaction_id,
                contribution_id=a.contribution_id,
                amount_paise=a.amount_paise,
                member_credit_breakdown=json.loads(a.member_credit_breakdown_json)
                if a.member_credit_breakdown_json
                else {},
                created_at=a.created_at,
            )
            for a in exp.advance_allocations
        ],
        created_by=exp.created_by,
        updated_by=exp.updated_by,
        created_at=exp.created_at,
        updated_at=exp.updated_at,
    )


def contribution_to_out(c: Contribution, names: dict[str, str]) -> ContributionOut:
    return ContributionOut(
        id=c.id,
        trip_id=c.trip_id,
        commitment_id=c.commitment_id,
        contributor_id=c.contributor_id,
        contributor_name=names.get(c.contributor_id, "Unknown"),
        receiver_id=c.receiver_id,
        amount_paise=c.amount_paise,
        advance_type=c.advance_type,
        provider_name=c.provider_name,
        reconciled_paise=c.reconciled_paise,
        refunded_paise=c.refunded_paise,
        reconciliation_status=c.reconciliation_status,
        contribution_date=c.contribution_date,
        payment_reference=c.payment_reference,
        status=c.status,
        created_by=c.created_by,
        created_at=c.created_at,
    )


def fund_tx_to_out(tx: FundTransaction, names: dict[str, str]) -> FundTransactionOut:
    unreconciled = (
        max(0, tx.amount_paise - tx.reconciled_paise - tx.refunded_paise)
        if tx.tx_type == "provider_payment"
        else 0
    )
    return FundTransactionOut(
        id=tx.id,
        fund_id=tx.fund_id,
        trip_id=tx.trip_id,
        tx_type=tx.tx_type,
        member_id=tx.member_id,
        member_name=names.get(tx.member_id, "Unknown") if tx.member_id else None,
        amount_paise=tx.amount_paise,
        reconciled_paise=tx.reconciled_paise,
        refunded_paise=tx.refunded_paise,
        unreconciled_paise=unreconciled,
        reconciliation_status=tx.reconciliation_status,
        provider_name=tx.provider_name,
        related_tx_id=tx.related_tx_id,
        tx_date=tx.tx_date,
        payment_reference=tx.payment_reference,
        note=tx.note,
        created_by=tx.created_by,
        created_at=tx.created_at,
    )


def build_fund_overview(db: Session, fund: TripFund) -> TripFundOverviewOut:
    txs = (
        db.query(FundTransaction)
        .filter(FundTransaction.fund_id == fund.id)
        .order_by(FundTransaction.tx_date.desc(), FundTransaction.created_at.desc())
        .all()
    )
    contributed, applied, unspent = compute_fund_member_pools(db, fund.trip_id)
    uids = {tx.member_id for tx in txs if tx.member_id} | set(contributed.keys()) | set(applied.keys())
    names = user_name_map(db, uids)

    total_contrib = sum(t.amount_paise for t in txs if t.tx_type == "contribution")
    total_pay = sum(t.amount_paise for t in txs if t.tx_type == "provider_payment")
    total_refund = sum(t.amount_paise for t in txs if t.tx_type == "refund")
    total_unrec = sum(
        max(0, t.amount_paise - t.reconciled_paise - t.refunded_paise)
        for t in txs
        if t.tx_type == "provider_payment"
    )
    return TripFundOverviewOut(
        id=fund.id,
        trip_id=fund.trip_id,
        name=fund.name,
        currency=fund.currency,
        manager_id=fund.manager_id,
        status=fund.status,
        total_contributions_paise=total_contrib,
        total_provider_payments_paise=total_pay,
        total_refunds_paise=total_refund,
        current_balance_paise=total_contrib - total_pay + total_refund,
        total_applied_to_expenses_paise=sum(applied.values()),
        total_unreconciled_payments_paise=total_unrec,
        member_summaries=[
            TripFundMemberSummaryOut(
                user_id=uid,
                full_name=names.get(uid, "Unknown"),
                contributed_paise=contributed.get(uid, 0),
                applied_paise=applied.get(uid, 0),
                unspent_paise=unspent.get(uid, 0),
            )
            for uid in sorted(set(contributed.keys()) | set(applied.keys()))
        ],
        transactions=[fund_tx_to_out(t, names) for t in txs],
    )


def settlement_to_out(st: Settlement, names: dict[str, str]) -> SettlementOut:
    return SettlementOut(
        id=st.id,
        trip_id=st.trip_id,
        from_user_id=st.from_user_id,
        from_user_name=names.get(st.from_user_id, "Unknown"),
        to_user_id=st.to_user_id,
        to_user_name=names.get(st.to_user_id, "Unknown"),
        amount_paise=st.amount_paise,
        payment_reference=st.payment_reference,
        note=st.note,
        status=st.status,
        recorded_by=st.recorded_by,
        created_at=st.created_at,
        updated_at=st.updated_at,
    )


def trip_to_out(
    db: Session,
    trip: Trip,
    role: str | None = None,
    my_personal_budget_paise: int | None = None,
) -> TripOut:
    member_count = (
        db.query(TripMember)
        .filter(TripMember.trip_id == trip.id, TripMember.status == "active")
        .count()
    )
    return TripOut(
        id=trip.id,
        name=trip.name,
        destination=trip.destination,
        description=trip.description,
        start_date=trip.start_date,
        end_date=trip.end_date,
        organizer_id=trip.organizer_id,
        currency=trip.currency,
        budget_paise=trip.budget_paise,
        my_personal_budget_paise=my_personal_budget_paise,
        status=trip.status,
        version=trip.version,
        member_count=member_count,
        role=role,
        created_at=trip.created_at,
        updated_at=trip.updated_at,
    )


def _fmt_paise(paise: int) -> str:
    sign = "-" if paise < 0 else ""
    abs_p = abs(paise)
    return f"{sign}₹{abs_p // 100}.{abs_p % 100:02d}"


def assert_within_budget(
    db: Session,
    *,
    trip_id: str,
    scope: str,
    owner_id: str | None,
    new_amount_paise: int,
    exclude_expense_id: str | None = None,
) -> None:
    """Enforce optional budget caps in integer paise.

    Canonical budget semantics:
    - trips.budget_paise = group shared budget (caps SUM of posted shared expenses).
    - trip_members.personal_budget_paise = individual member's personal budget
      (caps SUM of posted personal expenses owned by that member).
    """
    if scope == "shared":
        trip = db.get(Trip, trip_id)
        if not trip or trip.budget_paise is None:
            return
        q = db.query(Expense).filter(
            Expense.trip_id == trip_id,
            Expense.status == "posted",
            Expense.scope == "shared",
        )
        if exclude_expense_id:
            q = q.filter(Expense.id != exclude_expense_id)
        spent = sum(-e.total_amount_paise if e.is_refund else e.total_amount_paise for e in q.all())
        if spent + new_amount_paise > trip.budget_paise:
            remaining = max(0, trip.budget_paise - spent)
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Exceeds trip budget of {_fmt_paise(trip.budget_paise)} "
                f"(spent {_fmt_paise(spent)}, remaining {_fmt_paise(remaining)}).",
            )
    elif scope == "personal" and owner_id:
        member = (
            db.query(TripMember)
            .filter(TripMember.trip_id == trip_id, TripMember.user_id == owner_id)
            .first()
        )
        if not member or member.personal_budget_paise is None:
            return
        q = db.query(Expense).filter(
            Expense.trip_id == trip_id,
            Expense.status == "posted",
            Expense.scope == "personal",
            Expense.owner_id == owner_id,
        )
        if exclude_expense_id:
            q = q.filter(Expense.id != exclude_expense_id)
        spent = sum(-e.total_amount_paise if e.is_refund else e.total_amount_paise for e in q.all())
        if spent + new_amount_paise > member.personal_budget_paise:
            remaining = max(0, member.personal_budget_paise - spent)
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Exceeds your personal budget of {_fmt_paise(member.personal_budget_paise)} "
                f"(spent {_fmt_paise(spent)}, remaining {_fmt_paise(remaining)}).",
            )


def compute_trip_balances(db: Session, trip: Trip) -> BalancesResponse:
    members = db.query(TripMember).filter(TripMember.trip_id == trip.id).all()
    member_status = {m.user_id: m.status for m in members}
    # Only posted SHARED expenses enter group settlement balances (personal expenses always offset to 0
    # and never create liabilities for other members).
    expenses = (
        db.query(Expense)
        .options(
            joinedload(Expense.payers),
            joinedload(Expense.shares),
            joinedload(Expense.advance_allocations),
        )
        .filter(
            Expense.trip_id == trip.id,
            Expense.status == "posted",
            Expense.scope == "shared",
        )
        .all()
    )
    settlements = db.query(Settlement).filter(Settlement.trip_id == trip.id).all()

    ledger_expenses: list[LedgerExpense] = []
    for e in expenses:
        payers = [(p.user_id, p.amount_paise) for p in e.payers]
        applied_credits: list[tuple[str, int]] = []
        for aa in e.advance_allocations:
            breakdown = json.loads(aa.member_credit_breakdown_json) if aa.member_credit_breakdown_json else {}
            if aa.source_type == "direct_provider":
                # Direct provider advance credited ONCE to contributor when reconciled.
                for uid, amt in breakdown.items():
                    payers.append((uid, int(amt)))
            else:
                for uid, amt in breakdown.items():
                    applied_credits.append((uid, int(amt)))
        ledger_expenses.append(
            LedgerExpense(
                payers=payers,
                shares=[(s.user_id, s.share_paise) for s in e.shares],
                applied_fund_credits=applied_credits,
                is_refund=e.is_refund,
            )
        )

    ledger_settlements = [
        LedgerSettlement(
            from_user_id=st.from_user_id,
            to_user_id=st.to_user_id,
            amount_paise=st.amount_paise,
            status=st.status,
        )
        for st in settlements
    ]

    raw_balances = calculate_balances(member_status.keys(), ledger_expenses, ledger_settlements)
    suggestions = suggest_settlements(raw_balances)
    names = user_name_map(db, {b.user_id for b in raw_balances})

    return BalancesResponse(
        trip_id=trip.id,
        currency=trip.currency,
        balances=[
            MemberBalanceOut(
                user_id=b.user_id,
                full_name=names.get(b.user_id, "Unknown"),
                member_status=member_status.get(b.user_id, "removed"),
                paid_paise=b.paid_paise,
                share_paise=b.share_paise,
                applied_fund_contributions_paise=b.applied_fund_contributions_paise,
                repayments_received_paise=b.repayments_received_paise,
                repayments_sent_paise=b.repayments_sent_paise,
                net_balance_paise=b.net_balance_paise,
            )
            for b in raw_balances
        ],
        suggested_settlements=[
            SuggestedSettlementOut(
                from_user_id=s.from_user_id,
                from_user_name=names.get(s.from_user_id, "Unknown"),
                to_user_id=s.to_user_id,
                to_user_name=names.get(s.to_user_id, "Unknown"),
                amount_paise=s.amount_paise,
            )
            for s in suggestions
        ],
        total_net_paise=sum(b.net_balance_paise for b in raw_balances),
    )


def audit_logs_to_out(db: Session, logs: list[AuditLog]) -> list[AuditLogOut]:
    names = user_name_map(db, {l.actor_id for l in logs})
    return [
        AuditLogOut(
            id=l.id,
            trip_id=l.trip_id,
            entity_type=l.entity_type,
            entity_id=l.entity_id,
            action=l.action,
            actor_id=l.actor_id,
            actor_name=names.get(l.actor_id, "Unknown"),
            reason=l.reason,
            previous_value=l.previous_value,
            new_value=l.new_value,
            created_at=l.created_at,
        )
        for l in logs
    ]
