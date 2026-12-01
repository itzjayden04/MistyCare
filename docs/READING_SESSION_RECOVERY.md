# Reading session recovery

The dashboard stores only the selected reading session ID in browser `sessionStorage`, scoped to the current tab. After a page reload and authenticated reconnect, it asks the local API for the session summary and restores selection only when the backend still reports the session as active. The bearer token, reading text and discussion content are not written to browser storage.

Ending the reading session or disconnecting clears the stored ID. If the backend cannot verify the ID, the dashboard keeps it selected for that tab and reports that verification failed; a user can start a new reading session to replace it. The stored ID is not a credential and all session routes remain bearer-authenticated.
