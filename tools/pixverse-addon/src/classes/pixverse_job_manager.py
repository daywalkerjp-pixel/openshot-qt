"""Generation job manager (pure Python, no PyQt).

Identity is job_id; batch membership is batch_id; retries are
attempt_id. Prompts are never identifiers. original_prompt (user
intent) and effective_prompt (as sent, e.g. with reference-board
explanation) are stored separately.
"""
import copy
import uuid


class Job:
    def __init__(self, request_snapshot, batch_id=None):
        self.job_id = uuid.uuid4().hex
        self.batch_id = batch_id or uuid.uuid4().hex
        self.attempt_id = uuid.uuid4().hex
        self.request = copy.deepcopy(request_snapshot)
        self.original_prompt = self.request.get("prompt", "")
        self.effective_prompt = ""
        self.task_ids = []
        self.idempotency_key = uuid.uuid4().hex
        self.state = "queued"  # queued|running|held|done|failed|cancelled
        self.output_paths = []
        self.error = ""

    def new_attempt(self):
        self.attempt_id = uuid.uuid4().hex
        return self.attempt_id


class JobManager:
    def __init__(self):
        self.jobs = {}
        self.queue = []          # job_ids in order
        self.current_batch = None

    def enqueue(self, request_snapshot, batch_id=None):
        job = Job(request_snapshot, batch_id=batch_id)
        self.jobs[job.job_id] = job
        self.queue.append(job.job_id)
        return job

    def new_batch(self):
        self.current_batch = uuid.uuid4().hex
        self.queue = [j for j in self.queue
                      if self.jobs[j].batch_id == self.current_batch]
        return self.current_batch

    def peek(self):
        return self.jobs[self.queue[0]] if self.queue else None

    def consume(self, job_id):
        """Remove exactly this job; never match by prompt text."""
        if self.queue and self.queue[0] == job_id:
            self.queue.pop(0)
            return True
        return False

    def hold(self, job_id, reason=""):
        job = self.jobs.get(job_id)
        if job:
            job.state = "held"
            job.error = reason

    def record_result(self, job_id, task_ids=None, output_paths=None):
        job = self.jobs.get(job_id)
        if not job:
            return
        if task_ids:
            job.task_ids.extend(task_ids)
        if output_paths:
            job.output_paths.extend(output_paths)
