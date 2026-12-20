from pr_intelligence import run_intelligence, select_checks

REGISTRY = [
    {
        "id": "checkout-fare",
        "name": "Checkout fare rule",
        "files": ["apps/demo-booking/app/checkout/*", "services/pricing/*"],
    },
    {
        "id": "landing-signin",
        "name": "Landing sign-in history",
        "files": ["frontend/src/pages/landing/*", "frontend/src/pages/auth/*"],
    },
    {
        "id": "booking-calendar",
        "name": "Booking calendar boundaries",
        "files": ["backend/src/modules/bookings/*"],
    },
    {
        "id": "mobile-nav",
        "name": "Mobile booking button",
        "files": ["frontend/src/components/MobileNav.tsx"],
    },
]


def test_selects_reviewed_journeys_and_explains_skipped_checks():
    changed = [
        "apps/demo-booking/app/checkout/page.tsx",
        "frontend/src/pages/landing/LandingPage.tsx",
        "README.md",
    ]
    result = select_checks(changed, REGISTRY)
    assert [item["id"] for item in result["selected"]] == [
        "checkout-fare",
        "landing-signin",
    ]
    assert [item["id"] for item in result["skipped"]] == [
        "booking-calendar",
        "mobile-nav",
    ]
    assert all(
        "no changed file matched" in item["reason"] for item in result["skipped"]
    )
    assert result["unmapped_changed_files"] == ["README.md"]
    assert result["coverage"] == {"selected": 2, "total": 4, "ratio": 0.5}


def test_three_historical_changes_record_coverage_and_zero_cost():
    changes = [
        ["apps/demo-booking/app/checkout/page.tsx"],
        ["frontend/src/pages/landing/LandingPage.tsx", "README.md"],
        ["backend/src/modules/bookings/booking-cancellation-window.ts"],
    ]
    outputs = [run_intelligence(changed, REGISTRY, "registry.json") for changed in changes]
    all_ids = {item["id"] for item in REGISTRY}
    for output, changed in zip(outputs, changes, strict=True):
        selected_ids = {item["id"] for item in output["selected"]}
        skipped_ids = {item["id"] for item in output["skipped"]}
        assert selected_ids | skipped_ids == all_ids
        assert selected_ids & skipped_ids == set()
        assert output["cost_units"] == 0
        assert output["model_calls"] == 0
        assert output["read_only"] is True
        assert output["elapsed_ms"] >= 0
        assert output["changed_files"] == changed
    assert [item["coverage"]["selected"] for item in outputs] == [1, 1, 1]
    assert outputs[1]["unmapped_changed_files"] == ["README.md"]
