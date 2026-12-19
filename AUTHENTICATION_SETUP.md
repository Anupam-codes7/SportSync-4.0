# SportSync authentication setup

## What runs today

React renders the official Google Identity Services button when Django publishes the public Web client ID for the current local host. The button requests a Google ID token through a JavaScript credential callback. SportSync first creates a short-lived one-time nonce bound to the browser’s Django session and the intended action. The DRF sign-in endpoint calls the existing CSRF-protected Google identity service, which verifies the token via google-auth and Google’s public certificates. It checks issuer, audience, time claims, verified email, subject and nonce. [Google backend verification guide](https://developers.google.com/identity/sign-in/web/backend-auth)

The verified subject identifies the MySQL `ExternalIdentity` row. A new customer gets one ordinary verified user record and an external identity in a transaction. The user record is the existing account profile. Valid optional given and family names initialise new profiles. Provider email or profile changes do not replace existing account details. Google accounts whose verified mailbox is outside Gmail or a Google Workspace hosted domain go through the existing separate mailbox proof. An existing password account must sign in and use **Account → Security** with fresh password proof to link Google. Google sign-in is unavailable for privileged accounts.

Google and password sign-in both establish the existing Django session. Verified accounts also receive a short-lived application access JWT and a longer-lived refresh JWT in an HttpOnly, SameSite Strict cookie. React keeps the access token in memory. On reload the existing session endpoint supplies CSRF state, and the first private request obtains a fresh access token. The client shares a refresh operation among requests, serializes refreshes across tabs when Web Locks are available and retries a failed access request once.

Each grant stores a fingerprint of the current refresh identifier, the bound session and credential state. Rotation locks the MySQL row and replaces that fingerprint. A losing replay receives 409 and leaves the winning cookie alone. Logout deletes the grant and clears the cookie. Existing access JWTs tied to that grant fail on their next request. Credential changes invalidate prior grants. Customer bearer clients can read scoped resources. Privileged access and all mutations retain the existing browser session and applicable CSRF, role, ownership and fresh-proof checks.

## Configuration

Use the [beginner activation guide](AUTH.md) to create a Google Web client and set `SPORTSYNC_GOOGLE_DEV_CLIENT_ID`. The Phase 12 preview is `http://127.0.0.1:4174`. The authorize-and-test instructions cover the equivalent localhost address separately. The popup uses the public Web client ID. Production OAuth and private identity remain gated. [Deployment gates](DEPLOYMENT.md)

If login is unconfigured, check that Django was restarted and that the browser host is listed in `SPORTSYNC_GOOGLE_LOCAL_HOSTS`. Check the authorized JavaScript origin in Google Cloud when a popup reports an origin mismatch. Use the local file mailbox for SportSync email proofs.

The local mail backend writes verification and recovery messages under the ignored `.runtime/identity-mail` directory. Automated identity tests exercise registration, verification, reset, email changes, proof expiry and mail failure using controlled test messages. The genuine Google popup and external mailbox delivery require user-supplied provider configuration and a separate live check.
