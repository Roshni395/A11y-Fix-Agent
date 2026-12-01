import time


def wait_for(client, job_id, until=("done", "failed"), timeout=120):
    deadline = time.monotonic() + timeout
    while True:
        job = client.get(f"/jobs/{job_id}").json()
        if job["status"] in until:
            return job
        assert time.monotonic() < deadline, f"job is still {job}"
        time.sleep(0.1)
