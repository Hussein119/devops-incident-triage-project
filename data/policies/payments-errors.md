# Runbook: payment errors

## Symptoms
More than 2% of payment requests fail with 5xx.

## Checks
Look for "provider timeout" in the payments logs. Check the provider status page.

## Fix
Provider timeouts are not fixed by restarting. Open an incident with the provider and switch traffic to the backup provider.
