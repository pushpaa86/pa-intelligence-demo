# Switching on the Connect buttons

The owner of the app registers it **once** with Google and once with Meta. After that, every business only presses **Connect** and signs in.

Registering is free. Keep the secrets only in Codespaces secrets or the host's settings, never in a chat, a file or a screenshot.

The return address to register, in both places, is the office's own address followed by `/api/connect/callback`. It must match exactly. For a private codespace that is `https://<codespace name>-5173.app.github.dev/api/connect/callback`.

## Google: YouTube, Google reviews and website visits

1. Open console.cloud.google.com and make a project called `PA Intelligence`.
2. In **APIs & Services > Library**, enable: YouTube Data API v3, YouTube Analytics API, Google Analytics Data API, Google Analytics Admin API.
3. Set up the consent screen as **External**. While testing, add your own Google address as a test user.
4. In **Credentials**, create an **OAuth client ID** of type **Web application** and add the return address.
5. Save the two values as `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET`.
6. For reviews, also ask for access to the Google Business Profile APIs (developers.google.com/my-business/content/prereqs). Once Google approves, enable My Business Account Management, My Business Business Information and Google My Business.

While the consent screen is in testing, Google ends each permission after 7 days, so people have to connect again. That stops once the app is published and checked.

## Meta: Instagram

1. Open developers.facebook.com and make a **Business** app.
2. Add **Instagram**, then **API setup with Instagram login**, with the permissions `instagram_business_basic` and `instagram_business_manage_insights`.
3. Under business login, add the return address. Add your own Instagram account as a tester and accept the invitation in Instagram.
4. Save the Instagram app ID and secret as `INSTAGRAM_APP_ID` and `INSTAGRAM_APP_SECRET`.

Your own account works after this. Other businesses' accounts need Meta's App Review and Business Verification first.

## Company databases

Nothing to register. The business's IT person makes a **read-only** login for a PostgreSQL or MySQL (MariaDB) database, allows our server through the firewall and switches on SSL. Then press **Connect**, sign in, and choose one table.

- Only weekly totals are asked for. Columns that look personal (names, emails, phones, addresses, cards) are not offered.
- The login is locked with `CONNECT_KEY` if it is set, or with a key the app makes in `backend/connect.key`. Keep that file out of GitHub and backups. Without it, people have to connect again.
- Addresses inside a private network are refused. Set `CONNECT_PRIVATE_DATABASES=1` only when the app runs on the company's own server; SSL is then used if the database offers it.
- SQL Server is not supported yet.

## What to add next, and why

Chosen from what UK small businesses use (checked January 2027):

1. **Square tills**: recommended for shops, cafes and restaurants, and its developer tools include a free test area.
2. **Google Sheets**: for any business whose system can only export.
3. **Xero and QuickBooks**: both common in the UK. Xero is free for up to 5 connected businesses, then paid.
4. **Salon bookings**: Fresha gives figures only through a paid add-on, and Booksy needs a partner agreement. File upload until then.

## Rules the app follows

- It only reads. Google's permission for reviews also allows replies, because Google has no read-only version. The app has no code that replies.
- Permissions are kept locked in the database and are not in backups. Changing a secret ends every connection made with it.
- Posts and reviews that could not be read again for 30 days are deleted. Disconnecting deletes them straight away.
- Google's Business Profile rules limit how review text may be stored and combined. Describe Bhavna's work in the access request, and do not offer reviews to customers until Google agrees to it.
- Reviews are read every hour, and the rest every six hours, only while the app is running.
