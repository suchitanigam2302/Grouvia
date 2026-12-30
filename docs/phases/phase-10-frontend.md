# Phase 10: React frontend

**Goal:** the whole project works in the browser: register, tell your agent what you like, watch the agents
negotiate, and approve the result as a group.

## The concept

```
browser ─ /api/trips/7 ─> Vite dev server ─ /trips/7 ─> FastAPI
   │
 React component = function(data) → what you see
```

React builds the page from **components**. A component is a function that receives data and returns what to show.
When the data changes, React updates only the parts that differ.

The frontend contains **no business rules**. It does not calculate scores or decide about consensus. It shows what the
API returns, and the API checks every request again, because anyone can change code in their own browser.

## Pages

| Page | Path | API |
|---|---|---|
| Login, Register | `/login`, `/register` | `/auth/...` |
| Dashboard | `/` | `/groups`, `/groups/{id}/trips` |
| Create group, group members | `/groups/new`, `/groups/{id}` | `/groups/{id}/members` |
| Personal preference profile, memories | `/profile` | `/me/preferences`, `/me/memories` |
| Trip creation | `/groups/{id}/trips/new` | `/groups/{id}/trips` |
| Trip members, budget, start | `/trips/{id}/members` | `/trips/{id}/members`, `/budget` |
| Negotiation progress | `/trips/{id}/negotiation` | `/trips/{id}/negotiation` |
| Negotiation results | `/trips/{id}/results` | the same, and `/alternatives/{i}` |
| Itinerary | `/trips/{id}/itinerary` | `/trips/{id}/itinerary` |
| Group approval, feedback after the trip | `/trips/{id}/approval` | `/itinerary/decision`, `/reflection` |

## How the code works

### `src/api/client.js`
The only file that calls `fetch`. It adds the login token, turns every kind of failure into one readable message, and
announces an expired login. Pages never deal with status codes.

### `src/hooks/`
A **hook** is a function that gives a component memory or behaviour.
- `useApi(path)` loads data. If answers arrive in the wrong order, only the newest request counts.
- `useAction(fn)` runs something the user does, blocks double clicks and catches the error.
- `usePolling(fn, ms)` repeats a request. It waits for each answer before the next one, and pauses in background tabs.

### `src/context/`
A **context** gives data to all components below it, without passing it through each one. We have two: the logged-in
user, and the catalogue that turns IDs such as `goa-old-goa` into names.

### `src/pages/trip/TripLayout.jsx`
All five trip tabs need the same data, so their parent loads it once. It asks every 1.5 seconds while agents work, and
every 5 seconds otherwise, so you also see when another member approves.

### The AI proposes, the member confirms
Free text is first turned into **drafts**. The member corrects them, and only then are they saved. The same applies to
memories after a trip.

## Why these choices

| Choice | Why not the alternative |
|---|---|
| Vite proxy | The browser sees one address, so the API needs no CORS settings. Opening CORS would also work, but adds a security setting to get wrong. |
| Token in `sessionStorage` | It survives a reload and ends with the tab. `localStorage` keeps it longer than needed. A cookie marked `HttpOnly` is safer, because scripts cannot read it, but it needs CSRF protection. |
| Own small hooks | TanStack Query adds caching and retries. For this many requests, about 40 lines are enough and easy to explain. |
| Context | Redux helps when many distant components change shared data. Here only the user and the catalogue are global. |
| React Router | Every page has its own address, so reload, back and links to a trip work. |
| JavaScript | TypeScript would catch wrong field names earlier. It is the first thing I would add if the frontend grew. |
| Plain CSS | One file with variables. A UI library adds much code for a few forms and lists. |
| SVG drawings in `components/Art.jsx` | Sharp on every screen and small. A 3D picture would be a large file for each page. |
| Fredoka and Nunito from npm | The fonts are served by our own site, so no visitor data goes to a font service. |

**The risk of `sessionStorage`:** if an attacker could run a script on our page (XSS), it could read the token. React
escapes all text by default, and we never use `dangerouslySetInnerHTML`.

## Run it

You need [Node.js](https://nodejs.org/) 22 or newer, the database and the API ([Phase 9](phase-09-api.md)).

```powershell
cd frontend
npm install
npm run dev
```

Open http://localhost:5174. If the API uses another address, set `API_URL` before `npm run dev`.

### See the whole flow alone
The login belongs to one browser tab. Open **three tabs** and register a different fictional member in each.
1. In each tab, describe what the member likes, check the result and save it.
2. In the first tab, create a group, add the others by email and plan a trip.
3. In each tab, open the trip and set a budget.
4. Start the negotiation. All tabs show the progress.
5. Approve in two tabs and ask for a change in the third. The agents start again.
6. When everyone approves, tell your agent how the trip was.

### Checks

```powershell
npm test         # 17 tests with a fake API
npm run lint
npm run build
```

## Expected output
In a run with three members and the real Gemini API, the agents agreed in the second round. One member rejected an
activity, the second version came without it, and all three approved. A negotiation took between 45 and 75 seconds.
Your results will differ, because the LLM does not always answer the same.

## Known limits
- Polling shows changes after a few seconds, not at once.
- A member can remove an activity from the plan, but cannot suggest a place that is missing from the catalogue.
- This run with real agents was done by hand. [Phase 11](phase-11-quality.md) adds a repeatable browser test.

## Common errors

| Error | Cause and solution |
|---|---|
| `Port 5174 is already in use` | Another copy is running. Stop it. |
| `The server is not available` | The API is not running on port 8001, or `API_URL` is wrong. |
| Logged out after some time | The token lasts 12 hours. |
| You become another user in the same tab | One tab holds one login. Use a tab for each member. |
| `Start negotiation` is disabled | The page names the members without a budget. |
| `Invalid hook call` | A hook was called inside a condition or a normal function. `npm run lint` finds this. |

## Interview questions

**What is the difference between props and state?**
Props come from the parent and cannot be changed by the component. State belongs to the component, and changing it
updates the page.

**What does `useEffect` do?**
It connects a component to something outside React, such as a request or a timer. The function it returns cleans up,
for example by stopping the timer.

**Why does a list need `key`?**
It tells React which item is which after a change. An index is unsafe when items can be removed or reordered.

**What is CORS, and how did you avoid it?**
A browser blocks a page from reading answers of another origin unless that server allows it. The proxy makes the
frontend and API one origin.

**Where do you store the JWT, and what is the risk?**
In `sessionStorage`. XSS could read it. An `HttpOnly` cookie prevents that but needs CSRF protection.

**Why not hide a button and call it security?**
Hiding is only convenience. Anyone can send the request without the button, so the API checks every permission itself.

**What happens if two answers arrive in the wrong order?**
Every request gets a number. When an answer arrives and its number is not the newest, it is ignored.
