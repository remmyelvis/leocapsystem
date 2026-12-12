# Leocap Invest — Project Context for Claude Code

## Project Overview

Loan management web app for Leocap Invest (Kenya).
Applicants apply for loans, admins manage them.

## Tech Stack

- React 18 + Vite 8, TypeScript, React Router 7 (client-side SPA)
- TailwindCSS + shadcn/ui
- TanStack React Query (server data) + axios
- Zustand (local state + localStorage persistence)
- React Hook Form + Zod
- Backend API: Python/Flask in ../backend (see README there)

## Project Structure

src/
├── main.tsx, App.tsx      # entry + all routes (react-router)
├── pages/                 # one folder per route, each with page.tsx
│   ├── login/ register/ forgot-password/ privacy-policy/ terms-and-conditions/
│   ├── dashboard/         # applicant portal (apply, applications, profile)
│   ├── admin/             # admin portal (applicants, staff, companies,
│   │                      #   audit-trail, reports, calculators, settings, site-content)
│   ├── hr/                # HR portal (dashboard, applications, apply, profile)
│   └── finance/           # finance portal (applications, hr-loans, my-loans)
├── components/            # global/ (shell, navbar), loans/, profile/, ui/
├── contexts/              # AuthContext
├── store/                 # Zustand stores (auth, loan, admin, profiles, ...)
├── repositories/ services/ hooks/ schemas/ types/ configs/
├── lib/                   # API clients, loan math, company helpers
├── lib/siteContent/       # the editable text of the public pages (defaults, text format, hook)
└── lib/seo/               # titles / descriptions of the public pages (pages.ts) and RouteSeo (keeps the <head> right per route)

## Backend API Endpoints

