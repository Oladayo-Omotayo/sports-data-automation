# How the API endpoints were found (API inspection notes)

Many sports websites do not publish API documentation, yet their pages are
powered by JSON endpoints. This note records the standard, legitimate
workflow used to inspect and verify the endpoints this project relies on —
the same workflow used with browser developer tools or Postman/Insomnia
when assessing a new data source for a client.

## 1. Start from the public documentation and terms

OpenLigaDB is a free, public sports-data service with documented endpoints
at <https://api.openligadb.de>. Before writing any code: confirm the data
is offered for reuse, note any attribution requirement, and check whether
an API key or registration is required (here: none).

## 2. Inspect what the website itself requests

For an undocumented source, the equivalent steps are:

1. Open the public page in a browser, then open Developer Tools
   (F12) and select the **Network** tab.
2. Reload the page and filter to **Fetch/XHR**. Each row is a request the
   page made to its own backend.
3. Click a request to see its URL, method, status code, request/response
   headers and a preview of the JSON payload. Look for the request whose
   response contains the data shown on the page (fixtures, scores, table).
4. Note the URL pattern — typically `/getmatchdata/{league}/{season}` —
   and which parts vary. That pattern is the API contract you code against.

Only requests the public page makes for a normal visitor are in scope.
Endpoints behind a login, paywall or other access control are not.

## 3. Replay and probe in Postman / Insomnia

1. Recreate the request in Postman or Insomnia and confirm it returns the
   same JSON outside the browser.
2. Vary one parameter at a time (league shortcut, season year) and record
   how the response changes; check error behaviour for an invalid season.
3. Save the working requests as a collection so the contract is testable
   and shareable with the team.

## 4. Verify the payload shape before coding

For this project the two verified endpoints are:

| Endpoint | Returns |
|---|---|
| `GET /getmatchdata/bl1/2025` | 306 Bundesliga 2025/26 matches: teams, kickoff times, matchday, half-time and full-time result objects, goals |
| `GET /getbltable/bl1/2025` | Official 18-team league table: played, won/drawn/lost, goals, goal difference, points |

Key observations that shaped the code:

- Each match carries **two** result objects — half-time
  (`resultTypeKind: "HalfTime"`) and full-time (`"After90Minutes"`).
  Only the full-time score counts towards the table; mixing them up is
  exactly the kind of silent bug the reconciliation step exists to catch.
- Team identity is stable via `teamId`, so joins use IDs, not names.
- The official table endpoint makes an independent reconciliation check
  possible: recompute the table from results, then compare every column.

## 5. Automate politely

Once the contract is understood: cache responses, space requests out,
retry only transient failures with backoff, identify your client with a
descriptive User-Agent, and log what you fetched. That is implemented in
`src/sports_data/client.py`.
