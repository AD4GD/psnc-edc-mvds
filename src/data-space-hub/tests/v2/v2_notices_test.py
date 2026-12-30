"""What the hub emails to the organisations a decision concerns."""
import pytest
from api.v2 import db as tables
from sqlalchemy import select

from . import seed
from .conftest import ADMISSION, STEERING
from .v2_applications_test import onboarding  # noqa: F401
from .v2_modules_test import SOIL, members  # noqa: F401
from .v2_participation_test import approved_change, exclude, in_days, suspend
from .v2_setup_test import space  # noqa: F401


def notices(space) -> list[tuple[str, str]]:  # noqa: F811
    """Recipients and subjects of what was sent since the last call."""
    sent = [(recipient, subject) for recipient, subject, _ in space.onboarding.mailer.sent]
    space.last = [body for _, _, body in space.onboarding.mailer.sent]
    space.onboarding.mailer.sent.clear()
    return sent


@pytest.mark.asyncio
async def test_the_applicant_learns_of_the_decision(space):  # noqa: F811
    approved = await space.admitted()
    assert notices(space)[-1] == ("anna@greenfields.example", f"Decision on application {approved['reference']}")

    receipt = await space.onboarding.apply(name="<b>Other</b>", email="piotr@other.example")
    await space.hub.sign_in(ADMISSION).post(f"/applications/{receipt['id']}/decision", {"outcome": "rejected", "reason": "Not <i>eligible</i>."})
    assert notices(space)[-1][0] == "piotr@other.example"
    assert "Stated reason: Not &lt;i&gt;eligible&lt;/i&gt;." in space.last[-1] and "<b>" not in space.last[-1]


@pytest.mark.asyncio
async def test_a_member_and_its_community_learn_of_measures(space, db):  # noqa: F811
    community = await seed.participant(db, "Dairy Initiative")
    farm = await seed.member(db, "Small Dairy", member_of=community)
    told = ["contact@small-dairy.example", "contact@dairy-initiative.example"]

    measure = await suspend(space, farm)
    assert measure["notifiedAt"] and notices(space) == [(who, "Suspension of Small Dairy") for who in told]
    await space.as_member(farm).post(f"/measures/{measure['id']}/appeal", {"grounds": "Rotated"})
    await space.hub.sign_in(STEERING).post(f"/measures/{measure['id']}/appeal/decision", {"outcome": "upheld", "reason": "Agreed"})
    assert notices(space) == [(who, "Decision on the appeal of Small Dairy") for who in told]
    await exclude(space, farm)
    assert notices(space) == [(who, s) for s in ("Proposed exclusion of Small Dairy", "Decision concerning Small Dairy") for who in told]


@pytest.mark.asyncio
async def test_a_notice_that_failed_is_repeated_and_starts_the_hearing(space, sessions, db):  # noqa: F811
    p = await seed.member(db, "Green Fields")
    space.onboarding.mailer.down = True
    measure = await space.hub.sign_in(STEERING).post(f"/participants/{p.id}/measures", {"type": "exclusion", "breach": "Resale"})
    assert measure.status_code == 200 and "notifiedAt" not in measure.json()

    space.onboarding.mailer.down = False
    await space.maintain(sessions)
    await space.maintain(sessions)

    assert notices(space) == [("contact@green-fields.example", "Proposed exclusion of Green Fields")]
    assert await db.scalar(select(tables.Measure.notified_at))


@pytest.mark.asyncio
async def test_the_participant_learns_of_a_verified_change(space, db):  # noqa: F811
    p = await seed.member(db, "Green Fields")

    await approved_change(space, p, legalName="Greener Fields")

    assert notices(space) == [("contact@green-fields.example", "Registered data of Greener Fields")]


@pytest.mark.asyncio
async def test_the_consumer_learns_of_an_approval_when_it_has_taken_effect(members):  # noqa: F811
    provider, consumer, third = (f"contact@{n}.example" for n in ("provider", "consumer", "third"))
    await members.set_mechanism("policy")
    original = await members.authorization(mayPassOn=True)
    assert notices(members.space) == [(provider, "Access request to Provider")]
    await members.as_(members.provider).post(f"/access-authorizations/{original['id']}/effect")
    assert notices(members.space) == [(consumer, "Access to offerings of Provider")]

    grant = (await members.pass_on(original)).json()
    assert notices(members.space) == [(who, "Access to offerings of Provider") for who in (provider, consumer)]
    await members.as_(members.provider).post(f"/access-authorizations/{grant['id']}/effect")
    assert notices(members.space) == [(third, "Access to offerings of Provider")]


@pytest.mark.asyncio
async def test_a_community_is_asked_for_its_member_and_a_rejection_reaches_the_consumer(members, db):  # noqa: F811
    community = await seed.participant(db, "Dairy Initiative")
    provider = await db.get(tables.Participant, members.provider.id)
    provider.member_of_id = community.id
    await db.commit()

    request = (await members.ask(data=SOIL, validUntil=in_days(30))).json()
    assert notices(members.space) == [("contact@dairy-initiative.example", "Access request to Provider")]
    rejection = {"outcome": "rejected", "reason": "No capacity"}
    decided = await members.as_(community).post(f"/access-requests/{request['id']}/decision", rejection)

    assert decided.status_code == 200, decided.text
    assert notices(members.space) == [("contact@consumer.example", "Access request to Provider")] and "No capacity" in members.space.last[-1]
