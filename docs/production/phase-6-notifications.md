# Phase 6 - Notifications and Patient Communication

## Existing implementation

The backend has durable notification and retry records, consent gates, idempotency, audit logging, and mock/SMS/WhatsApp/email channel abstractions.

The mock notification provider now explicitly fails and reports "no external notification gateway is configured" rather than claiming successful external delivery.

## Delivery states

The model preserves:

- QUEUED
- SENT
- DELIVERED
- FAILED

`SENT` is reserved for an accepted live provider delivery; mock delivery is `FAILED`.

## Preserved workflows

- Appointment confirmation
- Appointment reschedule/cancellation
- Preparation reminder
- Escalation callback
- Queue alert

## Requirements still external

- WhatsApp Business/Meta approval and templates
- SMS provider credentials
- Email provider credentials
- Explicit patient consent and preference management
- Webhook delivery-status tracking
- Approved template registry

## Status

- Notification domain and mock adapter: **IMPLEMENTED AND TESTED LOCALLY**
- Live WhatsApp/SMS/email: **REQUIRES EXTERNAL DEPENDENCY**
- Real patient messages: **NOT SENT / NOT AUTHORIZED**
