from agent_helpers import trace
from runtime.journeys import claim_journey, publish_journey


def test_functional_claims_journeys_without_duplicates(db, lease):
    publish_journey(db, lease, trace("/search"))
    a = claim_journey(db, lease)
    b = claim_journey(db, lease)
    assert a is not None and b is None


def test_expired_journey_claim_is_recovered(db, lease):
    publish_journey(db, lease, trace("/search"))
    j = claim_journey(db, lease)
    db.execute(
        "update journeys set claim_expires_at=now()-interval '1 second' where id=:i",
        {"i": j.id},
    )
    assert claim_journey(db, lease).id == j.id
