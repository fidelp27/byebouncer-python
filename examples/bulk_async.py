"""Async bulk verification example.
Run: BB_API_KEY=bb_live_... python examples/bulk_async.py"""

import asyncio
import os

from byebouncer import AsyncByeBouncer


async def main() -> None:
    async with AsyncByeBouncer(api_key=os.environ["BB_API_KEY"]) as client:
        created = await client.bulk(
            emails=["a@gmail.com", "b@outlook.com", "invalid@nomxexists.tld"],
            filename="sdk_example.csv",
        )
        job = created.job
        print(f"Job {job.id} enqueued, {job.total_emails} emails")

        final = await client.bulk_wait_for_completion(
            job.id,
            interval_seconds=3,
            on_progress=lambda j: print(
                f"[{j.status}] {j.processed}/{j.total_emails}"
            ),
        )
        print(
            f"Done: valid={final.valid} invalid={final.invalid} unknown={final.unknown}"
        )

        if final.status == "completed":
            download = await client.bulk_download_url(final.id)
            print(f"Download URL (valid {download.expires_in_seconds}s): {download.url}")


asyncio.run(main())