Base URL: same origin (`/api`, proxied by Vite in dev). Some paths below are
from the original docs; the authoritative list is ../backend/website/*.py
(blueprint prefixes: /api/auth/users, /api/auth/applicant, /api/application,
/api/applicant, /api/reports, /api/dashboard, /api/audit-logs, /api/cron,
/api/site-content, /api).

### Auth (Admin/HR/Finance)

POST /api/auth/register    → { name, email, number, password, role }
POST /api/auth/login       → { email, password }
DELETE /api/auth/delete/:id
PATCH /api/auth/update/:id

### Applicants

POST /api/applicant/register  → { name, email, phone_number, password,
                                   role: "applicant", kra_pin, id_number }
POST /api/applicant/login     → { email, password }
                              ← { access_token, applicant: {...} }
PATCH /api/applicant/update/:id
PATCH /api/applicant/loan-limit/:id   → { loan_limit }
PATCH /api/applicant/interest-rate/:id → { interest_rate }

### Applications (multipart/form-data)

POST /api/applications        → form fields + documents
GET  /api/applications/get-all
GET  /api/applications/get-one/:id
PATCH /api/applications/update/:id
DELETE /api/applications/delete/:id

### Documents

POST /api/application/documents/:application_id  → { file }
PUT  /api/application/documents/update-doc/:doc_id
GET  /api/application/documents/get-by-application/:id
GET  /api/application/documents/download/:doc_id
DELETE /api/application/documents/delete/:doc_id

### Emails (Admin confirmation messages)

POST  /api/application/emails/:application_id → { confirmation_text }
PATCH /api/application/emails/edit-email/:email_id
GET   /api/application/emails/get-email/:email_id

## Authentication Flow

- Applicants: login via /api/auth/applicant/login
- Admin: login via /api/auth/users/login
- HR and finance staff are stored with the applicants (their role is hr or
  finance and `applicant_type` is their company) and sign in on /login/applicant
- Backend issues a JWT (Flask-JWT-Extended) as the `access_token_cookie`
  cookie (also accepts an Authorization header); the role is in the token
- Client side: `AuthContext` + Zustand `authStore`, helpers in `src/lib/`
- No NextAuth and no proxy route; the browser calls `/api/*` directly
  (Vite proxy in dev)

## User Roles

| Role      | Portal     | Access               |
| --------- | ---------- | -------------------- |
| applicant | /dashboard | own loans only       |
| hr        | /hr        | their company's applications (any company) |
| finance   | /finance   | their company's HR loan applications |
| admin     | /admin     | everything           |

## Loan Types

| Type             | Key            | Company                |
| ---------------- | -------------- | ---------------------- |
| Salary Advance   | salary_advance | ideon OR nakama        |
| Personal Loan    | personal       | personal               |
| Installment Loan | installment    | personal (coming soon) |

## Loan Calculations

### Salary Advance (Ideon + Nakama combined)

avgSalary = (month1 + month2 + month3) / 3
loanAmount = avgSalary / 3 / 1.1
processingFees = loanAmount * 0.03
accessFees = loanAmount * 0.02
legalFees = 500 (flat, charged on every application)
disbursement = loanAmount - processingFees - accessFees - legalFees
interest = loanAmount * 0.10
repayment = loanAmount * 1.1

### Personal Loan

maxLoan = ROUNDUP(avgSalary / 3, -2) / 1.2   (what `estimateGeneralLoan` does; the ÷1.2 assumes a 20% rate)
processingFees = loanAmount * 0.03
accessFees = 0
legalFees = 1000, flat, on EVERY personal application (10 Dec 2026: the agreement says so; the server charges it: `PERSONAL_LEGAL_FEE` in `application.py`; `LOAN_SETTINGS.generalLoan.legalFees` here)
disbursement = loanAmount - processingFees - legalFees
smallest loan = ROUNDUP(1000 / 0.97, -2) = 1,100 (`minGeneralLoanAmount()`); the server refuses any loan whose fees leave nothing
repayment = loanAmount * (1 + rate): the server starts at the company's rate (10% if none) and the admin may change it (borrower confirms)
tenure = 1 month, flat (the form's `loanProduct` / `durationMonths` fields and the model's `loan_product` / `duration_months` are unused)

### Installment Loan

Coming soon — placeholder only

## Application Status Flow

### Salary Advance

PENDING → APPROVED → DISBURSED → LOAN_PAID | LOAN_DEFAULTED

### Personal Loan

PENDING → RATE_SET (admin sets rate) → CONFIRMED (user confirms)
→ APPROVED → DISBURSED → LOAN_PAID | LOAN_DEFAULTED

## Key Business Rules

1. Legal fee: charged on every application: 500 on a salary advance, 1,000 on a personal loan (server, agreements and forms agree; owner decision 32, settled 12 Dec: the forms' old "waived after the first application of a month" display was removed, the server never did it)
2. Applicant must complete profile (personal info + documents) before applying
3. Applicant only sees loan type they registered for (ideon/nakama/personal)
4. Documents required for ALL users: ID copy, KRA PIN
5. Additional for Ideon/Nakama: initial contract document
6. Personal loan documents: bank statement (6 months),
   mpesa statement (6 months), payslip (employed only)
7. Payslip hidden if self-employed
8. Admin note required before marking as disbursed
9. After disbursement: admin can mark LOAN_PAID or LOAN_DEFAULTED
10. Personal info auto-populates from profile (read-only in forms)
11. Terms & conditions acceptance required on all loan forms

## Profile Completion

Progress bar: 50% personal info + 50% documents

- Personal info: name, email, phone, ID number, KRA PIN
- Documents: ID copy + KRA PIN doc (all users)
  + contract doc (ideon/nakama users only)
    If profile incomplete → banner on dashboard → cannot apply

## HR Portal

- HR sees only the applications of their own company (the server enforces it;
  the signed-in user carries `company` and `companyName` from the login)
- HR can adjust amount applied on applications
- HR can apply for personal loans (received by finance role)
- Finance receives HR loan applications
- Finance can also apply for loans (received by HR)

## Admin Disbursement Flow1q

1. Admin adds internal note (bank/mpesa transfer details)
2. "Mark as Disbursed" button only activates after note is added
3. Note persists and is visible to admin only
4. After disbursement: LOAN_PAID or LOAN_DEFAULTED buttons appear

## Current Known Issues

1. get-all and get-one don't return application id (backend bug)
2. Backend cookie name is "access_token_cookie"
3. Admin login endpoint not returning token yet
4. Application 500 error on POST (backend bug, being fixed)

## Theme

- Primary: Blue #1E40AF
- Accent: Red #DC2626
- Font: Inter
- Style: Modern, clean, professional

## Important Notes

- Backend is Python/Flask (see ../backend/README.md for setup). The Vite dev
  server proxies `/api` to http://localhost:5000 (vite.config.ts); a few pages
  build absolute URLs from `VITE_BACKEND_URL`
- macOS: port 5000 is taken by AirPlay Receiver. Run Flask on another port and
  update the proxy target in vite.config.ts (or turn AirPlay Receiver off)
- Demo mode: `DEMO_MODE=True` stops real emails (see ../start_demo.bat)

## Search engines and speed (26 Oct 2026)

- **Public pages' titles, descriptions and canonical address** live in one table, `src/lib/seo/pages.ts` (`PUBLIC_PAGES`, `SITE_URL`).
  `vite-seo.ts` (a plugin in `vite.config.ts`) writes them into `index.html` between the `<!--seo:start/end-->` markers at build time and
  writes `faq.html`, `privacy-policy.html`, `terms-and-conditions.html`, `register.html`, `login-applicant.html` (flat names: a `login/` folder would break `/login`);
  `RouteSeo` keeps title / description / canonical / robots right while the visitor moves around. Every page that is not in `PUBLIC_PAGES`
  (portals, 404, password reset), the app. host and the demo build are `noindex` with no canonical. Adding a public page: add it to
  `PUBLIC_PAGES`, `public/sitemap.xml`, and check `public/robots.txt`. The owner settled the card numbers on 29 Oct (Salary Advance "up to 30% of gross salary", Personal Loan "up to KES 500,000", "1 month tenure"), but these texts still quote none: add figures only if asked.
- **Server rules** are `public/.htaccess` (www -> main address, app. gets `X-Robots-Tag: noindex`, html `no-cache`, `/faq` -> `faq.html`,
  `/faq/` -> `/faq`, everything else -> the app) and `public/assets/.htaccess` (1 year immutable; a missing `/assets/*` is a real 404).
  Test changes on a local Apache (`httpd -f`) before pushing: a wrong rule takes the whole site down. The demo deploy appends
  `noindex, nofollow` to the same file. The live deploy ships it to public_html and app. (since 2026-10-26). If it ever breaks the site, restore the old 4 lines by hand in cPanel first (RewriteEngine On, two `RewriteCond %{REQUEST_FILENAME} !-f / !-d`, `RewriteRule ^ /index.html [L]`): a plain revert makes the deploy delete the file.
- **Every page except the home page is a lazy chunk** (`lazy(() => import(...))` in `App.tsx`); keep new pages lazy. Stale tabs after a
  deploy: `vite:preloadError` + `PageLoadBoundary` reload once (`lib/reloadForUpdate.ts`). The home page prefetches sign-in / register /
  FAQ / privacy while idle.
- **No third-party requests while a public page loads** (except the Google map iframe): the font (`pages/fonts`, latin variable woff2,
  preloaded from `index.html`) are self-hosted (the home page has no photo since 30 Oct 2026, see "Hero: navy field" below).
  Logos are small files; `BrandLogo` knows their pixel sizes (`LOGO_SIZE`) so no layout shift. Add a new logo file there too.
- Measure with Lighthouse (`npx lighthouse@12 <url> --chrome-flags="--headless=new"`) on the SAME server before and after; its mobile
  score depends on simulated throttling (a pre-rendered home page looks no faster in it, but is faster in a real throttled browser).

## Sorting tables (27 Oct 2026)

- One shared header and menu: `components/ui/sortable.tsx` (`SortHeader` = a real button inside the `<th>` with `aria-sort` and a hint, `SortSelect` = the same on phones where a table becomes cards, `nextSort`). A table declares its columns as `SortSpecs` (label, `first` = the most useful first direction: names A to Z, money high to low, dates newest or soonest first, and how each direction reads).
- A table held in the browser sorts with `lib/sortRows.ts` (stable; text compared like a person reads it; **blank values always last in both directions**; ties keep the incoming newest-first order). A paged table sorts on the server (`?sort=&order=`: Reports, HR and finance lists, audit logs) and the page returns to 1 on a sort change.
- Status columns sort in **workflow order** (`statusRank` in `lib/loanStatus.ts`; the same list is `STATUS_ORDER` in `backend/website/reports.py`: keep them in step): overdue trouble, waiting for a decision, approved, rate flow, being repaid, repaid, closed.
- Sortable: Admin All Applications (+ a Due column for loans still being repaid), Manage Applicants, HR and finance Applications, the Dashboard loan pipeline, Financial analysis transactions (Date / In / Out), System logs and Application changes (date order), Reports loans. Not sortable on purpose: a borrower's own loans, HR / finance "My loans", Companies, the amortization schedule, credit factors, ageing buckets, the statement ledger (its date toggle stays).

## Phones (27 Oct 2026)

- The phone rules live in `src/pages/globals.css` (`@media (max-width: 640px), (pointer: coarse)`): buttons / fields are at least 44px tall; **fields are 16px** (iPhone Safari zooms the page on focus when text is smaller; the root size is 14-15px so `text-sm` fields were 12-13px); `.text-xs`, `.text-[11px]` and `.text-[10px]` are 12px. A heading that needs a smaller size must beat the global h1-h3 `!important` rule, so use `max-sm:!text-[12px]` rather than 11px.
- **Links need their own help**: the 44px rule is for buttons. A link drawn as a button gets `tap-btn` (44px tall); a text link that stands on its own gets `tap-link` (an invisible 14px frame around it, so nothing moves). Inline links in a sentence need neither. `min-h-11` is NOT 44px here (rem-based: 38.5px at the 14px root): write `min-h-[44px]`.
- Sidebar shells use `h-screen h-dvh` and the modals `max-h-[92vh] supports-[height:1dvh]:max-h-[92dvh]`, so the iOS address bar cannot hide the bottom (Sign Out, a dialog's buttons).
- Measure with the audit script idea: log in as each role, open every route at 320 / 375 / 430 with touch emulation, and count elements past the viewport, fields under 16px, text under 12px and targets under 24 / 40px. Sideways overflow is hidden by `overflow-x: hidden` on body, so detect it by element rectangles, not by scrollbars. A native `<select>` that clips its own text only shows in a screenshot, not in the numbers.

## Chat assistant, Leo (28 Oct 2026)

- **What:** a guided (no AI model, no server call) chat in `src/components/assistant/`, mounted once in `App.tsx` as `AssistantWidget`. Public pages and signed-in applicants only (staff roles, `/admin`, `/hr`, `/finance`, `/login/admin`, `/reset-password` and `/demo*` never show it; applicants' session role is `"USER"`). The button waits for browser idle, the panel (`ChatPanel.tsx`) is a lazy chunk, and the five mood images are separate hashed WebP files (~11 KB each): the main bundle grew by ~1.5 KB gzip.
- **Where answers come from:** `flows.ts` is the script (steps by name, chips, typed-text intents incl. a little Swahili, FAQ search as the fallback). Money, timing, documents, password and contact answers are NOT written there: the `faq` block renders the admin-editable FAQ answer by id (`time`, `cost`, `repay`, `installment`, `how`, `password`, `contact`, `who`) and silently skips an id an admin deleted. Keep it that way: never copy a figure or promise into `flows.ts`.
- **Estimates:** `estimate.ts` calls the same `calculateSalaryAdvance` / `estimateGeneralLoan` as the application forms, fed one basic-pay figure (the forms ask for 3 months). A Personal Loan has no repayment figure on purpose (the admin sets the rate after review). Labelled "Estimate" everywhere. Change a fee or rate in `configs/loanSettings.ts` and Leo follows.
- **Signed-in applicants:** profile progress is quoted only on `/dashboard*` (where the stores were just loaded); elsewhere he offers "Go to my dashboard".
- **Mascot art:** designed in Google Stitch (project "Leocap Mascot Design Sheet"), one square per mood sliced from its sprite sheet, heads equally sized on exact brand navy `#0F2C59` so a round badge needs no cut-out. Do not redraw it as SVG (the owner rejected that) and do not put him on a red background (his mane vanishes). New moods: generate another sprite sheet in Stitch (3 x 2 grid of heads on flat navy, "head only, same size, same position, no text"), download it (Stitch: select the image, More > Download gives a zip with `screen.png`; Chrome may ask to allow the download), then `python tools/slice_leo_sprites.py <screen.png> <folder>`.
- **Phones:** bottom sheet ~90% of the visible height following `visualViewport` (keyboard), 16px field, 44px targets (use px: `h-11` is 38-41px here), reduced motion = no animation and instant replies, focus trapped, Esc closes, scroll lock on `<html>`. The launcher lifts above the dashboard's tab bar. The last line of a page must clear the button: `html.leo-on` (set by the widget) plus `.leo-room` / `.leo-room-sm` / `.leo-room-nav` on the public footer, the sign-in layout and the dashboard `main`. A new page that ends with something at the bottom right needs the same class.
- **Privacy:** nothing typed leaves the browser; the transcript lives in `sessionStorage` (`leocap_assistant`), the once-a-week hello flag in `localStorage` (`leocap_assistant_greeted`).
- **The orb's motion** (`LeoOrb` / `WaterRim` in `leo.tsx`, styles `.leo-orb*` at the end of `pages/globals.css`): the white rim is the surface of water with wind across it (owner's brief after rejecting a red orbiting comet: "the surrounding white circle behaving like water being blown by wind", then "natural, not generic"). It is an SVG ring painted by a `requestAnimationFrame` loop that exists only while the state is not `rest` (`welcome` first 18 s of a session, flagged in `sessionStorage` `leocap_assistant_seen`; `call` while the hello bubble shows; `touch` on hover or keyboard focus; `thinking` in the header) and stops itself once the ring is a still circle again (0 px departure, no running animation: keep it that way). What makes it read as water and not jelly: the ring stays round and carries FINE ripples (wavelengths 7-15 px, 3 trains) that all travel the same way across it (plane waves along `BLOWS`, up and left, towards the hello bubble; the CSS ripples drift the same way), gusts and lulls from two non-repeating rhythms, a rougher patch on the upwind side, a random starting time. A lumpy low-frequency outline (k = 2-5) looked like a jelly blob and was rejected, and so was a faint second "echo" ring outside the rim (the owner: a grey border that makes the mascot look too busy): the badge is the white rim and the face, nothing else around it at rest. `POINTS` must stay above ~4 per shortest wavelength. Reduced motion: no loop, no CSS animation. Cost: 60 fps and no long tasks at 6x CPU throttle. Other traps met: an `inline-block` avatar in a block box sits on a text baseline and makes the box (and its ring) oval, so the wrappers are `grid`; absolutely positioned layers paint above non-positioned siblings whatever the DOM order, so the face is `relative`.
- **The "Ask Leo" capsule on hover** (`askLeo.tsx`, `AskLeoHover`; hover logic in `AssistantWidget.tsx`): brief was "on hover the mascot expands a text box saying what it does", then "just 'Ask Leo'", then "the mascot should lead in motion as the text box opens after it and then tilt at the end", then "do not be generic", then "the animation should feel natural and fit the vibe of the app". The first spring version (anticipation dip, lunge past to -18 px with squash and stretch, capsule overshooting to 139 px, 9 degree snap tilt) was too performed for a calm lender: the site only ever fades and eases (700 ms ease-out reveals, 300 ms header transitions), no bounce anywhere. Final: Leo and the capsule are two near-critically-damped springs (damping ratio about 0.85-0.9: they ease out and settle, measured overshoot 0 px), Leo leads 10 px out at once (no dip, no stretch), the capsule follows from about 80 ms, its edge carries the same wind ripples as the rim via the shared `windWave` but only about 0.5 px and gone as it settles, letters fade in as the edge passes each one with a 3 x 4 px drift from the lower right, and the head lowers 5 degrees (gentle settle) the moment the capsule reaches 94% (`data-settled`, CSS). Settled by about 500 ms. Closing runs it back, critically damped. Hover opens after a 160 ms dwell; keyboard focus-visible opens at once; touch never does. Traps met: (1) hover must be owned by the stable `.leo-hover` box (60 x 60, does not move); the button must NOT carry its own enter/leave handlers, or moving from Leo onto the capsule schedules a close; (2) the loop guard needs its marker reset in the cleanup (React runs effects twice in development: it blocked every opening); (3) take all loop timing from the frame timestamps, not `performance.now()`; (4) a letter must only start arriving once the capsule's edge has reached it, and its window must end before the capsule is full; (5) judging it: Playwright screenshots (and its virtual clock) disturb real hover, so verify with a page-side recorder timeline in real time (x, length, tilt, overshoot) and film frames by triggering with keyboard focus instead. Zero writes while idle, open or closed again.

## Top strip above the navbar (28 Oct 2026)

- **What:** `components/landing/TopBar.tsx`, rendered first inside the fixed `<header>` by `SiteHeader` (so on the home page and the FAQs page, the two that use it). A deep-navy `#081430` strip (not red: that is the Apply button's colour; not the brand blue: an "info" announcement banner is that blue). Left: tap-to-call phones, email (from 768 px), address as a Maps link (from 1280 px), all from `useContact()`, long values truncate. **Below 768 px the phone number is NOT in the strip** (the navbar's call icon is there then, so repeating it was pointless: the owner noticed): it shows "Documents needed" instead, a link to `/faq#documents` (the popular checklist answer; the FAQ page opens and scrolls to it, also when already on /faq). Rule of thumb: nothing in the strip may repeat what the navbar shows at the same width. Right: signed out, "Track application" (a `Link` to the sign-in page carrying router state `{ next: "/dashboard/applications" }`); applicant, "My applications"; staff, nothing. It makes no claims: the site has no opening hours, licence or WhatsApp number to quote.
- **When:** shown while `scrollY <= 8` (the same `useScrolled` flip as the navbar's shrink), folded away by the first scroll, back at the very top; also folded while the phone menu is open (the menu already has Call / Email cards and its height assumes a 64 px header). On phones (below 768 px) the strip steps aside while an admin's announcement banner is on (`bannerShowing()` in `SiteBanner.tsx`); wider screens keep both. This is the owner's decision: I removed the rule once (the strip is only 28 px now) after they could not see the strip on a phone with a test banner on, and they answered "this rule is okay, keep it". Do not remove it again; if someone cannot see the strip on a phone, check whether a banner is on. The banner itself was slimmed the same day (`SiteBanner.tsx`): the message and its link are one inline sentence (the link used to wrap onto its own row: 83 px on a phone, 44 px on a laptop; now about 45 px on two lines and 31 px on one), 12.5 / 13 px text, `tap-link` on the link so touch screens keep a larger tap area (it overhangs the navbar's call icon by about 2 px at 375 px wide). Collapse = the phone menu's grid-rows trick plus `visibility`, so nothing in it can be tabbed to when folded.
- **Size:** exactly the height of a one-line announcement banner (the owner asked for the two to match): 28.3 px below 640 px, 30.9 px from 640 px, because the strip uses the banner's text size (12.5 / 13 px), line height (1.3) and padding (6 / 7 px; the padding sits on the links so each link is the strip's full height). Keep them in step: if one changes, change the other. TRADE-OFF: a phone tap target is 28 px tall (full strip height, 120+ px wide): above WCAG 2.2 AA's 24 px minimum but under the 44 px the site uses for buttons. It was 44 px until the owner asked for the slimmer bar; the `tap-link` frame cannot help because the collapse wrapper clips it.
- **Sign-in redirect:** `pages/login/applicant/page.tsx` honours `location.state.next` only if it starts with `/dashboard/` and the person signed in is an applicant (`redirectUrl === "/dashboard"`); it is router state, never an address-bar parameter, so nobody can craft a link that sends people elsewhere. A plain "Sign In" still lands on `/dashboard`.
- **Traps met:** the header is fixed, so the strip adds no page height and cannot shift the page, but it does cover the top of the page: the hero's content is centred (11 px clearance at 320x568), and the FAQ title band needed `pt-32` (was `pt-28`) to keep 20 px below the strip on phones. When testing with faked site content, `useSiteContent` caches the fetched blocks in `localStorage` for 60 s: clear it before each load or your override is never fetched. The Vite dev proxy points at :5000 (AirPlay on a Mac, answers 403) but the app calls `VITE_BACKEND_URL` (:5001) directly, so a local backend on :5001 is all that is needed.
- **Opening hours (29 Oct 2026):** an optional `hours` text in the editable contact block (server `_contact` in `site_content.py`: max 40 characters, `""` = show none, a saved copy WITHOUT the key = the built-in "Mon–Fri 8 am–5 pm" from `defaults.ts` (the owner had it as "... · Closed weekends" for a few hours on 29 Oct, then asked for that to go), so no republish is needed; the editor fills the default in `withKeys`). Plain text on purpose, never a live "Open now" (public holidays). It shows in the strip from 640 px (a `shrink-0` item before the email, never truncated) and, on phones, under the number on the menu's "Call us" card (a 375 px strip only holds "Documents needed" + "Track application"). Making room cost: only the FIRST phone number is in the strip now, the email is from 1024 px (`lg`), the address from 1280 px (`xl`; with the short default line there are ~130 px to spare at 1280 px, but a custom line of 35+ characters brings the squeeze back and the address then ellipses, by design: it was pushed to 1344 px while the default line was the 238 px wide "... · Closed weekends"), and the long "Already applied? Track your application" wording from 768 px (`md`; below it "Track application"). Measured at 320-1920 px: no text cut, no overlap (right link >= 16 px clear), strip height unchanged (28.3 / 30.9 px). The hours item is capped at `max-w-[270px]` (about 40 characters of this font), which is why the field is limited to 40 characters. Test it by faking `/api/site-content` with `page.route(...fulfill)` (a copy without `hours`, `hours: ""`, a long one) and clearing localStorage; the public content is cached about a minute on the server too, so wait before judging a publish; and do NOT `localStorage.clear()` on the same origin as a signed-in admin tab (it signs them out). The site-content editor is refused in demo mode: test it on a non-demo throwaway SQLite backend with a generated test admin.

## Applicant pages on phones, second pass (28 Oct 2026)

- Measured with a mobile-emulated context (touch, 2x) on the 7 applicant pages at 320 / 375 / 430 px against the seeded demo applicant `wanjiku.kamau@savannahfreight.example` (password in `backend/demo_data/people.py`): 0 sideways overflow, 0 text under 12 px, 0 fields under 16 px, targets 44 px except an inline Privacy Policy link (left, inline in a sentence).
- **Measure text with a Range, not the element box**: an amount in a flex item can overflow its own box while the box itself looks fine (the dashboard's "Ksh 19,800.00" spilled 21 px out of its card at 320 px and my element-box audit said 0). `document.createRange().selectNodeContents(textNode).getBoundingClientRect()` shows the real text.
- The dashboard's three summary figures now stack label over amount on phones (`whitespace-nowrap` amount), so a long label can never push an amount out. The bottom tab bar uses `short` labels on phones (Loans, Calculator; full words via `aria-label`, on the desktop sidebar and in the page titles): five tabs are 64 px each at 320 px. The phone top bar shows the wordmark (it was empty).
- `DashboardShell` `navItems` carries the labels; `applications/page.tsx` and `dashboard/page.tsx` each have their own `getLoanTypeLabel` (keep them in step: salary advance is "Salary Advance" for any company, with the Ideon / Nakama names only for those two). "Approved" on the dashboard counts APPROVED and DISBURSED (a paid-out loan was approved first).
- The applicant's Calculators page is the STAFF calculator (`pages/admin/calculators/page.tsx`, shared): its jargon and empty states reach borrowers. The Personal and Salary Advance tabs now show a dash until an amount is entered.
- A long email wraps with `<wbr />` after `@` and `.` (never a zero-width space: it would be copied into the clipboard).

## Applicant home and application pages: guided (28 Oct 2026)

- **Idea:** the pages answer "where is my application? what do I owe and when? what do I do next?" instead of listing data. The brief was usefulness and a modern feel; the owner approved building tier 1 only (tiers 2 and 3 are in `tasks/todo.md`: apply again, loan limit, a borrower calculator, profile checklist, list filters, a brand refresh).
- **Logic is two plain functions with no React, tested alone:** `lib/nextStep.ts` (home: `nextStep(apps, profile)` picks ONE step by priority: rate to review, overdue, due soon / owing, approved, in review, profile incomplete, written off, declined, apply again, ready; `amountOwed`, `money`, `daysUntil`) and `lib/loanProgress.ts` (application page: five steps and the message for the step it is on). Run `node tools/test_applicant_logic.mjs` (49 cases; Node 22.6+ strips the types; the two files import each other without an extension, so the script runs a temporary copy). Add a case for every state you change.
- **Nothing is invented there:** no timelines, fees or rules in the sentences; where a person needs the detail the card links to the editable FAQ answer (`/faq#repay`, `/faq#time`), like Leo. The wording of the repayment lines reuses what the page already said.
- **What is owed:** `amountOwed()` = for a part-paid or overdue loan the server's `outstanding_balance` (after part payments and collection fees), else the repayment amount. It is the loan page's rule (`repaymentAmounts()` in `applications/[id]/page.tsx`); the home page used to add up `repayment_amount`, which overstated it. Keep the two in step.
- **Home page (`pages/dashboard/page.tsx`, `components/dashboard/NextStepHero.tsx`):** the card replaces the old welcome card and the profile and rate banners (HR and finance still use `ProfileIncompleteBanner`). It waits for BOTH the loans and the profile fetch (`profileLoaded`), otherwise it flashes "Finish your profile" for a profile that is complete. The figures sit beside it from 640 px and are a short list under it on phones; figures and counts are hidden until there is a loan. Colours: navy, amber (act now, or a payment within 3 days), red (late).
- **Application page (`components/dashboard/ApplicationProgress.tsx`):** tracker, message, money cards, "Your details" folded (`<details>`), the old bottom notes removed (the card says it first). "Review rate" scrolls to `#rate-review`. `due_date` is set when the application is made, so a not-yet-paid-out loan shows a planned due date; only paid-out loans count as due on the home card.
- **Apply form on phones (`apply/salary-advance/page.tsx`):** pre-filled fields in one `<details>` ("Applying as ..."), which opens by itself and names the problem if one fails validation (before this the form silently refused to send: the seeded demo phone numbers have spaces). `hooks/useFormDraft.ts` keeps a draft in `sessionStorage` for the tab's life (never the profile fields or the consent ticks; cleared on a successful submit; `Start over`). `components/dashboard/ApplyBar.tsx` draws the bar into `#shell-footer`, a slot `DashboardShell` keeps between the page and the phone's tab bar. **Why not `position: sticky`:** sticky measures from the scroll container's content box, and `.leo-room-nav` gives `main` 136 px of bottom padding, so a sticky bar floated 146 px above the tab bar. The Submit button is outside the `<form>` markup and belongs to it through `form="salary-advance-form"`. While the bar shows, `html.has-apply-bar` lifts Leo (globals.css) and trims the page's bottom room. The personal-loan application is a several-step wizard with uploads and keeps its layout (a draft there would store statement passcodes).
- **The Apply tab (`apply/page.tsx`)** checks the server's two refusals first (a paid-out loan still "unpaid", an application "pending_processing" or "approved") and explains them. **The server's rule was wrong for declined applications until 29 Oct** (a decline keeps `repayment_status` "unpaid", and `create_application` counted it: owner-doc decision 24); it now ignores `declined`, `rejected` and `rate_declined`. Part-paid loans still do not block (kept on the owner's instruction), and the server still also refuses applications waiting for the borrower's rate or being amended, which this page does not warn about.
- **Measure phone pages with text ranges** as well as boxes, with `isMobile` + `hasTouch` contexts, against the seeded demo data (see memory `applicant-side-review`).

## Applicant pages, tiers 2 and 3 (29 Oct 2026)

- **Shared rules live in `lib/nextStep.ts` (tested by `node tools/test_applicant_logic.mjs`, 81 cases):** `loanGroup(status, repaymentStatus)` = active / progress / repaid / declined / other (a declined application keeps `repayment_status` "unpaid": the status decides first); `dueChip()` = the "Due 4 Nov / Due in 2 days / Overdue 35 days" label; `applyAgainTo(id)`; `limitLine()`. The home counts and the applications list's filters use the same `loanGroup`. Filters show from 4 loans with 2 or more groups.
- **A hook that never refreshed:** `useProfileCompletion` cached on the store's `getProfile` function (never changes), so a profile arriving from the server was not noticed (a complete profile showed "incomplete", timing-dependent; the old banner had it too). It now also subscribes to the stores' `profiles` objects. Keep that when editing it. The same trap applies to any `useMemo` keyed on a zustand getter.
- **Loan limit:** `get-applicant-details` already returns the person's own `loan_limit`; `applicantProfileStore` keeps it as `loanLimit` (set in the dashboard and profile pages), `LimitNote` shows it under the amount in both forms, the calculator caps at it, the home card mentions it. The server's check is per application (`amount > loan_limit`), not cumulative: never draw a "used" gauge.
- **Apply again (`?again=<applicationId>`):** hero and a repaid loan's page link `/dashboard/apply?again=<id>`; `apply/page.tsx` carries it to the form; `hooks/useApplyAgain.ts` fetches that application once and the form copies employment details, designation and amount (salary form) or employment type, purpose and amount (personal form). Never the pay figures or statements (stale pay = a wrong eligible amount). A draft in `sessionStorage` wins. The seeded demo data has `employment_nature` "permanent", which the salary form ignores (its options are Agent / Management / Other).
- **Borrower calculator (`pages/dashboard/calculators/page.tsx`):** the staff calculator (`pages/admin/calculators`) stays on the admin route only. Uses `estimate()` / `parsePay()` and the new `quote(loan, amount)` in `components/assistant/estimate.ts`, so Leo and the page share one formula. A personal loan's repayment is "set after review".
- **Profile page:** document rows show a chip (Uploaded / Needed / Ready to upload / Locked) and the action sits under the text; the duplicate chip summary is gone; `ProfileProgressBar` shows each half's own percentage (also on HR and finance).
- **Look:** `bg-[#081430]` menu with a red active marker (`before:` bar) and `aria-current="page"`; phone tab bar shows a red tick on the current tab; hero navy gradient `#081430 > #0F2C59 > #17418a` (amber / red for urgency); cards `rounded-2xl ring-1 ring-slate-200/80 shadow-card` (`shadow-card` is a navy-tinted token in `tailwind.config.ts`); small labels 12 px (not `text-[11px]`); page titles `text-xl font-extrabold`; `Skeleton` instead of spinners; `CountUp` for the four counts; `EmptyState` for "nothing yet"; Submit and "Start my application" are `bg-red-600` like the public Apply Now.
- **Audit used for all of it:** mobile-emulated (`isMobile`, `hasTouch`), seeded demo data, 320 / 375 / 430 px: box and TEXT overflow, text under 12 px, targets under 44 px (inline links in a sentence and range inputs excluded), iPhone-zoom fields, console errors: all 0.

## Loans a borrower still owes on: the admin is told (29 Oct 2026)

- The server's apply rule only counts exactly `unpaid`, so a part-paid, late (`delinquent`), `escalated` or `defaulted` loan does NOT stop a borrower applying again (owner's call, kept). So the people who decide are told: `get-one` (admins only) adds `owing_elsewhere` (the borrower's OTHER loans with `repayment_status` in partially_paid / delinquent / escalated / defaulted AND `loan_status` in disbursed / **defaulted** (marking a loan defaulted changes its loan status too; late and escalated ones stay `disbursed`), each with `_balance_owed`, its state and the due date; never sent to applicants or HR/finance). `useAdminApplication` maps it to `owingElsewhere`; the admin loan page (`pages/admin/applications/[id]/page.tsx`) shows a `role="note"` under the header only while the application is not yet paid out (pending, processing, amended, rate_set, rate_confirmed, confirmed, approved): amber, or red when any loan is not merely part paid. The All Applications list (`NOT_DECIDED` + `owingBorrowers`, from the full list, no server change) tags the same applications "Owes on a loan" (table) / "Owes on another loan" (phone cards). Not flagged: repaid loans, declined applications, `unpaid` loans (they already block), written-off loans (marked paid). Tested on 11 loan-state cases through the real endpoint (scratchpad `ledger/owing.py`) and in the browser on the seeded demo data (one loan temporarily made late and one part paid in a COPY of the DB).

## Admin All Applications: the Repayment filter (29 Oct 2026)

- **The trap that shaped it:** every new application starts as `repayment_status` "unpaid" and a declined one keeps it, so filtering on that value lists mostly applications that owe nothing. `lib/repaymentFilter.ts` (plain functions, tested by `node tools/test_repayment_filter.mjs`, 34 cases) only counts a loan when it was paid out (`loan_status` disbursed, or **defaulted**: marking a loan defaulted changes its loan status too). Groups: `unpaid` (nothing paid yet), `part` (partially_paid), `late` (delinquent, escalated, defaulted), `paid`; the filter value `owing` = unpaid + part + late. Waiting, declined, rejected, rate-declined and **written-off** (marked paid, never repaid) loans are in no group.
- **Page (`pages/admin/applications/page.tsx`):** one `<select aria-label="Repayment">` with an `optgroup` for the unpaid options, placed right after the search box and given its own row on phones (`col-span-2 sm:col-span-1`: in a half-width box the longest label, ~190 px, is clipped at 320-375 px). The old `filtered` memo is now `base` (every filter except repayment); the option counts come from `repaymentCounts(base)` so each says what picking it would show, then `filtered = base.filter(matchesRepayment)`. The subtitle adds "Ksh X still owed" (`stillOwed`: the tracked `outstanding_balance`, else the repayment amount, the dashboard's rule) while an unpaid option is picked. `?repayment=owing|unpaid|part|late|paid` is read from the address (an unknown value means "all"); the selects write state only, like their neighbours. The dashboard's `?overdue=1` shortcut is untouched and combines with it. `TransformedApplication` gained `outstandingBalance`.
- **Checked** against the seeded demo data with expected counts and totals computed independently from the API (154 applications: 21 unpaid = 19 + 0 + 2, 125 paid; Ksh 572,240 owed): every option, deep links, a company filter changing the counts, Pending Processing + unpaid = 0 with the empty message, Overdue + late, Select all = the filtered count, 320 / 375 / 430 / 640 / 900 / 1400 px. Not done on purpose: sorting by due date when an unpaid option is chosen (the Due column header sorts); a link from the dashboard's Outstanding Balance card.

## The 15% collection fee follows the demand notice (29 Oct 2026)

- **Rule (owner):** the 15% collection fee is NOT charged by the daily job on day 8 any more; it is charged when an admin presses Escalate (the demand notice). `backend/website/cron.py` now only marks the loan delinquent, adds the 10% "Late Payment Charge" (loans from `LATE_CHARGE_FROM`) and sends the notice (its text no longer says a fee was applied). `application.py` `escalate` (`/api/applications/escalate/<id>`): **POST** escalates a `defaulted` loan: 15% of `_balance_owed` at that moment, line "Delinquency Collection Fee" (the memo the demand notice and `export_service._demand_figures` read), `outstanding_balance` += fee (repayment amount untouched), a loan-history row (`ApplicationAudit`) and an audit-log row (`audit_hook` has a POST rule; escalate is an UPDATE). Charged ONCE: only on the defaulted -> escalated step, never when the loan already has a fee line (old day-8 rule) and never retroactively for a loan already `escalated`. **GET** is only `?dry_run=1` (the preview: fee, balance before/after, not logged) or a re-download of an already escalated notice; a GET that would charge answers 405 (a GET must not change a balance, and the cookie is SameSite Lax).
- **Frontend:** the Escalate button on the admin loan page asks the preview first, `window.confirm`s the fee and the balance before/after (only when a fee will be charged), then POSTs through `downloadFile(..., { method: "POST" })` and refetches; an escalated loan's button reads "Download demand notice".
- **Assumption to confirm with the owner:** the 15% base is the balance owed at escalation, which includes the 10% late-payment charge and subtracts part payments (before, both were taken on the pre-charge balance, so for loans from 26 Oct the fee is now 1.5% of the balance higher). To keep the old base, subtract the "Late Payment Charge" row in `escalate`.
- **Demo:** `demo_data/ledger.py` `Loan.escalate` charges the fee too (Samuel's escalated loan has it); `checks.py`, `guide.py`, `people.py` describe the new flow. Tested on the real endpoints (scratchpad `ledger/fee.py`, old backend vs new) and in the browser on a copy of the demo DB.


## The loan agreement is editable, and acceptances are recorded (30 Oct 2026)

- **What it is:** the agreement text was typed into four forms (salary advance, HR apply, finance apply, general loan) and again into the debt dossier. It now lives in the CMS as two blocks, `agreement_salary` (also for HR and finance staff, who accept the salary-advance text) and `agreement_personal`, each `{ title, intro, items: [{ title, body }] }`. The built-in text is ONLY in the backend (`backend/website/agreement_defaults.py`, version 0 until an admin publishes); the frontend `DEFAULTS` hold empty placeholders and `SHAPE` returns false for both keys, so they never come from the public `GET /api/site-content` (they are left out of it on the server too).
- **The forms:** `hooks/useAgreement.ts` `useAgreement("salary" | "personal")` reads `GET /api/site-content/agreement/<kind>` (`staleTime 0`, `gcTime 0`, refetch on window focus; the server answers `no-store`). `components/dashboard/AgreementBox.tsx` shows a skeleton, an error with Retry, or the scrolling plain-text box; the Terms tick and Submit are blocked until the text has loaded. `lib/agreementText.ts` (`agreementText`, `fillEmployer`, `agreementChanged`) draws it and is the same as the server's `agreements.render_text` + `fill` (`{{employer}}` becomes the borrower's company, or "the Employer"). The payload carries `agreement_version` and `agreement_employer`.
- **Version protection (both paths):** if the agreement changes while a form is open, `useAgreementChanged` shows the new text, clears the Terms tick and toasts; if the borrower presses Submit first, the server answers 409 ("The loan agreement was updated while you were applying...") and the form does the same (`agreementChanged(error)` -> `agreement.refetch()` + `setValue("termsAccepted", false)`). HR and finance forms needed `setValue` added to their `useForm`.
- **The record:** a new `agreement_acceptances` table (model `AgreementAcceptance`, created at startup like the other additions; `db/06_agreement_acceptances.sql` for a manual run). One row per application: the exact filled-in text, its SHA-256, the version, the IP (first `X-Forwarded-For`, else the socket), the raw user agent and a short reading ("Chrome 128 on Android 14"), a random reference `LA-XXXX-XXXX-XXXX` and an HMAC-SHA256 **seal** over the whole record. The loan page (`admin/applications/[id]`, section "Loan Agreement Acceptance", `detail.agreement`) shows it with "Record Check"; the dossier prints the snapshot and the record, and re-checks the seal when it is produced. Older applications show "Not recorded" and the dossier prints the built-in text of the right kind (a Personal Loan no longer gets the Salary Advance text), with the 10% clause removed for loans before `cron.LATE_CHARGE_FROM`.
- **Traps:** the seal key comes from `SECRET_KEY`: changing it makes old seals unverifiable. The record is written in a savepoint so a table problem is logged loudly but never costs the borrower their application. The admin editor needs a NON-demo backend (the CMS is refused in demo mode): run a throwaway SQLite backend on a copy of the demo DB with a test admin. Editing `applicationApi.ts` (CRLF line endings): do it byte-safely, never `read_text`/`write_text`, or the whole file shows as changed. The Playwright check of the refocus refetch needs a `visibilitychange` event with `bubbles: true`.
- **Tests:** `node tools/test_agreement_text.mjs` (13 cases: text, employer, empty intro, version message). Backend checks (70, with tamper detection for IP, time, reference, version, employer and text, the dossier text, reset, delete and a missing table) were run from a scratch script on a throwaway database. Checked in the browser: edit, draft not live, publish v1, a real application recorded and shown on the loan page, the dossier printing the edited clause and "matched its seal: YES", the refocus refetch, the stale-submit 409, and three applications keeping their own versions.
- **Not built:** an SMS code at acceptance (decision 25); a certificate-based signature a third party can check (the seal is checkable only by the platform).

## Display font: Outfit, public pages, sign-in, applicant, HR and finance pages and dialogs (30 Oct 2026)

- **Idea (from the Lendflow reference site, which uses the paid Sofia Pro as its display face and Inter / Poppins for the rest):** one expressive face for headings, big figures, small tracked labels and the main buttons; the working face stays for everything you read or type. Sofia Pro itself is NOT used (its files belong to that site's owner and need a licence); Outfit (SIL Open Font License, Google Fonts, chosen by eye from a side-by-side with Urbanist, Figtree, Lexend) is the closest free one.
- **Where:** Tailwind `font-display` (`tailwind.config.ts` `fontFamily.display`: Outfit, Outfit Fallback, Plus Jakarta Sans). Used by class on specific elements, never globally, so the admin, portals, sign-in and the forms cannot change by accident: landing hero H1 / badge / figures / buttons, `SectionHeader` (eyebrow + H2), product and step card titles, the bottom call-to-action, the header "Apply Now" buttons, FAQ (title, topic labels, "Still have a question?"), privacy policy (title and section titles), 404 title. Headings use `font-bold` (700), eyebrows and buttons `font-semibold` (600): the variable file is declared 500-700, so the old `font-extrabold` / `font-black` would just clamp. Nav links, body text, testimonials, forms, tables, money values and the footer are Plus Jakarta Sans on purpose (the nav has its own letter effect, `NavLabel`).
- **Extended the same day to sign-in and the applicant area** (owner: "extend outfit to sign-in and applicant pages"). Sign-in family (login, admin login, register, forgot, reset): `AuthHeading` h1, `AuthSubmit` and `AuthLinkButton`, the brand panel's eyebrow and lead lines (`AuthLayout`), the steps card title (`StepsCard`). Applicant area: ONE class on `DashboardShell`'s `<main>`, `[&_h1]:font-display [&_h2]:font-display [&_h3]:font-display`, so every h1-h3 under `/dashboard` (including shared components such as `ProfileCompletion`, `ChangePassword`, `LoanBreakdownCard`) uses Outfit, while the same components inside the admin stay Plus Jakarta Sans (the admin has its own shell). Plus by class: the dashboard KPI numbers, the calculator result, the proposed-rate figure on an application, the `NextStepHero` buttons and the two apply forms' Submit buttons. NOT changed: `hr/`, `finance/` and `admin/` (staff portals), field labels, table headers and cells, money lists, the nav, and dialog titles (Radix renders them in a portal outside `<main>`, so they stay Plus Jakarta Sans). New headings under `/dashboard` get Outfit automatically; a `p` styled as a heading needs `font-display` by hand.
- **Then HR, finance and dialogs (owner: "also do Outfit on dialog titles and Outfit on the HR and finance portals"):** the same three-variant class (`[&_h1]:font-display [&_h2]:font-display [&_h3]:font-display`) is on `HRShell` and `FinanceShell` `<main>` and on the dialog box of `components/ui/modal.tsx` `ModalShell`, the one shared dialog (it renders in a portal outside any shell, so it needs the rule itself). By class: the `StatCard` figure and the "Apply for Loan" link on both dashboards, and the Submit button of `hr/apply` and `finance/apply`. **Admin catch:** all three `ModalShell` users are admin screens (applicant statement edit / delete, the disbursement-date dialog, the site-content editor's dialog), so those admin dialogs now have an Outfit title (body text stays Plus Jakarta Sans) while the admin's page headings do not. To undo that, remove the variants from `ModalShell`, or give it an opt-in prop. All four shells add `admin-ui` to <html>, so that class cannot tell admin from the other portals. Measured (demo HR and finance users on a local demo backend, old font forced back on for the comparison): every heading has the same height with Outfit as without at 320 / 375 / 1280 px on HR dashboard, company applications, my applications, profile, apply and on finance dashboard, applications, HR loans, my applications, profile, apply; no overflow; the `Edit this entry` dialog title computes to Outfit and its fields stay Plus Jakarta Sans. Not seen: the other two `ModalShell` dialogs, the hand-rolled modals inside HR / finance pages (covered by the `<main>` rule but not opened), the HR / finance submit buttons' final step, 430 and 768 px.
- **Measured for the extension** (seeded demo data on a local demo backend, old font forced back on with an injected style for the comparison): home, My Applications, an application, Profile, Calculators, Apply (gated state) at 320 / 375 / 1280 px, the salary-advance form at 320 / 375, the personal-loan form (first step) at 320, and login / admin login / register / forgot / reset at 375 and 320: every heading has the same height as with the old font, no overflow, except the applicant sign-in's mobile brand line at 320 px (it went from 2 to 3 lines; now `max-[359px]:text-[22px]`, back to 2 lines). Not seen rendered: the personal-loan Submit button (last step of the form), a signed-in HR / finance user, dialogs.
- **File and loading:** `pages/fonts/Outfit-latin.woff2` (32 KB, latin variable, same recipe as Plus Jakarta Sans: self-hosted, `font-display: swap`, preloaded from `index.html`). The preload is in the shared `index.html`, so the app. host also fetches it once (cached for a year) even though its pages never use it; moving it into the public-only head tags (`vite-seo.ts`) would need the hashed file name, which that plugin does not know.
- **Sizing trap, and why `size-adjust: 108%`:** Outfit is drawn smaller than Plus Jakarta Sans at the same `font-size` (capital height 0.676 vs 0.745, x-height 0.460 vs 0.536). The `@font-face` carries `size-adjust: 108%` so headings keep the width and presence they had (measured: the same number of lines for every `font-display` element at 320, 375, 430, 768 and 1280 px on the home page and at 375 on FAQ; one long privacy section title now wraps to 2 lines on a 375 px phone). The `Outfit Fallback` face (bold Arial) is resized to the same numbers (95.9% x 1.08 = 103.57%, ascent 104.27%, descent 27.11%, from the font's hhea metrics), so the swap does not move anything (Lighthouse CLS 0.000 before and after). Change one, change the other. Safari before 17 ignores `size-adjust`: Outfit then shows at its natural, slightly smaller size.
- **Other details:** big headings use `tracking-[-0.015em]` (Outfit is already tight; `tracking-tight` made it cramped); the hero figures drop to 18px under 360 px so "KES 50M+" stays inside its column at 320 px (it spilled 9-12 px before). Money columns, tables and the admin keep Plus Jakarta Sans for tabular reading.
- **Measured (production build served locally, Lighthouse mobile, 3 runs each, before / after, medians):** performance 62 / 61, LCP 7.1 / 7.4 s, FCP 5.79 / 5.80 s, CLS 0.000 / 0.000 (spread inside each set is as large as the difference, so no measurable change; absolute numbers are worse than live because the test server does not compress). Cost: one extra 32 KB cached file.
- **To restyle another element:** add `font-display` and the weight (`font-bold` / `font-semibold`); check it at 320 and 375 px (the global rules force h1/h2/h3 sizes under 640 px but not the face).

## Hero: a navy field instead of the photo (30 Oct 2026)

- **Why (owner):** keep the visitor's attention on the right things so they buy into the service. The photo was the loudest thing on the page and said nothing about the product, so it went. Attention order the hero is built for: 1 headline (the only large type), 2 the red "Apply for a Loan" button (the only saturated red on the field), 3 proof (three figures and the "3 steps" card), 4 the quiet "Learn More" button. Nothing else competes: no photo, no text shadow, no blur glass, no second accent colour, no brand-mark art (the faint `MarkMotif` behind the card read as a maroon smudge once the photo was gone, so the hero no longer uses it; the sign-in pages and the featured product card still do).
- **Background (`HeroSection` in `pages/page.tsx`):** GRADIENT, not flat. Layer 1 = `navy()` from `components/global/brandArt.tsx` (the film grain over: a lifted top-left corner `rgba(23,65,138,.55)` and a vertical `#081430 > #0b1f45 > #081430`, so the top is darker under the white header, the middle is lifted and the base grounds the stats). Layer 2 = ONE soft blue light pool, a separate div so it can move with the layout: behind the card from 1024 px (`52% 58% at 78% 36%`, 30% blue) and behind the Apply button on phones, where there is no card (`80% 36% at 50% 62%`, 26% blue). The grain is the site's existing recipe (under the 8% rule in the owner's design defaults): a flat saturated field reads as a template, a faint grain as a surface.
- **Eyebrow ("Trusted Fintech · Nairobi, Kenya", editable as the hero "Badge above the headline", 1-60 characters, cannot be emptied):** first a pill (border, tinted fill, pulsing red dot, 12 px caps, 32 px tall plus a 32 px margin), which owner found too big. It was the first object the eye met, ahead of the headline, and its pulse promised nothing. Now a quiet label in the same style as the other section labels (`SectionHeader`, footer headings): 11 px (12 px on phones, the global `.text-[11px]` rule) spaced capitals in `text-blue-200` (8.3:1 on the brightest part of the field) led by a short red hairline, 17 px tall with a 20 px margin (about 47 px less height above the headline). On 320 px phones the spacing tightens (`max-[359px]:tracking-[0.08em]`, smaller gap) so the default text stays on one line; a longer edited text simply wraps. Usefulness assessment: "Nairobi, Kenya" is the useful part (a real place in a market of fake loan apps; on phones the top strip does not show the address, so this is the only place it appears there); "Trusted" is self-praise nobody believes and "Fintech" is jargon for the audience; see owner-document decision 28 for wording options.
- **Type and parts:** the headline is `lg:text-[3.375rem]` (54 px) with `sm:leading-[1.08]` so "Fast, Flexible Loans / for Kenyan Professionals" is TWO lines from 1024 px up (it was three at 60 px), which lifts the buttons about 60 px; it is CMS text, so a longer headline wraps normally. The intro is `text-blue-100` (one step below the headline). The badge is `bg-white/[0.06]` (no blur), the ghost button `border-white/50` on transparent, the card `bg-[#0a1a3b]/85` with an inset top highlight and no `backdrop-blur` (there is nothing behind it to blur now).
- **Removed:** `.hero-photo` and its two `@media` rules in `globals.css`, `pages/images/hero-800.webp` and `hero-1920.webp` (the folder is gone), the two navy scrims, the headline `drop-shadow`, the "grounds the stats" gradient, the `MarkMotif` in the hero.
- **Measured:** worst-case text contrast on the BRIGHTEST part of the field (lifted middle plus the glow's centre, `#133377`): headline white 11.9:1, intro and stat labels `blue-100` 9.7:1, badge 9.3:1, accent red-300 6.3:1 and amber-200 9.5:1, card text 9.6-13.4:1, white on the red button 4.8:1 (all >= 4.5). Layout sweep at 1366x700, 1280x720, 768x1024 and 320x568 (plus looked at 1920, 1440, 1024 and 375): headline two lines from 1024 px, the Apply button above the fold at every size, 33-224 px clear of the header, no horizontal overflow. Lighthouse mobile x3 on production builds served locally, before / after medians: performance 63 / 64, LCP 6.5 / 6.3 s, FCP 5.33 / 5.34 s, TBT 40 / 19 ms, CLS 0.000 / 0.000, transferred 1248 / 1186 KB (the test server does not compress, so absolute numbers are worse than live; the photo was 43 KB on phones and 171 KB on desktops).
- **Not checked:** real phones and tablets, and the live site.
- **Tablets (owner: "optimize the look and feel of the hero section's UI on tablet screens"):** the problems were a 100svh hero that left ~290 px of empty navy above and below the content on a tall portrait tablet, a small left-aligned headline on a wide screen, and no card on a tablet held sideways. Now: (1) `sm:min-h-[min(100svh,880px)] xl:min-h-[100svh]` caps the hero at 880 px on 640-1279 px wide screens, so the Products heading shows above the fold on a tall tablet (desktops keep full height); (2) the headline is fluid, `sm:text-[clamp(2.75rem,7vw,3.75rem)]` and from 1024 px `lg:text-[clamp(2.5rem,4.45vw,3.375rem)]`, and the text column is `max-w-2xl md:max-w-3xl lg:max-w-2xl`; the maths: the second headline line needs about 12.03 em, so it fits on one line while font-size <= (column width)/12.03, which is why the sizes above stay two lines from 640 to 1366 px; (3) from 1024 px the card shows in two columns (`lg:grid-cols-[minmax(0,1fr)_minmax(0,360px)]`, `xl:` keeps the 1.15fr/0.85fr split); (4) the intro is `md:max-w-2xl lg:max-w-xl`, and a short bold phrase in it ("24 hours", up to 16 characters) gets non-breaking spaces so it never splits across lines (a longer bold phrase may still wrap, so an edited intro cannot overflow). Measured at 744x1133, 768x1024, 834x1194, 1024x768, 1024x1366, 1180x820, 640x960, 690x900 and 1366x1024: headline two lines, the Apply button above the fold, stats 62-154 px and the card 146-246 px clear of the wave, no horizontal overflow. Quirk found, not changed: exactly 640 px wide the global `h1 { font-size: clamp(1.5rem, 6vw, 2rem) !important }` rule (it uses `max-width: 640px`) still applies, so the hero headline is 30 px there (639 and below use the phone class, 641 and above the tablet clamp).

## Registration details on the site (30 Oct 2026)

- **Source:** the owner's three certificates (Downloads folder "leocap registration docs"): the Business Registration Service certificate and official record for the business name LEOCAP INVEST (No. BN-8MCJ9DR, registered 9 July 2020, Registration of Business Names Act, Cap. 499) and the Office of the Data Protection Commissioner certificate (data controller, ID 827-486A-00F0, valid two years from the date on it). Copied exactly, not checked against the registry's own system (that needs an SMS).
- **Where they are (one source, `REGISTRATION` in `components/landing/site.ts`):** the footer's last line (`SiteFooter.tsx`, identifiers in `whitespace-nowrap` spans so a number never splits), the identity box that opens the Privacy Policy page (`pages/privacy-policy/page.tsx`, fixed facts, NOT part of the editable policy text) and the structured data on the home page (`lib/seo/RouteSeo.tsx`: `legalName` and an `identifier` PropertyValue; only mounted on the real host, so it does not show on localhost). It is a constant, not Site content, on purpose: legal identifiers should change only through a reviewed code change, and the owner can ask for a field if that ever becomes frequent.
- **Deliberately NOT published:** the proprietors' names and personal P.O. boxes, the registry's Gmail address, the registered office street address (it differs from the site's address), the registry's "Debt collection agency" nature of business, and any lending licence (none is held on the certificates). The wording says "registered business name", never "licensed" or "company".
- **Keep current:** the ODPC certificate expires after two years (renew it; the site quotes no date, so only the ID needs updating if it changes). If a Central Bank digital credit licence is ever obtained, add it from the licence document only. Owner-document decision 27 lists the three points to check with a lawyer.

## Terms and Conditions page (30 Oct 2026)

- **What:** `/terms-and-conditions` (`pages/terms-and-conditions/page.tsx`), a sibling of the Privacy Policy. Both are thin pages over the shared `components/global/LegalPage.tsx` (title, a `facts` box of fixed business facts, numbered sections rendered with `RichText variant="policy"`). Page name is "Terms and Conditions" because the four loan forms already said "Terms & Conditions".
- **Content is an editable CMS block `terms`** (same shape and editor as `privacy`: `{ items: [{ title, body }] }`, 1-30 sections, no buttons). Backend: `BLOCKS["terms"]` in `site_content.py` shares the `_policy` check with `privacy`; frontend: `types.ts`, `defaults.ts` (built-in text), the shared `policy` shape check in `useSiteContent.ts`, `PAGE_FOR` in `adminApi.ts`, the list group in `admin/site-content/page.tsx`, and the editor wiring in `[key]/page.tsx` (`KEYS`, `withKeys`, `case "terms"` next to `privacy`, which reuses `PolicyForm`). No database change (the table is key/value).
- **The built-in text deliberately repeats no fee, rate or charge** and points to the Loan Agreement for everything about a loan (and says the Loan Agreement prevails), so the two cannot drift. It names no regulator and claims no licence. It is a draft for a lawyer (owner-document decision 29).
- **Where it is linked:** footer (Company column), the sign-in/sign-up footer line (`AuthLayout`), Leo's "safe" answer (`assistant/flows.ts`), the words "Terms & Conditions" in the existing checkbox label on all four loan forms (colour follows each portal's Privacy link), and a NEW separate checkbox on `/register` (`termsAccepted`, beside `privacyAccepted`; the submit button needs both). Neither sign-up acceptance is stored server-side; on a loan form only the Loan Agreement text goes into the acceptance record.
- **SEO:** entry in `PUBLIC_PAGES` (`lib/seo/pages.ts`), a line in `public/sitemap.xml`; the build writes `terms-and-conditions.html` (the generic `.htaccess` rule serves it, nothing to add there).
- **Tailwind trap found here:** `tailwind.config.ts` `content` listed only `pages`, `components` and `app`, so a class that appears ONLY in `src/lib/**` or `src/App.tsx` was never generated (the contact box was italic because `not-italic` is only in `lib/siteContent/format.tsx`; `marker:text-slate-400` and the `bg-cyan-100` status badge in `lib/loanStatus.ts` were also missing). `lib/**` and `App.tsx` are now in `content`. A Vite dev server does NOT reload that list: restart it after changing `content`.

## Return a delinquent loan to Unpaid (14 Nov 2026)

- **What:** a neutral "Return to Unpaid" button on the admin loan page (`pages/admin/applications/[id]/page.tsx`), shown only while `repaymentStatus` is `delinquent`, next to Mark as Default. It opens an inline panel like Add Penalty (the other three panels close it and it closes them). Opening it GETs `/api/applications/undo-delinquent/<id>` (a preview: nothing changes, nothing is logged); the panel states the status it returns to, the balance owed, the late-payment charge (and any old-rule collection fee) that STAYS, and the allowed dates. Submit POSTs `{ reason, due_date }`, toasts and refetches. The date field's min / max / default come from the server (`min_due_date`, `max_due_date`, `suggested_due_date`), never from the browser clock, so Kenya's midnight and a UTC server cannot disagree by a day.
- **Backend:** `undo_delinquent` in `backend/website/application.py` (admin and super admin, row locked, GET previews and POST does it). Refuses (409, nothing changes) a loan that is not `delinquent` (so a double click is harmless) or that owes nothing (use Mark as Paid); refuses (400) a reason outside 3-200 characters or a due date before today or more than 90 days ahead. Does: `repayment_status` to `partially_paid` when the statement holds any payment (credit row, the same test as `_ledger_plan`) else `unpaid`; `due_date` to the date at midnight; `month` to that date's month name (the company "mark paid for the month" buttons pick `unpaid` loans by `month`, and rollover keeps it in step the same way); one `update_repayment_status` row whose notes carry the reason, old and new due date and balance. It never touches the balance, the repayment amount, the statement or any fee, and sends no email. `audit_hook.py` labels the POST "Returned a delinquent loan to unpaid".
- **Why the new date is required (the trap):** the daily job (`cron.py`) flags every disbursed `unpaid` / `partially_paid` loan 8+ days past `due_date` and charges the 10%, with no memory that it already did. A loan returned with its old date would be flagged and charged again at 6:00 the next morning (first test run without the guard: KES 2,200 then 2,420, a 10% on a 10%).
- **Cron change:** the 10% "Late Payment Charge" (`LATE_CHARGE_MEMO`, now a constant shared with `application.py`) is added once per loan: if the loan already has a line with that memo the job still marks it delinquent and sends the notice, without the charge sentence, and the day-7 reminder no longer threatens a charge it will not add. Known gap: an admin who renames that statement line defeats the check (the statement edit tool allows a rename that keeps the line a charge).
- **Owner decisions (document decision 31), all set to the cautious choice:** the 10% charge stays (waive it by deleting its line on the Applicant Statement); no second 10% when a returned loan lapses again; the borrower is not emailed; a part-paid loan returns to Partially Paid, not Unpaid.
- **Tested:** 60 checks on a scratch demo database through the real routes and the real daily job (`/api/cron/reminders`), and the same suite with the cron guard removed fails exactly the three checks that depend on it. Browser: the button appears only on a delinquent loan, the panel, the toast, the status badge turning to Unpaid, and a 390 px frame (no horizontal overflow, 16 px fields, buttons side by side).

## Personal loan legal fee: KES 1,000 everywhere (10 Dec 2026)

- **Decision (user, after an assessment of the calculators):** a personal loan carries a flat KES 1,000 legal/administration fee, as the Personal Loan agreement the borrower accepts has always said (`backend/website/agreement_defaults.py`). Before this the SERVER charged 0 (a KES 25,000 loan paid out 24,250), the borrower calculator, Leo and the application page's fallback breakdown said 0 (`LOAN_SETTINGS.generalLoan.legalFees`), while the staff Personal and Gross tools, `/api/loans/calculate-gross`, the personal form's payload and these notes said 1,000.
- **Server:** `create_application` sets `legal_fees` to `PERSONAL_LEGAL_FEE` (1,000) for every loan type except `salary_advance` (500, unchanged), so a KES 25,000 personal loan pays out 23,250. New guard for ALL loan types: a loan whose fees leave nothing (disbursement <= 0) is refused with 400 "That amount is too small to cover the fees." (the amend route already had it). The browser's own fee figures were and still are ignored; the server recomputes everything. Nothing is retroactive: personal loans created before the deploy keep legal 0, and ones still in review show 0 in the admin "Set loan terms" panel until the admin types 1,000 (the panel pre-fills the stored value).
- **Frontend:** `configs/loanSettings.ts` `generalLoan.legalFees = 1000` feeds the borrower calculator, Leo, the form's estimate and `calculateGeneralLoan`. `minGeneralLoanAmount()` (1,100) in `lib/loanCalculations.ts`: `estimate()` returns null below it (Leo says the pay is too low), the borrower calculator floors its slider there and says why when the pay is too low (or the loan limit is under the minimum), the personal form's amount needs at least that (a zod `.min`). The form now sends `legal_fees` 1000 flat and the matching disbursement, and the dead "applied this month" logic is gone. The staff Personal tab has the fixed fee (the 1,000 / 500 selector is removed) and the Gross tab reads both loan types' fees from the settings.
- **Demo:** `demo_data/ledger.py` (personal legal 1,000) and the demo Personal company record, so the demo matches the live behaviour. `backend/website/company.py` seeds a new install's Personal company with `legal_fee` 1000. The live Personal company record (Manage Companies) is decorative for real loans (only its rate is read) but `/api/loans/calculate?company=personal` reads its fees: set it to 1,000 there for consistency.
- **Not changed, on purpose:** the salary-advance legal fee (500, charged every time) and its forms' "waived after the first application of a month" display (the server has never done it; owner decision 32, settled 12 Dec: the display was removed, see the last note below); the staff Personal tab's optional "Admin & Access Fees (2%)" box (a what-if: the server charges no access fee on a personal loan); the unused `adminApi.setInterestRate` helper (already says 1,000).
- **Traps met:** `lib/loanCalculations.ts` has Windows (CRLF) line endings: a Python `read_text` / `write_text` edit rewrites every line (505-line diff); edit it byte-safely. `GET /api/applications/<id>/amortization` has no caller, passes the stored fraction rate as a percent and has no ownership check (reported, not changed). The demo seeder's self-check "every due date is after its application date" fails in the early hours (before about 03:00 EAT) with or without this change.
- **Tested:** 19 checks through the real create and HR-amend routes on a scratch DB (personal 25,000 -> legal 1,000 / receives 23,250; the browser's junk figures ignored; boundaries 500, 1,000, 1,030 refused, 1,031 and 1,100 accepted; HR personal loan; salary advance 20,000 unchanged at 18,500, 1,100 still works; HR amend to 40,000 keeps the 1,000; the gross route agrees with the server), 8 of 19 pass on the old server code. Node run of the TypeScript maths on the old and new versions: every salary-advance figure identical, personal figures 1,000 lower, nothing viable below 1,100. Browser (seeded demo): the borrower calculator for a personal borrower (pay 90,000 -> up to 25,000, receives 23,250, fees 1,750; pay 3,000 -> explains why), the staff Personal tab (23,250 / 27,500) and the Gross tab (net 23,250 -> 25,000.00). Type errors 92 before and after.
- **Salary advance, same day (user: "the legal fee for salary advance is 500 and for personal is 1000"):** both amounts were already what the server charges, the calculators and the forms use. The one place that disagreed was the SALARY ADVANCE agreement's built-in text, "Legal Fees of KES 1,500" (`agreement_defaults.py`, the only occurrence in the repo): now 500. The built-in text is what borrowers see only until an admin PUBLISHES an edited agreement under Site content (version 1 and up); a published text is stored in the database and is not touched by a deploy, so check its fee line there. The debt dossier prints the built-in text for loans made before acceptances were recorded, so those now read 500, which is what was charged. The real Nakama and Ideon company seeds carry `legal_fee` 500 (decorative, new installs only; the live records are edited on Manage Companies; their `access_fee_rate` default is still 0 although the server charges 2% on a salary advance: same decorative category). Tested: the agreement served by `GET /api/site-content/agreement/<kind>` and the fee stored on a new application agree for both loan types (4 checks; the old text fails one).

## A late loan stays late after it is paid; the home card shows the balance after a notice (12 Dec 2026)

- **The problem (found by running a loan through delinquent, defaulted, escalated and paid on a scratch DB):** Mark as Paid sets `repayment_status` "paid" and the history code read only that, so a defaulted-then-paid borrower scored "1 fully paid loan on time" (+50, no default penalty) and the owner alert for their next application flagged nothing. `late_payment_fee` (the field both used) is never filled by the platform. A WRITTEN-OFF loan is also `repayment_status` "paid", so it counted as paid on time too.
- **The rule (`late_history(apps)` in `backend/website/application.py`):** {loan id: 0 never late, 1 late, 2 defaulted or written off, 3 escalated}, read from what survives payment: `loan_status` ("defaulted" stays after a payment, "written_off"), the statement lines the daily job and Escalate write ("Late Payment Charge" = `cron.LATE_CHARGE_MEMO`, "Delinquency Collection Fee" = `COLLECTION_FEE_MEMO`), the old `late_payment_fee` / `collection_fee` fields of imported loans, and the current repayment status. Used by the risk profile (`get_applicant_risk_profile`: on time = paid, not written off, level 0; defaulted = level >= 2; 7+ days in default = level 3; the points are unchanged) and by the owner alert (`owner_alert._facts`, lazy import because application.py imports owner_alert: "earlier loans paid late or defaulted" = level >= 1, write-offs still have their own count and flag).
- **What the owner should know:** deleting a "Late Payment Charge" line to waive it removes that loan from the late history (a defaulted loan stays defaulted even if its collection fee is waived); a loan returned to Unpaid keeps its charge line, so it still counts as late unless the charge is waived. A still-unpaid delinquent loan counts as late exactly as before.
- **Home card (`lib/nextStep.ts` `amountOwed`):** the server's balance is now used for every late status (delinquent, escalated, defaulted) as well as part paid; before, an escalated or defaulted loan showed the contract amount (27,500) while the loan page and the demand letter said 34,787.50 (the loan page was right). Four cases added to `tools/test_applicant_logic.mjs` (85 cases; the escalated one failed before the fix).
- **Tested:** nine loan stories through the real routes (never late; late then paid; returned to Unpaid then paid; returned, charge waived, paid; defaulted then paid; escalated, part paid, paid; written off; an old imported loan with a late fee; still delinquent): 9/9, and 4/9 on the old code (the five "history lost" stories fail, the four parity stories pass). The fee suites (19 + 4), all three Node suites and the type-error count (92) are unchanged.
- **Not changed:** the loan's change history still misses the default and escalation steps; no notice tracking; payments are still typed in by an admin.
- **Done on the live site, 12 Dec 2026 (user asked for it in Chrome, signed in as the owner's admin account):** the published Salary Advance agreement was version 1 with "Documentation & Legal Fee: Kenya Shillings One Thousand Five Hundred (KES 1,500)" in clause 2.2. In the Site content editor (Admin > Site content > Loan agreement: Salary Advance) that one line was changed to "Kenya Shillings Five Hundred (KES 500)", saved as a draft and published: live version 2. Checked by saving the public text before and fetching it after: 72 lines in 12 sections, exactly one line different; the "restructuring fee of 10% or KES 1,500" line is a different fee and was left alone; the Personal agreement is still version 1 and already said KES 1,000. A publish only affects applications made afterwards; earlier acceptances keep their exact text. The editor warns that a change to this legal text should be checked by the owner's adviser. Traps met: the editor's confirm dialog is in a portal, click it by its element reference (a coordinate click missed it and nothing was published); the public route caches for about a minute.
- **Decision 32 done, 12 Dec 2026 (owner: "go with your recommendation"):** the legal fee is charged every time, so the "waived after the first application of a month" display is gone from the three salary-advance forms (`pages/dashboard/apply/salary-advance`, `pages/hr/apply`, `pages/finance/apply`): the `hasAppliedThisMonth` check, the green "Legal fee waived" line, the larger "you receive" figure (it showed KES 500 more than the server paid out), and the `legal_fees: "0"` in the payload (the server ignores the payload's fee and always sets 500). The store `applications` read that only fed the check was removed too. Nothing on the server changed. Checked: `tsc` reports the same 92 errors before and after (existing ones, none in the changed lines), `vite build` passes and the waiver text is not in the built bundle, `tools/test_applicant_logic.mjs` passes. Not checked in a browser: the change only deletes the branch for a borrower who applied earlier in the month, so every screen now takes the path a first-time applicant already took. ESLint cannot run in this project (its config extends the missing `next/core-web-vitals`).
