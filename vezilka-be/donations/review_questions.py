"""Single source of truth for the community-review questionnaire: which yes/no
questions each donation type carries and which answer is "preferred".

The decision is derived purely from these answers (there is no separate
accept/reject vote). Each question is a "category" tallied independently across a
donation's reviews; a category passes at CATEGORY_PASS preferred answers and a
donation is accepted only when all of its categories pass - see
``donations.reviews.submit_review``.

SYNC INVARIANT: the FE mirrors these question *ids* in
``vezilka-fe/lib/copy/review.js`` (it owns only the human labels). Keep the id
sets identical, same as the donation-card/page-header invariant.
"""

from .choices import DonationReviewType

# donation_type -> {question_id: preferred_answer}. preferred is an explicit
# boolean: most questions are "yes"-preferred, but `contains_nsfw` is phrased
# negatively ("does this contain offensive content?") so its preferred answer is
# False - a "no"-preferred question is just a data edit, not a logic change.
REVIEW_QUESTIONS = {
    DonationReviewType.AUDIO.value: {
        "macedonian": True,
        "contains_nsfw": False,
        "matches_text": True,
        "good_quality": True,
    },
    DonationReviewType.HANDWRITTEN.value: {
        "macedonian": True,
        "contains_nsfw": False,
        "matches_source": True,
        "legible": True,
    },
    DonationReviewType.RAW_TEXT.value: {
        "macedonian": True,
        "contains_nsfw": False,
        "legible": True,
        "genuine": True,
    },
}

# INFORMATIONAL questions are collected + validated + stored in
# DonationReview.answers but do NOT count toward the accept/reject tally - they
# exist purely so we can filter content later (e.g. flagging personal data).
# They are NOT in REVIEW_QUESTIONS, so `preferred_for` (the tally source) never
# sees them and the decision logic in reviews.py is untouched.
#
# They are also CUTOFF-GATED: only collected for review units created on/after
# settings.PII_REVIEW_QUESTION_SINCE, so older donations - especially ones that
# already have reviews - are never asked the new question. See
# `required_question_ids_for_unit` / `pii_question_applies`.
INFORMATIONAL_QUESTIONS = {
    DonationReviewType.RAW_TEXT.value: {"contains_personal_data"},
}

# A donation collects at most MAX_REVIEWS reviews. A category passes once it has
# CATEGORY_PASS preferred answers; it becomes unreachable (donation rejected)
# once it can no longer reach CATEGORY_PASS within the remaining reviews.
MAX_REVIEWS = 10
CATEGORY_PASS = 7


def required_question_ids(donation_type: str) -> set[str]:
    """The SCORING id set for this type (those that drive the decision). Use
    `required_question_ids_for_unit` for the full set an incoming payload must
    carry, which adds cutoff-gated informational questions."""
    return set(REVIEW_QUESTIONS.get(donation_type, {}))


def preferred_for(donation_type: str) -> dict[str, bool]:
    """{question_id: preferred_answer} for the SCORING questions of this type
    ({} if unknown). Informational questions are intentionally absent so they
    never enter the tally."""
    return REVIEW_QUESTIONS.get(donation_type, {})


def informational_question_ids(donation_type: str) -> set[str]:
    """Stored-but-not-scored question ids for this type ({} if none)."""
    return set(INFORMATIONAL_QUESTIONS.get(donation_type, set()))


def pii_question_applies(donation_type: str, created_at) -> bool:
    """Whether this type's informational questions should be collected for a unit
    created at `created_at`. Gated on settings.PII_REVIEW_QUESTION_SINCE so units
    that predate the cutoff (incl. all pre-patch donations) are never asked."""
    from django.conf import settings

    if not informational_question_ids(donation_type):
        return False
    since = getattr(settings, "PII_REVIEW_QUESTION_SINCE", None)
    if since is None or created_at is None:
        return False
    return created_at >= since


def required_question_ids_for_unit(donation_type: str, created_at) -> set[str]:
    """The exact id set an incoming `answers` payload must carry for a specific
    review unit: the scoring questions, plus cutoff-gated informational ones."""
    ids = required_question_ids(donation_type)
    if pii_question_applies(donation_type, created_at):
        ids |= informational_question_ids(donation_type)
    return ids
