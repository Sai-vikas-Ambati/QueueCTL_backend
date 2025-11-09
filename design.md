Schema: jobs table columns id,command,state,attempts,max_retries,priority,created_at,updated_at,next_run_at,worker_id,last_error
Claim: SELECT candidate then UPDATE in a BEGIN IMMEDIATE transaction
Backoff: delay = base^attempts capped by max_backoff_seconds
Stuck jobs: reaper resets processing jobs older than reaper_threshold_seconds to pending
