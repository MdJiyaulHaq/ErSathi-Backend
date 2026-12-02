# Tests for the gamification app: ledger, leaderboard, streaks.


import pytest

from gamification.models import Point

pytestmark = pytest.mark.django_db


class TestContributionRewards:
    """Contributors earn points on submit and points + badge on publish."""

    def test_submit_awards_points(self, draft_question, author):
        draft_question.submit_for_review()
        point = Point.objects.get(user=author, type=Point.PointType.CONTRIBUTION)
        assert point.value == 5
        assert point.question == draft_question

    def test_publish_awards_points_and_badge(self, draft_question, author, reviewer1):
        from gamification.models import Badge, UserBadge

        draft_question.submit_for_review()
        draft_question.record_review(reviewer=reviewer1, decision="approved")
        assert (
            Point.objects.filter(user=author, type=Point.PointType.CONTRIBUTION).count()
            == 2  # submit + publish
        )
        badge = Badge.objects.get(name="Contributor")
        assert UserBadge.objects.filter(user=author, badge=badge).exists()

    def test_resubmit_does_not_double_award(self, draft_question, author, reviewer1):
        draft_question.submit_for_review()
        draft_question.record_review(
            reviewer=reviewer1, decision="rejected", comment="fix it"
        )
        draft_question.submit_for_review()  # resubmit after rejection
        assert (
            Point.objects.filter(
                user=author,
                type=Point.PointType.CONTRIBUTION,
                question__isnull=False,
            ).count()
            == 1  # still just the first submit
        )

    def test_rejection_awards_no_publish_points(
        self, draft_question, author, reviewer1
    ):
        draft_question.submit_for_review()
        draft_question.record_review(
            reviewer=reviewer1, decision="rejected", comment="wrong"
        )
        assert not Point.objects.filter(
            user=author,
            type=Point.PointType.CONTRIBUTION,
            question_review__isnull=False,
        ).exists()

    def test_publish_also_awards_the_reviewer(self, draft_question, author, reviewer1):
        draft_question.submit_for_review()
        draft_question.record_review(reviewer=reviewer1, decision="approved")
        point = Point.objects.get(user=reviewer1, type=Point.PointType.CONTRIBUTION)
        assert point.value == 20
        assert point.question_review is not None

    def test_rejection_also_awards_the_reviewer(self, draft_question, reviewer1):
        """Rejection is review work too — verify + required remark."""
        draft_question.submit_for_review()
        draft_question.record_review(
            reviewer=reviewer1, decision="rejected", comment="wrong"
        )
        point = Point.objects.get(user=reviewer1, type=Point.PointType.CONTRIBUTION)
        assert point.value == 20
