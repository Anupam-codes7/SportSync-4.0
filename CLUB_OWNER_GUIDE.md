# SportSync club owner guide

1. Open **For clubs** and select **Register your club**. Sign in with your existing SportSync account or create one and verify your email. For Google-only accounts, add a password in **Account → Security** before submitting. The existing policy requires password sign-in for privileged accounts.
2. Open **Your clubs**, start an application and save as you go. Enter the legal business and owner information, then provide the public profile, contact details, address and venue timezone. Use the searchable live catalogue to pick sports.
3. Add each facility, select its sports and enter weekly hours, capacity and slot duration. Add any known closures, maintenance dates or special hours for the venue’s local calendar. Publish at least one facility in the proposed inventory. Save before adding genuine facility photos. Any SportSync fallback illustration is labelled.
4. Preview the profile and facilities, then submit. You can reopen a draft or address a request for changes from **Your clubs**.
5. A separate platform administrator opens **Club review**, checks ownership and facilities, and confirms their password to approve, reject or request changes. Approval creates the venue and grants the applicant its administrator role. Sign back in with your password to open the approved workspace.

## Manage an approved club

Use **Club workspace** to maintain the public profile, sports, facility inventory, photos and availability. Changes that conflict with existing commitments are rejected. The workspace shows upcoming reservations and links to venue-scoped events, coaching, training, equipment, membership orders and reports. Disabling a facility or suspending a club preserves reservation history.

Under **Staff**, enter the verified email of an existing SportSync account with a password. Confirm your own password to grant or revoke a receptionist, coach or sales executive role. These grants apply only to this venue. Platform privileges and club ownership cannot be assigned here.

Athletes can search **Clubs** by name, city, locality, sport and facility type. From a public club profile they can inspect facility hours and use **Check availability** to book through the existing free reservation flow.

## Local demonstration

In an approved workspace, open **Overview** and choose **Cancel reservation** next to an eligible booking. Review the reservation reference and facility, enter a reason and confirm. The existing cutoff applies. SportSync retains the booking record, releases the slot and shows the reason in the athlete’s booking history. Only the authorized club owner can make this change.

Open **Memberships** to publish monthly or annual INR terms, enter a price in paise and configure benefits. Choose an existing plan to publish a replacement version or deactivate future offers. Existing purchases retain their original terms and validity dates. Existing offline checkout rules still determine whether an offer can be purchased.

Open `http://127.0.0.1:4192/clubs` and search for **Demo Deccan Racquet Club** or **Demo Lakeside Sports Club** while the Phase 11 preview is running. Both are synthetic MySQL records. Try the signup and application flow from `/for-clubs` with your own local verified account. Platform approval requires a different administrator.

Each approved club represents one venue. Independent branches, invitation delivery, ownership transfers, independent membership plan authoring, new payments and an owner-specific booking cancellation workflow are outside the delivered scope. Legal ownership fields stay on the reviewed application. Verified legal contact and ownership changes require a separate platform-assisted process. Private workflows retain the existing local release gate.
