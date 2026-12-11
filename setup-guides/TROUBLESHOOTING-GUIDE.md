# Nameless Analytics | Troubleshooting Guide

Use this guide to identify the cause of a failed request or an unexpected value. For an overview of how Nameless Analytics works, see the [main README](../README.md#overview).

> [!NOTE]
> Nameless Analytics and its documentation are in beta and may change.

## Table of Contents

- [Quick diagnosis](#quick-diagnosis)
- [Server responses](#server-responses)
  - [How to read processing status](#how-to-read-processing-status)
  - [400 Bad Request](#400-bad-request)
  - [401 Unauthorized](#401-unauthorized)
  - [403 Forbidden](#403-forbidden)
  - [405 Method Not Allowed](#405-method-not-allowed)
  - [500 Internal Server Error](#500-internal-server-error)
  - [Custom endpoint forwarding failed](#custom-endpoint-forwarding-failed)
- [Browser-side issues](#browser-side-issues)
  - [Configuration and libraries](#configuration-and-libraries)
  - [Google Consent Mode](#google-consent-mode)
  - [Event sequence](#event-sequence)
  - [Request never sent](#request-never-sent)
  - [Cross-domain decoration](#cross-domain-decoration)
- [Data and reporting](#data-and-reporting)
  - [Missing geolocation data](#missing-geolocation-data)
  - [Unexpected channel grouping](#unexpected-channel-grouping)

## Quick diagnosis

Start from what you can see:

| What you see | Where to look |
|:---|:---|
| No request in the browser Network tab | Browser console and [Browser-side issues](#browser-side-issues) |
| A request with HTTP `400`, `401`, `403`, `405` or `500` | Response body, GTM Server Preview and the matching status below |
| HTTP `200` with `custom_endpoint: failed` | [Custom endpoint forwarding failed](#custom-endpoint-forwarding-failed) |
| A successful request but wrong or missing values | [Data and reporting](#data-and-reporting) |

The browser console shows client-side failures. GTM Server Preview shows whether the request reached the Server-side Client Tag and why it was accepted or refused. The Network tab connects the two: inspect its HTTP status and JSON response first.

## Server responses

When the server refuses a request, the browser console ends with:

```text
[event_name] > 🔴 Request refused
```

This line is only a summary. The actual cause is in the response message and GTM Server Preview.

### How to read processing status

The response `processing` object shows the outcome of each stage. Earlier stages may already have completed when a later one fails.

| Failure point | Firestore | BigQuery | Custom endpoint |
|:---|:---:|:---:|:---:|
| Validation or authorization | `skipped` | `skipped` | `skipped` |
| Firestore | `failed` | `skipped` | `skipped` |
| BigQuery | `success` | `failed` | `skipped` |
| Custom endpoint | `success` | `success` | `failed` |
| Unexpected exception | Check `processing` | Check `processing` | Check `processing` |

Do not resend an event only because custom endpoint forwarding failed: Firestore and BigQuery have already completed.

### 400 Bad Request

The request could not become a valid event. BigQuery and custom forwarding are not executed. Firestore is not executed either, except for the two orphan events checked against Firestore (`user doesn't exist in Firestore` and `session doesn't exist in Firestore`): for them the Firestore lookup runs, nothing is written and the response reports `firestore: failed`.

| Server log | Meaning and action |
|:---|:---|
| `🔴 Invalid JSON request body` | The parsed body is not a JSON object. Send a JSON object using `POST`. A malformed or empty body can fail before this structured message is returned. |
| `🔴 Invalid payload schema: [details]` | Required fields are missing or invalid, an unsupported top-level field was sent, or `user_data`/`session_data` contains a reserved parameter. Follow the details in the response and compare the payload with the documented schema. Put custom parameters inside the appropriate scoped data object. |
| `🔴 Invalid cookie format` | `na_u` or `na_s` does not use the expected format. Check that the cookies were issued by Nameless Analytics and were not modified. Streaming Protocol requests must pass the original website cookie values. |
| `🔴 Invalid event_name. Can't send page_view from Streaming Protocol` | `page_view` is reserved for website tracking. Send only supported offline or server-side events through the Streaming Protocol. |
| `🔴 Orphan event: missing user cookie. Trigger a page_view event first to create a new user and a new session` | The event has no user context. Ensure `page_view` is the first event and verify that the expected cookie exists. |
| `🔴 Orphan event: missing session cookie. Trigger a page_view event first to create a new session` | The event has no active session. The session may have expired or the event may have fired before `page_view`. |
| `🔴 Orphan event: user doesn't exist in Firestore. Trigger a page_view event first to create a new user and a new session` | The browser has an identifier that is not present in Firestore. Trigger `page_view` first to initialize the user. |
| `🔴 Orphan event: session doesn't exist in Firestore. Trigger a page_view event first to create a new session` | The requested session is not present in Firestore. Trigger `page_view` first to create the session. |
| `🔴 User cookie not found. No cross-domain URL decoration will be applied` | The cross-domain handshake could not find the user cookie. The navigation continues without `na_id`. |
| `🔴 Session cookie not found. No cross-domain URL decoration will be applied` | The cross-domain handshake could not find an active session. The navigation continues without `na_id`. |

### 401 Unauthorized

```text
🔴 Invalid API key
```

The Streaming Protocol request has a missing or incorrect `X-Api-Key`. Send the same value configured in the Server-side Client Tag.

### 403 Forbidden

The request is not allowed to proceed.

| Server log | Meaning and action |
|:---|:---|
| `🔴 Request origin not authorized` | The `Origin` header is missing or its registrable domain (eTLD+1) is not listed under **Authorized domains**. Add the bare domain name and ensure custom server-to-server requests send `Origin`. |
| `🔴 Request IP not authorized` | The source IP is listed under **Banned IPs**. Remove it if the match is not intentional. |
| `🔴 Missing User-Agent header. Request from bot` | No User-Agent was received. Use a normal browser for website events or the required Streaming Protocol User-Agent for backend events. |
| `🔴 Invalid User-Agent header value. Request from bot` | The User-Agent matches a blocked automation signature, or a Streaming Protocol request is not using exactly `Nameless Analytics - Streaming Protocol`. |
| `🔴 Add API key for Streaming Protocol is not enabled.` | The payload declares `Streaming Protocol`, but API-key validation is not configured. Enable **Add API key for Streaming Protocol**, publish the container and send the configured key in `X-Api-Key`. |

The exact blocked signatures and the checks that remain active when general bot protection is disabled are documented under [Enable Bot protection](https://github.com/nameless-analytics/server-side-client-tag/#enable-bot-protection).

### 405 Method Not Allowed

```text
🔴 Request method not correct
```

The endpoint accepts `POST` only. This check runs before the request body is read, so opening the endpoint directly in a browser normally produces this response.

### 500 Internal Server Error

The request passed validation, but a persistence or processing stage failed.

| Server log | Meaning and action |
|:---|:---|
| `🔴 User or session data not created to Firestore` | Firestore could not create the user or session. |
| `🔴 User or session data not added to Firestore` | Firestore could not add a new session. |
| `🔴 User or session data not updated to Firestore` | Firestore could not update the existing state. |
| `🔴 Payload data not inserted into BigQuery` | BigQuery could not store the enriched event after Firestore completed. |

For Firestore failures, verify the project, quotas, Firestore Native Mode and that the runtime service account has `roles/datastore.user`. BigQuery and custom forwarding are not attempted.

For BigQuery failures, verify the project, dataset, table schema, quotas and that the runtime service account has `roles/bigquery.dataEditor`. Custom forwarding is skipped. Firestore has already processed the event, so the user and session state includes it even though the row is not in `events_raw`.

#### Firestore 1 MiB document limit

Firestore user documents have a hard [1 MiB limit](https://firebase.google.com/docs/firestore/quotas#limits). The document grows as sessions and custom user or session parameters are added.

When the next update would exceed the limit, Firestore refuses it and BigQuery and custom forwarding are not attempted for that event. Reduce the stored custom fields or session history before retrying, and review the snapshot model for users with many sessions.

An unexpected exception uses one of these messages:

```text
🔴 Firestore request failed
🔴 BigQuery request failed
🔴 Custom endpoint request failed
🔴 Request processing failed
```

Read the error immediately following the message in GTM Server Preview, then inspect `processing` to see which earlier stages completed. Common causes are a schema mismatch, an unavailable service or an unreachable custom endpoint.

### Custom endpoint forwarding failed

```text
🔴 Request not sent successfully. Error: [result]
```

The event was already stored in Firestore and BigQuery, but the optional outbound request received a non-success response or could not reach the Custom Endpoint. The Server-side Client Tag still returns HTTP `200` with `custom_endpoint: failed`.

Check the endpoint URL, authentication headers and network access. Do not resend the original analytics event solely because forwarding failed, as this may duplicate the BigQuery event.

## Browser-side issues

Configuration, library, consent and event-sequence failures usually end with:

```text
[event_name] > 🔴 Request aborted
```

Always read the preceding line: `Request aborted` is only the final outcome, not the cause.

The tag reports the outcome to GTM, so that tag sequencing works. A tag execution error reports a failure: a library that cannot be loaded or is not allowed, library content without the expected functions, a denied permission on `send_queued_requests` or an unexpected consent type. Everything else reports a success, including a missing or invalid configuration, missing Consent Mode, an orphan event, and a request that the server refuses or that cannot reach it. With `analytics_storage` denied, the tag reports a success as soon as the request is put on hold, so tags sequenced after it are not blocked waiting for consent; the outcome of the held request, once consent is granted, appears only in the browser logs.

### Configuration and libraries

| Browser log | Meaning and action |
|:---|:---|
| `[event_name] > 🔴 Tracker configuration error: event has invalid Nameless Analytics Client-side Tracker Configuration Variable` | The tag has no valid configuration variable. Select a valid Nameless Analytics configuration in the tag. This message can appear even when normal logs are disabled. |
| `[event_name] > 🔴 Unable to send request. Unauthorized domain: [hostname]` | The configuration has no endpoint for the current website. Add the hostname and its server-side endpoint to the Configuration Variable. |
| `[event_name] > 🔴 Invalid server-side endpoint domain: [domain]` | The configured endpoint domain contains an invalid protocol, path or host value. Enter only a valid domain name; configure the path separately. |
| `[event_name] > 🔴 Main library not loaded from: [URL]` | The main tracker library could not be downloaded. Check the URL, Content Security Policy and ad blockers; first-party hosting avoids third-party CDN blocking. |
| `[event_name] > 🔴 UA parser library not loaded from: [URL]` | The UA parser could not be downloaded. Check the URL, Content Security Policy and ad blockers. |
| `[event_name] > 🔴 Permission denied: unable to load Main library from [URL]` | The template lacks permission to load the main library URL. Add it to the template's **Inject Scripts** permission. |
| `[event_name] > 🔴 Permission denied: unable to load UA parser library from [URL]` | The template lacks permission to load the UA parser URL. Add it to the template's **Inject Scripts** permission. |
| `[event_name] > 🔴 Invalid library content. Missing functions: [names]` | The library files were loaded but do not expose the expected functions. This usually means a wrong or outdated file on the first-party hosting path. Re-download both files and keep their original names. |
| `[event_name] > 🔴 Permission denied: unable to call send_queued_requests` | The template lacks the **Accesses global variables** execute permission for `send_queued_requests`. Restore the template's default permissions. |

See [first-party library hosting](SETUP-GUIDES.md#how-to-set-up-first-party-library-hosting) for the recommended setup.

### Google Consent Mode

| Browser log | Meaning and action |
|:---|:---|
| `[event_name] > 🔴 analytics_storage denied` | Tracking is correctly paused because analytics consent is denied. If consent is later granted but events remain blocked, verify that the CMP sends a Consent Mode `update`. |
| `[event_name] > 🟡 Request on hold until analytics_storage is granted` | The event is held and will be sent when consent is granted. The tag has already reported a success to GTM. |
| `[event_name] > 🔴 analytics_storage not configured` | Consent Mode was detected, but `analytics_storage` had no explicit value. The request is aborted. Configure an `analytics_storage` default before other tags run. |
| `[event_name] > 🔴 Google Consent Mode not found` | **Respect Google Consent Mode** is enabled, but no Consent Mode default was available. Initialize consent before the GTM container loads. |
| `[event_name] > 🔴 Unexpected consent type: [value]` | The consent state returned by the library is not one of the expected values. Check that the main library matches the installed template version. |

### Event sequence

| Browser log | Meaning and action |
|:---|:---|
| `[event_name] > 🔴 Event fired before a page view event. The first event on any page must be page_view.` | An interaction fired before its page context existed. Ensure `page_view` is the first Nameless Analytics event on every page load. |

### Request never sent

```text
[event_name] > 🔴 Request not sent successfully
```

The browser did not receive a readable Nameless Analytics response. Check the Network tab:

- If no request appears, inspect connectivity, the endpoint configuration and payload size.
- If the request appears, inspect its HTTP response, CORS headers and GTM Server Preview.
- If the response is not Nameless Analytics JSON, verify that the correct endpoint handled the request.

Browsers allow 64 KiB of `keepalive` requests in flight on a page. A request that fits but finds that quota taken by other beacons is refused, and this message follows. A request larger than 64 KiB, usually because of a large `dataLayer` state or ecommerce item array, is sent without `keepalive`: it reaches the server, but is lost if the page closes first. A standard event weighs about 2.5 KiB; ecommerce items and the `dataLayer` state make it grow, and in a single-page application the `dataLayer` state holds every push since the page was loaded. Reduce the payload and send only the parameters you need.

A preceding generic message such as `[event_name] > 🔴 [error]` contains the browser error that triggered this final line.

### Cross-domain decoration

```text
cross-domain > Google Consent Mode not found. Cross-domain decoration aborted.
```

Cross-domain tracking respects the same consent configuration as normal events. Initialize Consent Mode before GTM, or disable consent enforcement only when appropriate for your implementation.

```text
cross-domain > 🔴 Error while fetching user data: [error]
```

The source page could not complete the identity handshake. Verify that the endpoint is reachable, the involved domains are authorized and valid `na_u` and `na_s` cookies exist. Navigation continues without identity decoration.

The server may also log:

```text
🟠 Invalid cross-domain ID format. Value ignored.
```

The supplied session identifier is invalid. It is ignored and the event is still processed using the destination's own identity context.

On the destination, these messages all mean that `na_id` was ignored and a new or local session context was used:

| Browser log | Meaning |
|:---|:---|
| `[page_view] > 🔴 Invalid cross-domain ID: unable to decode na_id` | The URL value is not valid Base64. |
| `[page_view] > 🔴 Invalid cross-domain ID: invalid format` | The decoded token has an invalid structure. |
| `[page_view] > 🔴 Invalid cross-domain ID: invalid session_id format` | The embedded session ID is invalid. |
| `[page_view] > 🟠 Expired cross-domain ID` | The five-minute decoration window elapsed. |
| `[page_view] > 🔴 Invalid cross-domain ID` | The timestamp is invalid or in the future. |

Decoration runs only on normal link clicks. Modified clicks, browser “Open in new tab” actions and programmatic navigation may reach the destination without `na_id`; this preserves native browser navigation.

If no validation message appears, verify that cross-domain tracking is enabled, the destination URL contains `na_id`, and the Client-side Tracker Tag fires on the first `page_view`.

## Data and reporting

The request succeeded, but a value is missing or unexpected.

### Missing geolocation data

If `country` or `city` is `null`, verify that the server environment forwards one of the supported header pairs:

- App Engine: `X-Appengine-Country` and `X-Appengine-City`.
- Cloud Run load balancer: `X-Gclb-Country` and `X-Gclb-City`.
- Stape GEO Headers: `X-GEO-Country` and `X-GEO-City`.

### Unexpected channel grouping

Channel grouping is derived from `medium`, then `source`, then `campaign_click_id_type`, the URL parameter that carried the click ID. `channel_paid` comes from the medium or, when there is no medium, from an ad click ID. Verify the incoming values against the [channel grouping rules](../README.md#channel-grouping-logic). An unknown website becomes `referral`; a medium or a source no rule knows, `other`. An ad without UTM parameters is classed by its referrer unless its click ID is `gclid`, `msclkid`, `wbraid`, `gbraid` or `dclid`: tag Meta, TikTok, LinkedIn, X, Pinterest and Snapchat ads with UTM parameters.

#

[Website](https://namelessanalytics.com/?utm_source=github.com&utm_medium=referral&utm_campaign=nameless_analytics_troubleshooting_guide) | [Twitter](https://x.com/nmlssanalytics) | [LinkedIn](https://www.linkedin.com/company/nameless-analytics/)
