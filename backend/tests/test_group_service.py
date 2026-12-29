import pytest

from app.models import GroupRole
from app.schemas.group import GroupCreate, GroupMemberAdd
from app.services import groups
from app.services.errors import ConflictError, NotFoundError, PermissionDeniedError

pytestmark = pytest.mark.integration


@pytest.fixture
def owner(make_user):
    return make_user("owner")


@pytest.fixture
def group(db, owner):
    return groups.create_group(db, owner.id, GroupCreate(name="Goa friends"))


def add(db, group, requester, email):
    return groups.add_member(db, group.id, requester.id, GroupMemberAdd(email=email))


def test_creator_becomes_owner(db, group, owner):
    members = groups.list_members(db, group.id, owner.id)

    assert [(m.user_id, m.role) for m in members] == [(owner.id, GroupRole.OWNER)]


def test_unknown_user_cannot_create_a_group(db):
    with pytest.raises(NotFoundError):
        groups.create_group(db, 999_999, GroupCreate(name="Ghosts"))


@pytest.mark.parametrize("extra_members", [1, 7])
def test_any_number_of_members_can_join(db, group, owner, make_user, extra_members):
    for number in range(extra_members):
        add(db, group, owner, make_user(f"friend{number}").email)

    assert len(groups.list_members(db, group.id, owner.id)) == extra_members + 1


def test_only_the_owner_can_add_members(db, group, owner, make_user):
    friend, stranger = make_user("friend"), make_user("stranger")
    add(db, group, owner, friend.email)

    with pytest.raises(PermissionDeniedError):
        add(db, group, friend, stranger.email)


def test_adding_someone_twice_is_rejected(db, group, owner, make_user):
    friend = make_user("friend")
    add(db, group, owner, friend.email)

    with pytest.raises(ConflictError):
        add(db, group, owner, friend.email)

    assert len(groups.list_members(db, group.id, owner.id)) == 2


def test_unregistered_email_is_rejected(db, group, owner):
    with pytest.raises(NotFoundError):
        add(db, group, owner, "nobody@example.com")


def test_outsiders_cannot_see_the_group(db, group, make_user):
    outsider = make_user("outsider")

    with pytest.raises(NotFoundError):
        groups.list_members(db, group.id, outsider.id)
    assert groups.list_groups(db, outsider.id) == []


def test_user_sees_only_their_groups(db, group, owner, make_user):
    other = make_user("other")
    groups.create_group(db, other.id, GroupCreate(name="Other group"))

    assert [g.id for g in groups.list_groups(db, owner.id)] == [group.id]
