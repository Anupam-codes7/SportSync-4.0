# Activate Google Sign-In in SportSync

Use the [production identity report](docs/PHASE_12_5_8B_1_PRODUCTION_AUTH.md) for the separately gated hosted configuration. The setup below covers local development.

The Google button sends a short-lived Google ID token to your Django server. Django verifies that token and signs the user into SportSync. You need a **Web client ID** from Google. This flow uses a popup and a JavaScript credential callback. It does not use a Google redirect URL or client secret.

## A. Set up Google Cloud Console

1. Open [Google Cloud Console](https://console.cloud.google.com/).
2. Sign in with the Google account that will manage this configuration.
3. Use the project selector at the top to choose a project or create one for SportSync.
4. Open **Google Auth Platform** in the project.
5. Under **Branding**, enter the app name and a user support email.
6. Complete the consent configuration, including the developer contact information Google requests.
7. Open **Audience**. Choose the audience that matches who will test the app. Use **External** for personal Google accounts. **Internal** is for eligible Workspace organizations.
8. When the app is in testing and Google requests test users, add the Google accounts you will use.
9. Open **Clients**.
10. Select **Create client** to make an OAuth 2.0 client ID.
11. Choose **Web application** and name the client for local SportSync.
12. Under **Authorized JavaScript origins**, add the exact origin used for the preview. Phase 12 uses `http://127.0.0.1:4174`. The equivalent `http://localhost:4174` is a separate origin and must be authorized separately if used. Register the origin with no path or trailing slash, and include its matching host and port in `SPORTSYNC_GOOGLE_LOCAL_HOSTS`.
13. Leave **Authorized redirect URIs** empty for this implementation.
14. Save the client.
15. Copy the value labelled **Client ID**. The Web client ID is public. Keep any separate secret Google displays private.
16. Put the ID into `SPORTSYNC_GOOGLE_DEV_CLIENT_ID` in `backend/.env`, then restart Django. [Google’s current setup guide](https://developers.google.com/identity/gsi/web/guides/get-google-api-clientid)

## B. Understand the credentials

The Web client ID identifies this application to Google and determines which ID tokens Django accepts. Django’s secret protects the application’s signed state. MySQL uses a database name, user, password, host and port. Keep Django and database secrets on the backend. Do not place them in a Vite variable, on GitHub or in a message.

For a new independently configured environment, generate a strong Django key in a private local terminal and store it in backend configuration.

```powershell
.venv/Scripts/python.exe -c "import secrets; print(secrets.token_urlsafe(64))"
```

The isolated MySQL launcher already sets a generated development Django secret and the database profile.

## C. Understand addresses

| Address | Use |
| --- | --- |
| `http://127.0.0.1:4174` | Phase 12 local frontend preview. Authorize this exact origin for GIS if the provider accepts it. |
| `http://localhost:4174` | Alternate local hostname for GIS. Authorize separately and use the same hostname throughout the browser session. |
| `http://localhost:4190` | Phase 09 verification preview when configured on that host |
| `http://127.0.0.1:8004` | Default local Django listener reached by the Vite proxy |
| `http://127.0.0.1:8020` | Django listener used by the Phase 09 verification preview |
| `https://sports.example.com` | Example future production frontend and same-origin API address |

An origin is the scheme, hostname and port. `localhost` and `127.0.0.1` are different origins. Ports 4174 and 4190 also differ. Google receives the frontend origin. It does not receive the private Django proxy target. SportSync’s `POST /api/auth/google/` is a first-party API. Google never redirects to it. Create a separate Web client for an approved production origin and keep the release gates in place. [Popup and credential callback reference](https://developers.google.com/identity/gsi/web/reference/js-reference)

## D. Configure the file and restart

From the repository root, copy the root example only when the backend file is absent.

```powershell
if (-not (Test-Path -LiteralPath backend/.env)) {
    Copy-Item -LiteralPath .env.example -Destination backend/.env
}
```

The complete placeholder template is [.env.example](.env.example). Edit one `SPORTSYNC_NAME=value` per line. Uncomment only assignments you need. Use a blank value for settings you do not use and keep comments on their own lines. Your process environment takes precedence over the file. The local launcher also supports `tools/start_identity.ps1 -ConfigureGoogle`, which saves a public Web client ID in ignored `.runtime` configuration. Remove an obsolete override by updating the configuration that actually sets it.

Restart Django using the existing workflow. These examples use the default localhost frontend and backend port. If those ports already have working servers, restart the intended processes instead of opening extra instances.

```powershell
# Backend terminal, at the repository root
powershell -File tools/start_identity.ps1
# Frontend terminal, from the frontend directory
npm run build
npm run preview -- --port 4174
```

Use `SPORTSYNC_GOOGLE_LOCAL_HOSTS=localhost:4174,localhost:4175,localhost:4190` if you want the 4190 preview enabled. No frontend rebuild is required just to change a Google client ID. Visit the login page at the authorized origin and look for Google’s official button. Avoid printing the entire session response while troubleshooting, since it also contains a CSRF value.

## E. Google login activation checklist

- [ ] Select a Google Cloud project, set Branding and Audience, and add required test users.
- [ ] Create the Web client and add the exact local JavaScript origins. Leave redirect URIs blank for this popup.
- [ ] Configure the client ID and restart Django. Confirm the existing MySQL profile is connected.
- [ ] Open the local login screen and sign in with a genuine Google test account.
- [ ] Verify new registration, existing linked sign-in and the account-link conflict workflow.
- [ ] Verify the application’s private requests, browser reload, refresh and logout for that account.
- [ ] For a separately approved public release, configure the production origin and client, complete launch gates and verify Google there.

## F. Troubleshooting

| Problem | What to check |
| --- | --- |
| Origin mismatch, invalid ID or button absent | Use the exact frontend scheme, host and port. Use a **Web application** client. Confirm its ID reached Django and the host is on the local list. Reload the page after restarting Django. |
| Error 400 `redirect_uri_mismatch` | SportSync’s popup has no redirect URI. Confirm you are on the SportSync GIS button and using its Web client rather than a separate redirect app. |
| Error 403 `access_denied` | Check the audience, consent settings and test-user list. An account outside the authorized audience cannot sign in. |
| Invalid, expired or wrong-audience Google token | Reload for a fresh five-minute SportSync challenge. Check the configured client ID, authorized origin and server clock. Never reuse an identity response from a different client or copy one into a shell. |
| Unverified email | Verify the mailbox with Google. For a verified address outside Gmail or covered Workspace hosting, also finish SportSync’s mailbox proof. Local proofs appear in the isolated file mailbox. |
| Existing email or identity conflict | Sign into the existing SportSync account with its own credentials. In **Account → Security**, use fresh password proof before linking. A Google identity already linked elsewhere cannot be linked again. |
| CORS or CSRF | Open the frontend origin and let Vite proxy `/api/`. Use the current CSRF value and session. Avoid calling the private backend port directly from browser JavaScript. |
| Database connection refused or credential error | Run `.venv/Scripts/python.exe tools/local_mysql.py verify`. Use the isolated listener at 33084 for this project or verify all five separately provisioned MySQL variables. |
| JWT expired or refresh rejected | Reopen the page or sign in again. A valid browser session ordinarily refreshes access automatically. Expired, revoked and replayed refresh tokens cannot restore access. |
| File changes are ignored | Check that the file is `backend/.env`, then restart Django. Check process environment and the existing launcher override when the old value persists. |

See the [Google backend verification guide](https://developers.google.com/identity/sign-in/web/backend-auth), [Django deployment checklist](https://docs.djangoproject.com/en/6.0/howto/deployment/checklist/), [DRF authentication](https://www.django-rest-framework.org/api-guide/authentication/) and the [PyJWT documentation](https://pyjwt.readthedocs.io/en/stable/) for the library used here.

## Credentials I Need to Configure Manually

| Credential | Variable | Where to get it | Exact location | Required | Environment |
| --- | --- | --- | --- | --- | --- |
| Google Web client ID | `SPORTSYNC_GOOGLE_DEV_CLIENT_ID` | Google Auth Platform → Clients | `backend/.env` or the existing local launcher | Required for local Google login | Development |
| Google production Web client ID | `SPORTSYNC_GOOGLE_PROD_CLIENT_ID` | Separate approved Google Web client | Future deployment secret configuration | Activation remains gated | Production |
| Google client secret | None | Google may display one | No file | Not used by the popup | Both |
| Django secret key | `SPORTSYNC_SECRET_KEY` | Generate locally or use the isolated helper | `backend/.env` or deployment environment | Helper supplies local instance key. Required separately for production. | Both |
| Database name, user and password | `SPORTSYNC_DB_NAME`, `SPORTSYNC_DB_USER`, `SPORTSYNC_DB_PASSWORD` | Database owner | `backend/.env` or deployment environment | Required for a separately provisioned database | Both |
| Database host and port | `SPORTSYNC_DB_HOST`, `SPORTSYNC_DB_PORT` | Database owner | `backend/.env` or deployment environment | Required for a separately provisioned database | Both |
| Independent JWT signing secret | `SPORTSYNC_JWT_SIGNING_KEY` | Generate a separate strong secret | Backend configuration only | Optional. Django derives a separate-purpose signing key when omitted. | Both |

For the isolated local workflow, the only new credential to supply is the public Web client ID. The browser origin must be authorized in Google Cloud and recognized by Django.
