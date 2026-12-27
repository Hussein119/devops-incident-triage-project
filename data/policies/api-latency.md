# Runbook: API latency

## Symptoms
p95 latency above 800 ms for more than 5 minutes on the api service.

## Checks
Look for "connection pool exhausted" in the api logs, and check database CPU.

## Fix
If the pool is exhausted, scale the api to 2 more replicas. Restart only if scaling does not help within 10 minutes.
