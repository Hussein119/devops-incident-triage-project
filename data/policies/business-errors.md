# Runbook: business errors

## Card declined
A card decline is a business error, not an outage. Ask the customer to use another card or another payment method. Do not restart payments.

## Insufficient funds
The customer does not have enough balance. Ask them to top up or choose another payment method. Do not retry the same charge automatically.

## Duplicate payment
Check whether the first payment already succeeded. If it did, do not charge again. Refund or void the duplicate only after a person confirms it.

## Invalid amount
Reject the request and ask the caller to send a positive amount in EGP. This is a client error, not a service failure.

## Order not payable
The order is not in a payable state, for example it is already paid or cancelled. Check the order status and do not retry payment until the order can accept it.
