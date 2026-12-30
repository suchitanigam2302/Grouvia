# Google login, forgotten passwords and invitations

**Goal:** members can log in with Google, and can choose a new password when they forget the old one. Friends without an account can be invited by email.

## Set up Google login

1. Open the [Google Cloud console](https://console.cloud.google.com/auth/clients) and create a project.
2. Fill in the consent screen: app name, your email, audience **External**.
3. Create a client of type **Web application**.
4. Under **Authorized JavaScript origins**, add `http://localhost` and `http://localhost:5174`. After a deployment, add
   its `https://` address. No redirect URI is needed.
5. Copy the client ID into `.env` as `GOOGLE_CLIENT_ID=...` and restart the API.

While the consent screen is in testing mode, only the test users you add there may be able to log in. The client ID is
public. This method needs no client secret, so do not store one.

## Set up emails

`docker compose up -d` starts [Mailpit](https://mailpit.axllent.org/), a test inbox at http://localhost:8035. It shows
every email and sends none to the real address. For real emails, change the `SMTP_*` values in `.env`. For Gmail:

```
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_SECURITY=starttls
SMTP_USERNAME=you@gmail.com
SMTP_PASSWORD=an app password, not your normal password
SMTP_FROM=you@gmail.com
```

## How Google login works

1. Google's button gives the browser an **ID token**: a JWT signed by Google with the person's ID, email and name.
2. The browser sends it to `POST /auth/google`.
3. `app/core/google.py` checks the signature, the expiry, the issuer and the **audience**. The audience must be our client
   ID. Otherwise a token that somebody gave to another website would work here.
4. We find the member by Google's account ID, not by email, because an email address can change.
5. The member gets the same login token as after a password login. The rest of the app does not notice a difference.

**When the email already has a password account,** we ask for that password once. Registration does not check emails, so
a stranger could register your address first. If Google login connected silently, both of you would use one account.
After a password reset the email is proven, so a Gmail account connects directly.

## How the password reset works

1. `POST /auth/forgot-password` always gives the same answer, and the work happens in the background. Nobody can use it to
   find out who is registered. Each member gets at most one email per minute.
2. The link contains a signed token that is valid for 30 minutes. It stands after the `#`, which browsers never send to a
   server, so it does not appear in logs.
3. The token contains the member's `session_version`. Saving the new password raises that number. This makes the link
   work once and ends all older logins, also those of a thief.

## How invitations work

1. The group owner adds an email address. A registered friend joins directly and gets an email with the news.
2. Anyone else gets an email with a link. The group page shows them as *Invited* until they join, and the owner can cancel.
3. The link opens `/invite`, where the friend registers or logs in, and then joins. It works once, for 7 days.

**Why does registering with the invited address not add the friend automatically?** Registration does not check emails.
A stranger could register your friend's address and see the group. Only the link proves who received the email.

Limits against misuse: one email per minute for each address, and 20 open invitations per group. A public service also
needs a daily limit for each member.

**The link starts with `APP_URL`.** With `http://localhost:5174` it opens only on your own computer. Friends can use it
after you deploy the app and set `APP_URL` to its public address.

## Why these choices

| Choice | Alternative and why not |
|---|---|
| ID token from Google's button | The redirect flow needs a client secret and is for apps that read Google data, such as a calendar. |
| A version number in the token | A table of reset tokens also works, but needs extra cleanup and does not end old logins. |
| SMTP with Python's `smtplib` | A provider's own library ties the project to one company. |
| Address from `APP_URL` | The `Host` header of a request can be faked, and then the link would lead to an attacker's site. |

## What was tested

Backend tests cover forged, expired and foreign tokens, connecting accounts, used and expired links, and old logins.
Two browser tests go through both flows. They use a stand-in for Google that signs with its own key, so **the
real Google button needs a manual check after you set a client ID**. Emails were tested with Mailpit, not with a real provider.

## Common errors

| Problem | Fix |
|---|---|
| No Google button | `GOOGLE_CLIENT_ID` is empty, the API was not restarted, or the value is wrong. It must end with `.apps.googleusercontent.com`. A value that starts with `GOCSPX-` is the client secret. |
| "The given origin is not allowed" in the browser console | Add the exact address, with port, as an authorized JavaScript origin. Changes can take some minutes. |
| An invitation arrived, but the link does not open | `APP_URL` is still `localhost`. See above. |
| "The invitation could not be sent" | Check the `SMTP_*` values. Gmail needs an app password. The API log has the reason. |
| No email | Look at http://localhost:8035 and in the API log. Wait one minute before you ask again. |
| `column users.google_id does not exist` | Run `uv run alembic upgrade head`. |
| `port is already allocated` for the `mail` service | Change its ports in `docker-compose.yml`, and `SMTP_PORT` in `.env`. |

## Interview questions

**Why must the server check the token when Google already did?**
The browser belongs to the user, who can send anything. Only the signature proves that the content came from Google.

**How can a link work only once without a table?**
It contains a version number that changes when the password changes. Afterwards the numbers do not match.

**Why is the answer the same for an unknown email?**
Otherwise anyone could test addresses and learn who uses the app.
