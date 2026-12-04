from datetime import UTC, datetime, timedelta

import pytest

from src.modules.road_conditions.constants import INCIDENT_TTL
from src.modules.road_conditions.status import IncidentFacts, Voice, evaluate

NOW = datetime(2026, 12, 2, 8, 0, tzinfo=UTC)
NEW, CERTIFIED, TRUSTED = 1.0, 1.5, 2.0


def voices(*weights, at=NOW, trusted_weight=TRUSTED):
    return {f"u{index}": Voice(weight, weight == trusted_weight, at) for index, weight in enumerate(weights)}


def named(prefix, *weights, at=NOW):
    return {f"{prefix}{index}": Voice(weight, weight == TRUSTED, at) for index, weight in enumerate(weights)}


def facts(kind="traffic", reporters=None, ongoing=None, cleared=None, admin=None, flood=False):
    return IncidentFacts(
        incident_type=kind, admin_decision=admin,
        reporters=reporters if reporters is not None else named("r", NEW),
        ongoing=ongoing or {}, cleared=cleared or {}, flood_corroborated=flood,
    )


def status(f, now=NOW):
    return evaluate(f, now).status


def test_single_report_is_unconfirmed():
    result = evaluate(facts(), NOW)
    assert result.status == "unconfirmed"
    assert (result.ongoing_weight, result.ongoing_accounts, result.cleared_weight) == (1.0, 1, 0)


@pytest.mark.parametrize("kind", ["traffic", "flood", "obstacle"])
def test_validity_window_per_type(kind):
    f = facts(kind)
    ttl = INCIDENT_TTL[kind]
    assert evaluate(f, NOW).expires_at == NOW + ttl
    assert status(f, NOW + ttl - timedelta(seconds=1)) == "unconfirmed"
    assert status(f, NOW + ttl) == "expired"


def test_window_values_match_the_domain_rules():
    assert INCIDENT_TTL == {"traffic": timedelta(hours=2), "flood": timedelta(hours=6), "obstacle": timedelta(hours=24)}


def test_validity_restarts_from_latest_report_or_ongoing_confirmation():
    early = NOW - timedelta(hours=1, minutes=50)
    f = facts(reporters=named("r", NEW, at=early), ongoing=named("c", NEW, at=NOW))
    assert evaluate(f, NOW).expires_at == NOW + timedelta(hours=2)
    # A "cleared" confirmation does not extend validity.
    f = facts(reporters=named("r", NEW, at=early), cleared=named("c", NEW, at=NOW))
    assert status(f, early + timedelta(hours=2)) == "expired"


def test_confirmed_needs_weight_three_from_two_accounts():
    assert status(facts(reporters=named("r", NEW, NEW))) == "unconfirmed"            # 2 from 2
    assert status(facts(reporters=named("r", NEW), ongoing=named("c", NEW, NEW))) == "confirmed"  # 3 from 3
    assert status(facts(reporters=named("r", CERTIFIED, CERTIFIED))) == "confirmed"  # 3 from 2
    assert status(facts(reporters=named("r", TRUSTED, NEW))) == "confirmed"
    assert status(facts(reporters={"solo": Voice(3.0, False, NOW)})) == "unconfirmed"  # one account is never enough


def test_verified_needs_weight_five_three_accounts_and_one_trusted():
    assert status(facts(reporters=named("r", TRUSTED, CERTIFIED, CERTIFIED))) == "verified"   # 5 from 3, 1 trusted
    assert status(facts(reporters=named("r", CERTIFIED, CERTIFIED, CERTIFIED, NEW))) == "confirmed"  # 5.5, no trusted
    assert status(facts(reporters=named("r", TRUSTED, TRUSTED))) == "confirmed"                # 4 from 2
    assert status(facts(reporters=named("r", TRUSTED, NEW, NEW))) == "confirmed"               # 4 from 3


def test_flood_is_verified_by_petabencana_corroboration_only_for_floods():
    assert status(facts("flood", flood=True)) == "verified"
    assert status(facts("traffic", flood=True)) == "unconfirmed"


def test_disputed_when_both_sides_weigh_at_least_three():
    f = facts(reporters=named("r", NEW), ongoing=named("o", NEW, NEW), cleared=named("c", NEW, NEW, NEW))
    assert status(f) == "disputed"
    f = facts(reporters=named("r", NEW), ongoing=named("o", NEW, NEW), cleared=named("c", NEW, NEW))
    assert status(f) == "confirmed"  # cleared 2 < 3 and < ongoing 3


def test_resolved_when_cleared_matches_ongoing_from_two_accounts():
    assert status(facts(reporters=named("r", NEW), cleared=named("c", NEW))) == "unconfirmed"  # one account
    assert status(facts(reporters=named("r", NEW), cleared=named("c", NEW, NEW))) == "resolved"
    assert status(facts(reporters=named("r", TRUSTED), cleared=named("c", NEW, NEW))) == "resolved"  # 2 >= 2
    # cleared 2 < ongoing 3, so not resolved; ongoing 3 from 2 accounts is confirmed.
    assert status(facts(reporters=named("r", TRUSTED, NEW), cleared=named("c", NEW, NEW))) == "confirmed"


def test_rule_order_dispute_beats_resolution_and_verification():
    f = facts(reporters=named("r", TRUSTED, CERTIFIED, CERTIFIED), cleared=named("c", TRUSTED, TRUSTED, TRUSTED))
    assert status(f) == "disputed"


def test_admin_decisions():
    disputed = dict(reporters=named("r", NEW), ongoing=named("o", NEW, NEW), cleared=named("c", NEW, NEW, NEW))
    assert status(facts(**disputed, admin="resolved")) == "resolved"
    assert status(facts(**disputed, admin="confirmed")) == "confirmed"
    # Expiry comes before an ADMIN "confirmed" decision, but after an ADMIN "resolved" one.
    later = NOW + timedelta(hours=3)
    assert status(facts(**disputed, admin="confirmed"), later) == "expired"
    assert status(facts(**disputed, admin="resolved"), later) == "resolved"


def test_crowd_resolution_is_recomputed_and_expiry_comes_first():
    f = facts(reporters=named("r", NEW), cleared=named("c", NEW, NEW))
    assert status(f) == "resolved"
    # Rule 2 (expired) is checked before rule 5 (resolved).
    assert status(f, NOW + timedelta(hours=2)) == "expired"
    # A crowd resolution is not fixed: more "ongoing" weight later changes the outcome.
    f.ongoing = named("o", TRUSTED)
    assert status(f) == "confirmed"  # ongoing 3 from 2 accounts outweighs cleared 2


def test_reporter_counts_once_and_cannot_also_confirm():
    reporters = {"same": Voice(NEW, False, NOW - timedelta(minutes=5))}
    f = facts(reporters=reporters, ongoing={"same": Voice(NEW, False, NOW)}, cleared={})
    result = evaluate(f, NOW)
    assert (result.ongoing_weight, result.ongoing_accounts) == (1.0, 1)
    f = facts(reporters=reporters, cleared={"same": Voice(TRUSTED, True, NOW)})
    assert evaluate(f, NOW).cleared_weight == 0


def test_no_visible_reports_means_no_activity():
    result = evaluate(facts(reporters={}), NOW)
    assert result.status == "expired" and result.expires_at is None
