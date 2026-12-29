import pytest
from pydantic import ValidationError

from app.catalogue import Catalogue, get_catalogue


def test_catalogue_is_valid_and_activities_fit_opening_hours():
    catalogue = get_catalogue()

    assert catalogue.currency == "INR"
    assert len(catalogue.destinations) == 8
    for activity in (a for d in catalogue.destinations for a in d.activities):
        opening, closing = activity.open_from, activity.open_until
        minutes = (closing.hour - opening.hour) * 60 + closing.minute - opening.minute
        assert minutes >= activity.duration_hours * 60, activity.id


def test_duplicate_ids_are_rejected():
    goa = get_catalogue().destinations[0]

    with pytest.raises(ValidationError, match="Duplicate catalogue IDs"):
        Catalogue(currency="INR", note="", destinations=[goa, goa])
