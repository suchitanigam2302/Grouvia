# Put Grouvia online for free

Three free accounts work together. None of them needs a credit card for these plans at the time of writing.

| Service | What it does | Why this one |
|---|---|---|
| [Render](https://render.com) | Runs the app from GitHub | It reads `render.yaml` and builds our `Dockerfile`. |
| [Neon](https://neon.com) | PostgreSQL with pgvector | The free database of Render is deleted after 30 days. Neon's free plan does not expire. |
| [Brevo](https://www.brevo.com) | Sends the emails | Free Render services cannot use Gmail's email ports 465 and 587. Brevo also offers port 2525. |

## 1. Database (Neon)

1. Log in with GitHub or Google and create a project named `grouvia`. Choose the region closest to Singapore.
2. Click **Connect**, turn **Connection pooling** off, and copy the address. It starts with `postgresql://`.

This address contains the password. Paste it only into Render.

## 2. Emails (Brevo)

1. Create an account with the Gmail address that should send the emails.
2. Under **Senders**, check that this address is verified.
3. Under **SMTP & API**, open **SMTP** and create an **SMTP key**. Note the **login** shown there and the key.

The login is not your Gmail address, and the key is not your Gmail app password.

## 3. App (Render)

1. Log in with GitHub. Choose **New > Blueprint** and select the `Grouvia` repository.
2. Render reads `render.yaml` and asks for these values:

| Name | Value |
|---|---|
| `POSTGRES_URL` | The address from Neon |
| `GEMINI_API_KEY` | Your Gemini key |
| `GOOGLE_CLIENT_ID` | Your client ID, which ends with `.apps.googleusercontent.com` |
| `SMTP_USERNAME` | The login from Brevo |
| `SMTP_PASSWORD` | The SMTP key from Brevo |
| `SMTP_FROM` | `Grouvia <your verified address>` |

3. Click **Apply**. The first build takes several minutes. The app creates its tables by itself.
4. Render shows the address, for example `https://grouvia.onrender.com`. Links in emails use it automatically.

`JWT_SECRET` is created by Render. Never copy the one from your computer.

## 4. Google login

In the [Google Cloud console](https://console.cloud.google.com/auth/clients), add the Render address, without a `/` at the
end, to **Authorized JavaScript origins**. Under **Audience**, publish the app, so that everybody can log in and not only test
users.

## 5. Check it

Register, invite a second address of your own, open the link on your phone and join.

## Good to know

- **The first visit is slow.** Render stops a free app after 15 minutes without visitors, and starting takes about a
  minute. Open the page before you show it to somebody.
- **A new version goes online after each push to `main`,** when all GitHub checks have passed.
- The limits in `backend/app/core/limits.py` protect logins, invitations and the Gemini quota. They restart with the app.
  Registration does not verify emails, so do not store anything important here.

## Common errors

| Problem | Fix |
|---|---|
| `Set POSTGRES_USER, ... or only POSTGRES_URL` in the log | `POSTGRES_URL` is empty. |
| `password authentication failed` | Copy the address from Neon again, with the password visible. |
| "The invitation could not be sent" | Use Brevo's login and SMTP key, and a verified address in `SMTP_FROM`. |
| "The given origin is not allowed" | Add the exact Render address in the Google console and wait some minutes. |
| No Google button | `GOOGLE_CLIENT_ID` is missing or is the client secret. |
| Emails arrive in spam | Normal for a Gmail sender without an own domain. Ask friends to look there. |
