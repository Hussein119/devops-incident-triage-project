# Runbook: disk full

## Symptoms
Disk usage above 90% on any worker.

## Checks
Look for "no space left on device" in the worker logs.

## Fix
Run the log cleanup job. Restarting a worker loses jobs in progress and is a last resort.
