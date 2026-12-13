from fynryx_contracts import (
    AgentEvent,
    ArtifactUpload,
    RunJob,
    RunProgress,
    VerificationJob,
)


def test_agent_event_kinds_are_frozen():
    event = AgentEvent(
        run_id="r1",
        seq=0,
        kind="CANDIDATE",
        payload={"finding_id": "f1"},
        at="2026-12-13T00:00:00Z",
    )
    assert event.kind == "CANDIDATE"
    assert event.seq == 0


def test_run_job_requires_role_and_attempt():
    job = RunJob(
        run_id="r1",
        role="EXPLORER",
        attempt_id="a1",
        kind="AGENT",
        payload={},
    )
    assert job.role == "EXPLORER"
    assert job.attempt_id == "a1"


def test_artifact_upload_requires_content_metadata():
    upload = ArtifactUpload(
        run_id="r1",
        kind="screenshot",
        content_type="image/png",
        storage_key="runs/r1/shot.png",
        sha256="abc",
        size=10,
    )
    assert upload.content_type == "image/png"


def test_run_progress_carries_counts():
    progress = RunProgress(
        run_id="r1",
        state="RUNNING",
        agents=[],
        journeys_count=2,
        candidates_count=1,
        confirmed_count=0,
        termination_reason=None,
    )
    assert progress.candidates_count == 1


def test_verification_job_defaults_to_two_attempts():
    job = VerificationJob(run_id="r1", finding_id="f1")
    assert job.attempt_limit == 2
