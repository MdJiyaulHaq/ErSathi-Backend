import pytest

pytestmark = pytest.mark.django_db


def test_practice_draw_is_unique_and_bounded(api, staff_user, published_questions):
    api.force_authenticate(staff_user)

    response = api.get("/api/v1/questions/practice/?count=50")

    assert response.status_code == 200
    ids = [question["id"] for question in response.data]
    assert len(ids) == len(set(ids)) == len(published_questions)


def test_practice_draw_returns_empty_when_all_weights_are_zero(
    api, staff_user, published_questions
):
    chapter = published_questions[0].chapter
    chapter.weight = 0
    chapter.save(update_fields=["weight"])
    api.force_authenticate(staff_user)

    response = api.get("/api/v1/questions/practice/?count=10")

    assert response.status_code == 200
    assert response.data == []
