from byebouncer.models import BulkJob


def response():
    return {
        "id": "job", "source": "api", "status": "completed", "total_emails": 5,
        "processed": 5, "valid": 1, "invalid": 1, "unknown": 2,
        "credits_debited": 5, "credits_refunded": 1, "result_available": True,
        "created_at": "2026-10-25T12:00:00Z", "expires_at": "2026-11-01T12:00:00Z",
    }


def test_bulk_keeps_risky_and_unbilled_separate():
    job = BulkJob.from_dict({**response(), "risky": 1, "unbilled": 1})
    assert (job.risky, job.unknown, job.unbilled) == (1, 2, 1)


def test_bulk_accepts_older_servers_without_new_counters():
    job = BulkJob.from_dict(response())
    assert job.risky == 0
    assert job.unbilled == 0
