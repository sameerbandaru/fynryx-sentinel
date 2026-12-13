def discovery_rate(unique_confirmed_planted, total_planted):
    """Numerator is unique confirmed planted defects; denominator is always all planted."""
    return None if total_planted == 0 else unique_confirmed_planted / total_planted


def false_positive_prop(adjudicated_fp, classified_total):
    return None if classified_total == 0 else adjudicated_fp / classified_total


def reproduction_success(confirmed, evaluable):
    return None if evaluable == 0 else confirmed / evaluable


def candidate_confirmation_rate(confirmed, all_candidates):
    return None if all_candidates == 0 else confirmed / all_candidates


def false_positive_prop_from_findings(findings):
    """Adjudication includes every confirmed finding; release_eligible is never a filter."""
    adjudicated = [f for f in findings if f.adjudication in {"PTP", "NVF", "FP"}]
    if not adjudicated:
        return None
    return sum(f.adjudication == "FP" for f in adjudicated) / len(adjudicated)


def release_eligible_rate(findings):
    if not findings:
        return None
    return sum(f.release_eligible for f in findings) / len(findings)
