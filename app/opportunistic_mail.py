"""Bounded, request-triggered outbox drains. No permanent loop or public cron."""
import asyncio
import logging
import os
import time
from . import email_worker,mail_service

log=logging.getLogger('nexora.mail')


class OpportunisticMailer:
    def __init__(self,factory):
        self.factory=factory;self.task=None;self.next_run=0.0;self.closed=False

    def kick(self):
        if self.closed or not mail_service.config().enabled:return False
        if self.task and not self.task.done():return False
        if time.monotonic()<self.next_run:return False
        self.next_run=time.monotonic()+int(os.getenv('EMAIL_DRAIN_INTERVAL_SECONDS','15'))
        self.task=asyncio.create_task(self.run())
        return True

    async def run(self):
        count=0;deadline=time.monotonic()+float(os.getenv('EMAIL_DRAIN_BUDGET_SECONDS','8'))
        try:
            for _ in range(int(os.getenv('EMAIL_DRAIN_MAX_JOBS','2'))):
                if time.monotonic()>=deadline:break
                if not await asyncio.to_thread(email_worker.process_one,self.factory):break
                count+=1
            if count:log.info('bounded_outbox_batch processed=%d',count)
        except Exception as exc:
            # DB outage must not undo or fail an already committed admission.
            log.warning('bounded_outbox_batch deferred category=%s',type(exc).__name__)

    async def close(self):
        self.closed=True
        if self.task:
            # Graceful shutdown awaits the one bounded batch. A forced shutdown
            # leaves a durable lease for later recovery, never an in-memory job.
            await self.task
