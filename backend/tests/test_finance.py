import pytest

from app.finance import (
    FinanceError,
    LedgerExpense,
    LedgerSettlement,
    calculate_balances,
    compute_commitment_status,
    split_equal,
    split_exact,
    split_percentage,
    suggest_settlements,
    validate_payers,
)


def test_equal_split_deterministic_rounding():
    # PRD example: ₹100 (10000 paise) split among 3 -> 3334, 3333, 3333
    shares = split_equal(10_000, ["c", "a", "b"])
    assert [(s.user_id, s.share_paise) for s in shares] == [
        ("a", 3334),
        ("b", 3333),
        ("c", 3333),
    ]
    assert sum(s.share_paise for s in shares) == 10_000


def test_exact_split_and_validation():
    shares = split_exact(90_000, [("b", 30_000), ("a", 40_000), ("c", 20_000)])
    assert sum(s.share_paise for s in shares) == 90_000
    with pytest.raises(FinanceError):
        split_exact(90_000, [("a", 40_000), ("b", 40_000)])


def test_percentage_split_largest_remainder_and_tiebreak():
    # 101 paise split 33.33 / 33.33 / 33.34 bps
    # Floors: 33, 33, 33; remainders: 6633, 6633, 6734 (leftover = 2)
    # Winners: c (6734), then a (6633 tie-break before b)
    shares = split_percentage(101, [("b", 3333), ("a", 3333), ("c", 3334)])
    assert {s.user_id: s.share_paise for s in shares} == {"a": 34, "b": 33, "c": 34}
    assert sum(s.share_paise for s in shares) == 101

    with pytest.raises(FinanceError):
        split_percentage(10_000, [("a", 5000), ("b", 4000)])


def test_multi_payer_validation():
    validate_payers(400_000, [("a", 250_000), ("b", 150_000)])
    with pytest.raises(FinanceError):
        validate_payers(400_000, [("a", 250_000), ("b", 100_000)])
    with pytest.raises(FinanceError):
        validate_payers(400_000, [("a", 200_000), ("a", 200_000)])


def test_balances_and_settlement_suggestions_prd_example():
    # Multi-payer hotel bill ₹4,000: A pays ₹2,500, B pays ₹1,500.
    # Shared: A=₹1,500, B=₹1,500, C=₹1,000 -> net A=+1000, B=0, C=-1000.
    expenses = [
        LedgerExpense(
            payers=[("a", 250_000), ("b", 150_000)],
            shares=[("a", 150_000), ("b", 150_000), ("c", 100_000)],
        )
    ]
    # Pending ('recorded') settlement must NOT change net balance!
    pending = [LedgerSettlement("c", "a", 50_000, "recorded")]
    balances = calculate_balances(["a", "b", "c"], expenses, pending)
    by_id = {b.user_id: b.net_balance_paise for b in balances}
    assert by_id == {"a": 100_000, "b": 0, "c": -100_000}
    assert sum(by_id.values()) == 0

    suggestions = suggest_settlements(balances)
    assert [(s.from_user_id, s.to_user_id, s.amount_paise) for s in suggestions] == [
        ("c", "a", 100_000)
    ]

    # Once confirmed, balances update cleanly.
    confirmed = [LedgerSettlement("c", "a", 50_000, "confirmed")]
    balances_after = calculate_balances(["a", "b", "c"], expenses, confirmed)
    assert {b.user_id: b.net_balance_paise for b in balances_after} == {
        "a": 50_000,
        "b": 0,
        "c": -50_000,
    }


def test_refund_reverses_expense_balance():
    expenses = [
        LedgerExpense(payers=[("a", 30_000)], shares=[("a", 10_000), ("b", 10_000), ("c", 10_000)]),
        LedgerExpense(
            payers=[("a", 15_000)],
            shares=[("a", 5_000), ("b", 5_000), ("c", 5_000)],
            is_refund=True,
        ),
    ]
    balances = calculate_balances(["a", "b", "c"], expenses, [])
    assert {b.user_id: b.net_balance_paise for b in balances} == {
        "a": 10_000,
        "b": -5_000,
        "c": -5_000,
    }


def test_commitment_status_transitions():
    assert compute_commitment_status("planned", 280_000, 0) == "planned"
    assert compute_commitment_status("planned", 280_000, 112_000) == "partially_funded"
    assert compute_commitment_status("partially_funded", 280_000, 280_000) == "fully_funded"
    assert compute_commitment_status("cancelled", 280_000, 100_000) == "cancelled"
    assert compute_commitment_status("fulfilled", 280_000, 0) == "fulfilled"
