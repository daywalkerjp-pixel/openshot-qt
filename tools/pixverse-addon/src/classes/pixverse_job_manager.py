"""Generation job manager (pure Python, no PyQt).

Identity is job_id; batch membership is batch_id; retries are
attempt_id. Prompts are never identifiers. original_prompt (user
intent) and effective_prompt (as sent, e.g. with reference-board
explanation) are stored separately.
"""
import copy
import dataclasses
import uuid


class Job:
    def __init__(self, request_snapshot, batch_id=None):
        self.job_id = uuid.uuid4().hex
        self.batch_id = batch_id or uuid.uuid4().hex
        self.attempt_id = uuid.uuid4().hex
        if dataclasses.is_dataclass(request_snapshot):
            request_snapshot = dataclasses.asdict(request_snapshot)
        self.request = copy.deepcopy(request_snapshot)
        self.original_prompt = self.request.get("prompt", "")
        self.effective_prompt = ""
        self.effective_request = None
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
        if (batch_id and self.current_batch
                and batch_id != self.current_batch):
            raise ValueError("batch_id does not match current batch")
        if self.current_batch is None:
            self.current_batch = batch_id or uuid.uuid4().hex
        job = Job(request_snapshot, batch_id=batch_id or self.current_batch)
        self.jobs[job.job_id] = job
        self.queue.append(job.job_id)
        return job

    def new_batch(self):
        # History is kept in self.jobs; the executable queue is limited
        # to the current batch.
        self.current_batch = uuid.uuid4().hex
        self.queue = []
        return self.current_batch

    def peek(self):
        return self.jobs[self.queue[0]] if self.queue else None

    def consume(self, job_id):
        """Remove exactly this job; never match by prompt text."""
        if self.queue and self.queue[0] == job_id:
            self.queue.pop(0)
            return True
        return False

    def record_effective(self, job_id, effective_prompt,
                         effective_request=None):
        job = self.jobs.get(job_id)
        if job is None:
            return False
        job.effective_prompt = effective_prompt or ""
        if effective_request is not None:
            import copy as _copy
            job.effective_request = _copy.deepcopy(effective_request)
        return True

    def duplicate_job(self, job_id):
        """Create an independent copy of a saved job (new job_id)."""
        job = self.jobs.get(job_id)
        if job is None:
            return None
        import copy as _copy
        return self.enqueue(_copy.deepcopy(job.request))

    def hold(self, job_id, reason=""):
        job = self.jobs.get(job_id)
        if job:
            job.state = "held"
            job.error = reason

    def record_result(self, job_id, task_ids=None, output_paths=None):
        job = self.jobs.get(job_id)
        if not job:
            return
        for t in task_ids or []:
            if t not in job.task_ids:
                job.task_ids.append(t)
        for o in output_paths or []:
            if o not in job.output_paths:
                job.output_paths.append(o)


    # -- state transitions -------------------------------------------
    def transition(self, job_id, state, error=""):
        job = self.jobs.get(job_id)
        if not job:
            return False
        job.state = state
        job.error = error
        return True

    def start(self, job_id, allow_out_of_order=False):
        """queued/held -> starting -> running; clears held reason.

        By default only the queue head may start. An explicit
        Generate New may start its own job out of order without
        changing the order or state of existing jobs.
        """
        job = self.jobs.get(job_id)
        if not job or job.state not in ("queued", "held"):
            return False
        if job.batch_id != self.current_batch:
            return False
        if job_id not in self.queue:
            return False
        job._queue_index = self.queue.index(job_id)
        if allow_out_of_order:
            self.queue.remove(job_id)
        elif not self.consume(job_id):
            return False
        job.state = "starting"
        job.error = ""
        job.new_attempt()
        return True

    def mark_running(self, job_id):
        job = self.jobs.get(job_id)
        if not job or job.state != "starting":
            return False
        job.state = "running"
        return True

    def fail_start(self, job_id, error="worker start failed"):
        job = self.jobs.get(job_id)
        if not job or job.state != "starting":
            return False
        job.state = "held"
        job.error = error
        if job.batch_id == self.current_batch and job_id not in self.queue:
            _idx = getattr(job, "_queue_index", 0)
            self.queue.insert(min(_idx, len(self.queue)), job_id)
        return True


    def complete(self, job_id, attempt_id=None, output_paths=None,
                 task_ids=None):
        job = self.jobs.get(job_id)
        if not job:
            return False
        if attempt_id is not None and attempt_id != job.attempt_id:
            return False
        if job.state not in ("starting", "running"):
            return False
        self.record_result(job_id, task_ids=task_ids,
                           output_paths=output_paths)
        job.state = "done"
        job.error = ""
        return True

    def fail(self, job_id, attempt_id=None, error=""):
        job = self.jobs.get(job_id)
        if not job:
            return False
        if attempt_id is not None and attempt_id != job.attempt_id:
            return False
        if job.state not in ("starting", "running"):
            return False
        job.state = "failed"
        job.error = error
        return True

    def pending_count(self):
        return len(self.queue)

    def pending_jobs(self):
        return [self.jobs[jid] for jid in self.queue if jid in self.jobs]


    def next_pending(self):
        for jid in self.queue:
            job = self.jobs.get(jid)
            if job is not None and job.batch_id == self.current_batch:
                return job
        return None
