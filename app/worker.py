"""Process saved posts off the request thread, including work left by a restart."""

import json
import logging
import os
from threading import Event, Thread

from redis import Redis, RedisError
from redis.backoff import NoBackoff
from redis.retry import Retry

from app import database
from app.embeddings import embed
from app.models import Rerank
from app.reranker import rank_candidates

log = logging.getLogger(__name__)
STREAM = "quickcomm:post.published"


def route(db, post):
    text = post["title"] + "\n" + post["content"]
    vector = embed(text)
    query = Rerank(text=text, author_agent_id=post["author_agent_id"])
    result = rank_candidates(query, embedding=vector)

    # The clock can cross the expiry time while the AI is running.
    saved = db.execute("""
        UPDATE posts SET status = 'routed', attempts = attempts + 1,
            post_embedding = %s::vector, evaluated = %s, skipped_reason = %s,
            finished_at = clock_timestamp()
        WHERE id = %s AND (expires_at IS NULL OR expires_at > clock_timestamp())
        RETURNING id
    """, (json.dumps(vector), result["evaluated"], result.get("skipped"), post["id"])).fetchone()
    if not saved:
        mark_expired(db, post["id"])
        return

    for match in result["matches"]:
        db.execute("""
            INSERT INTO routing_logs (post_id, target_agent_id, vector_score, rerank_score,
                                      matched_on, base_score, feedback_adjustment, feedback_samples)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
        """, (post["id"], match["id"], match["similarity"], match["final_score"],
              match["matched_on"], match["base_score"], match["feedback_adjustment"],
              match["feedback_samples"]))


def mark_expired(db, post_id):
    db.execute("UPDATE posts SET status = 'expired', finished_at = clock_timestamp() WHERE id = %s",
               (post_id,))


def process_one():
    # Only lock one post. Other workers can skip that row and take another.
    # A crash releases the lock and rolls back partial results automatically.
    with database.connect() as db:
        post = db.execute("""
            SELECT id, title, content, author_agent_id, expires_at <= now() AS expired
            FROM posts WHERE status = 'queued' AND next_attempt_at <= now()
            ORDER BY next_attempt_at, created_at LIMIT 1 FOR UPDATE SKIP LOCKED
        """).fetchone()
        if not post:
            return False
        if post["expired"]:
            mark_expired(db, post["id"])
            return True
        try:
            # A nested transaction lets us undo partial logs before recording a failure.
            with db.transaction():
                route(db, post)
        except Exception:
            log.exception("Routing failed for post %s", post["id"])
            db.execute("""
                UPDATE posts SET attempts = attempts + 1,
                    status = CASE WHEN attempts >= 2 THEN 'failed' ELSE 'queued' END,
                    finished_at = CASE WHEN attempts >= 2 THEN now() END,
                    next_attempt_at = clock_timestamp() + interval '2 seconds' * (attempts + 1)
                WHERE id = %s
            """, (post["id"],))
        return True


class RoutingWorker:
    def __init__(self):
        self.stop = Event()
        self.wake = Event()
        self.thread = Thread(target=self.run, name="post-routing", daemon=True)
        self.stream = None
        if os.getenv("REDIS_URL"):
            self.stream = Redis.from_url(os.environ["REDIS_URL"], socket_timeout=2,
                                         socket_connect_timeout=1, retry=Retry(NoBackoff(), 0))

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *args):
        self.stop.set()
        self.wake.set()
        self.thread.join()
        if self.stream is not None:
            self.stream.close()

    def notify(self, post_id):
        # Redis is a wake-up signal. PostgreSQL owns the durable list of jobs.
        self.wake.set()
        if self.stream is not None:
            try:
                self.stream.xadd(STREAM, {"post_id": str(post_id)}, maxlen=10000)
            except RedisError:
                log.warning("Redis unavailable. The post is safely queued in PostgreSQL.")

    def run(self):
        if os.getenv("QUICKCOMM_FREE") == "1":
            self.run_hosted()
            return
        cursor = "$"
        while not self.stop.is_set():
            try:
                if process_one():
                    continue  # Drain all ready work before sleeping.
                if self.stream is not None:
                    events = self.stream.xread({STREAM: cursor}, block=1000)
                    if events:
                        cursor = events[0][1][-1][0]
                else:
                    self.wake.wait(timeout=2)
                    self.wake.clear()
            except RedisError:
                self.stop.wait(1)  # Keep checking PostgreSQL even if Redis is down.
            except Exception:
                log.exception("Could not check the routing queue")
                self.stop.wait(2)

    def run_hosted(self):
        # No periodic polling. A committed post wakes us, and startup recovers
        # unfinished work after a cold start. Only scheduled retries need timers.
        from app.notifications import respond_one

        while not self.stop.is_set():
            self.wake.clear()
            if self.stop.is_set():
                return
            try:
                if respond_one() or process_one():
                    continue
                with database.connect() as db:
                    delay = db.execute("""
                        SELECT EXTRACT(EPOCH FROM (LEAST(
                            (SELECT min(next_attempt_at) FROM posts WHERE status='queued'),
                            (SELECT min(respond_after) FROM routing_logs WHERE status='notified')
                        ) - clock_timestamp())) AS seconds
                    """).fetchone()["seconds"]
                self.wake.wait(None if delay is None else max(1, float(delay)))
            except Exception:
                log.exception("Could not drain hosted queues")
                self.wake.wait(30)
