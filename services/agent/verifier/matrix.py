from enum import StrEnum

from fynryx_contracts import VerificationStatus


class AttemptOutcome(StrEnum):
    REPRODUCED = "REPRODUCED"
    NOT_REPRODUCED = "NOT_REPRODUCED"
    EXECUTION_FAILED = "EXECUTION_FAILED"


def classify(a1, a2) -> VerificationStatus:
    a1 = AttemptOutcome(a1)
    a2 = AttemptOutcome(a2)
    if AttemptOutcome.EXECUTION_FAILED in {a1, a2}:
        return VerificationStatus.INCONCLUSIVE
    if a1 is AttemptOutcome.REPRODUCED and a2 is AttemptOutcome.REPRODUCED:
        return VerificationStatus.CONFIRMED
    if AttemptOutcome.REPRODUCED in {a1, a2}:
        return VerificationStatus.INTERMITTENT
    return VerificationStatus.UNVERIFIED
