"""Pure, deterministic integer-paise financial engine.

Never uses floating-point arithmetic. All amounts are integer paise and all
percentages are integer basis points (10000 bps = 100.00%).
"""

from collections import defaultdict
from dataclasses import dataclass
from typing import Iterable


class FinanceError(ValueError):
    """Raised when financial invariants are violated."""


@dataclass(frozen=True)
class ShareResult:
    user_id: str
    share_paise: int
    percentage_bps: int | None = None


@dataclass(frozen=True)
class LedgerExpense:
    payers: list[tuple[str, int]]  # direct actual payments (user_id, amount_paise)
    shares: list[tuple[str, int]]  # allocated expense shares (user_id, share_paise)
    applied_fund_credits: list[tuple[str, int]] = ()  # pro-rata common fund credits applied on reconciliation
    is_refund: bool = False


@dataclass(frozen=True)
class LedgerSettlement:
    from_user_id: str
    to_user_id: str
    amount_paise: int
    status: str  # only 'confirmed' affects net balances


@dataclass(frozen=True)
class MemberBalance:
    user_id: str
    paid_paise: int  # direct actual payments + reconciled direct provider advances (credited once)
    share_paise: int
    applied_fund_contributions_paise: int
    repayments_received_paise: int
    repayments_sent_paise: int
    net_balance_paise: int


@dataclass(frozen=True)
class SuggestedSettlement:
    from_user_id: str
    to_user_id: str
    amount_paise: int


def validate_payers(
    total_amount_paise: int,
    payers: list[tuple[str, int]],
    *,
    allocated_advance_paise: int = 0,
) -> None:
    if total_amount_paise <= 0:
        raise FinanceError("Expense total must be greater than zero.")
    if allocated_advance_paise < 0:
        raise FinanceError("Allocated advance amount cannot be negative.")
    if allocated_advance_paise > total_amount_paise:
        raise FinanceError("Allocated advances cannot exceed expense total.")
    if not payers and allocated_advance_paise < total_amount_paise:
        raise FinanceError("At least one payer or advance allocation is required.")
    seen: set[str] = set()
    funded = allocated_advance_paise
    for uid, amount in payers:
        if uid in seen:
            raise FinanceError(f"Duplicate payer: {uid}")
        if amount <= 0:
            raise FinanceError("Each payer amount must be greater than zero.")
        seen.add(uid)
        funded += amount
    if funded != total_amount_paise:
        raise FinanceError(
            f"Total funded amount ({funded} paise) must equal expense total ({total_amount_paise} paise)."
        )


def allocate_pro_rata_largest_remainder(
    total_to_allocate_paise: int, available_by_member: dict[str, int]
) -> dict[str, int]:
    """Deterministically allocate `total_to_allocate_paise` across members' unapplied fund pools.

    Uses integer largest-remainder rounding with ascending user_id tie-breaker.
    """
    if total_to_allocate_paise <= 0:
        raise FinanceError("Allocation amount must be greater than zero.")
    positive = {uid: amt for uid, amt in available_by_member.items() if amt > 0}
    pool_total = sum(positive.values())
    if pool_total < total_to_allocate_paise:
        raise FinanceError(
            f"Insufficient unapplied common fund contributions ({pool_total} paise available, "
            f"{total_to_allocate_paise} paise needed)."
        )
    floors: dict[str, int] = {}
    remainders: list[tuple[int, str]] = []
    for uid, avail in positive.items():
        numerator = total_to_allocate_paise * avail
        floor_val, rem = divmod(numerator, pool_total)
        floors[uid] = floor_val
        remainders.append((rem, uid))

    leftover = total_to_allocate_paise - sum(floors.values())
    remainders.sort(key=lambda item: (-item[0], item[1]))
    for i in range(leftover):
        uid = remainders[i][1]
        if floors[uid] < positive[uid]:
            floors[uid] += 1
    result = {uid: amt for uid, amt in sorted(floors.items()) if amt > 0}
    assert sum(result.values()) == total_to_allocate_paise
    return result


def split_equal(total_amount_paise: int, participant_ids: list[str]) -> list[ShareResult]:
    if total_amount_paise <= 0:
        raise FinanceError("Expense total must be greater than zero.")
    if not participant_ids:
        raise FinanceError("At least one participant is required.")
    if len(set(participant_ids)) != len(participant_ids):
        raise FinanceError("Duplicate participants are not allowed.")

    ordered = sorted(participant_ids)
    count = len(ordered)
    base, remainder = divmod(total_amount_paise, count)
    results = [
        ShareResult(user_id=uid, share_paise=base + (1 if idx < remainder else 0))
        for idx, uid in enumerate(ordered)
    ]
    assert sum(r.share_paise for r in results) == total_amount_paise
    return results


def split_exact(total_amount_paise: int, exact_shares: list[tuple[str, int]]) -> list[ShareResult]:
    if total_amount_paise <= 0:
        raise FinanceError("Expense total must be greater than zero.")
    if not exact_shares:
        raise FinanceError("At least one participant share is required.")
    seen: set[str] = set()
    total = 0
    for uid, amount in exact_shares:
        if uid in seen:
            raise FinanceError(f"Duplicate participant: {uid}")
        if amount < 0:
            raise FinanceError("Share amounts cannot be negative.")
        seen.add(uid)
        total += amount
    if total != total_amount_paise:
        raise FinanceError(
            f"Sum of exact shares ({total} paise) must equal expense total ({total_amount_paise} paise)."
        )
    return [ShareResult(user_id=uid, share_paise=amt) for uid, amt in sorted(exact_shares, key=lambda x: x[0])]


def split_percentage(total_amount_paise: int, percentage_bps: list[tuple[str, int]]) -> list[ShareResult]:
    """Split using integer basis points (10000 = 100.00%) and largest-remainder rounding."""
    if total_amount_paise <= 0:
        raise FinanceError("Expense total must be greater than zero.")
    if not percentage_bps:
        raise FinanceError("At least one participant percentage is required.")
    seen: set[str] = set()
    bps_sum = 0
    for uid, bps in percentage_bps:
        if uid in seen:
            raise FinanceError(f"Duplicate participant: {uid}")
        if bps < 0:
            raise FinanceError("Percentages cannot be negative.")
        seen.add(uid)
        bps_sum += bps
    if bps_sum != 10_000:
        raise FinanceError(f"Percentages must total exactly 100.00% (got {bps_sum / 100:.2f}%).")

    floors: dict[str, int] = {}
    remainders: list[tuple[int, str]] = []
    bps_map: dict[str, int] = {}
    for uid, bps in percentage_bps:
        numerator = total_amount_paise * bps
        floor_val, rem = divmod(numerator, 10_000)
        floors[uid] = floor_val
        bps_map[uid] = bps
        remainders.append((rem, uid))

    leftover = total_amount_paise - sum(floors.values())
    # Largest remainder wins; ties break deterministically by ascending participant ID.
    remainders.sort(key=lambda item: (-item[0], item[1]))
    for i in range(leftover):
        floors[remainders[i][1]] += 1

    results = [
        ShareResult(user_id=uid, share_paise=floors[uid], percentage_bps=bps_map[uid])
        for uid in sorted(floors)
    ]
    assert sum(r.share_paise for r in results) == total_amount_paise
    return results


def calculate_balances(
    member_ids: Iterable[str],
    expenses: Iterable[LedgerExpense],
    settlements: Iterable[LedgerSettlement],
) -> list[MemberBalance]:
    """Compute:
    Net = direct_actual_payments (incl. reconciled direct advances once)
          - allocated_expense_shares
          + applied_common_fund_contributions
          + confirmed_repayments_sent
          - confirmed_repayments_received

    Note: sending a repayment reduces what you owe (moves net up toward 0) and
    receiving one reduces what you are owed (moves net down toward 0). Unspent
    common-fund contributions and unreconciled advances are intentionally
    excluded so they never enter settlement balances.
    """
    all_ids: set[str] = set(member_ids)
    paid: dict[str, int] = defaultdict(int)
    share: dict[str, int] = defaultdict(int)
    fund_credit: dict[str, int] = defaultdict(int)
    received: dict[str, int] = defaultdict(int)
    sent: dict[str, int] = defaultdict(int)

    for exp in expenses:
        sign = -1 if exp.is_refund else 1
        for uid, amount in exp.payers:
            all_ids.add(uid)
            paid[uid] += sign * amount
        for uid, amount in exp.applied_fund_credits:
            all_ids.add(uid)
            fund_credit[uid] += sign * amount
        for uid, amount in exp.shares:
            all_ids.add(uid)
            share[uid] += sign * amount

    for st in settlements:
        all_ids.add(st.from_user_id)
        all_ids.add(st.to_user_id)
        if st.status == "confirmed":
            sent[st.from_user_id] += st.amount_paise
            received[st.to_user_id] += st.amount_paise

    balances = [
        MemberBalance(
            user_id=uid,
            paid_paise=paid[uid],
            share_paise=share[uid],
            applied_fund_contributions_paise=fund_credit[uid],
            repayments_received_paise=received[uid],
            repayments_sent_paise=sent[uid],
            net_balance_paise=paid[uid] - share[uid] + fund_credit[uid] + sent[uid] - received[uid],
        )
        for uid in sorted(all_ids)
    ]
    total_net = sum(b.net_balance_paise for b in balances)
    if total_net != 0:
        raise FinanceError(f"Ledger imbalance detected: sum of net balances is {total_net} paise.")
    return balances


def suggest_settlements(balances: Iterable[MemberBalance]) -> list[SuggestedSettlement]:
    """Deterministic greedy repayment suggestions from net balances."""
    debtors = sorted(
        [(b.user_id, -b.net_balance_paise) for b in balances if b.net_balance_paise < 0],
        key=lambda x: (-x[1], x[0]),
    )
    creditors = sorted(
        [(b.user_id, b.net_balance_paise) for b in balances if b.net_balance_paise > 0],
        key=lambda x: (-x[1], x[0]),
    )

    suggestions: list[SuggestedSettlement] = []
    di = ci = 0
    while di < len(debtors) and ci < len(creditors):
        d_id, d_amt = debtors[di]
        c_id, c_amt = creditors[ci]
        transfer = min(d_amt, c_amt)
        if transfer > 0:
            suggestions.append(SuggestedSettlement(from_user_id=d_id, to_user_id=c_id, amount_paise=transfer))
        d_rem = d_amt - transfer
        c_rem = c_amt - transfer
        if d_rem == 0:
            di += 1
        else:
            debtors[di] = (d_id, d_rem)
        if c_rem == 0:
            ci += 1
        else:
            creditors[ci] = (c_id, c_rem)

    return suggestions


def compute_commitment_status(
    current_status: str, expected_amount_paise: int, total_contributed_paise: int
) -> str:
    if current_status in ("cancelled", "fulfilled"):
        return current_status
    if total_contributed_paise <= 0:
        return "planned"
    if total_contributed_paise < expected_amount_paise:
        return "partially_funded"
    return "fully_funded"
