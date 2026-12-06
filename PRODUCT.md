# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

This folder is the owner's workspace for their own website projects. Impeccable is used across all of them, not only one. Each project has its own audience. Record it in that project's own PRODUCT.md (inside its folder) the first time design work starts there, and ask the owner rather than guessing.

## Product Purpose

A shared home for several independent web products, built and shipped by one owner. This file holds only what is true for the whole workspace. Product truth for a single project belongs in that project's folder.

## Operating Context

The workspace holds these independent projects (facts taken from each project's README):

- **HotelTruth** (`app/`, with the original design prototypes in `project/` and the design chat in `chats/`): an honest hotel score built from real guest reviews, which surfaces the recurring complaints. React + Vite front end, Express/Vercel function back end, Supabase cache. Deployed on Vercel. Voice: calm by default, with a little bite in places (confirmed by the owner). Open decision: which review source the site names publicly. Today reviews come from Google Maps, while the copy mentions Booking and TripAdvisor links.
- **Postkite** (`autopost/`): upload a video or image and a caption once, then publish or schedule it to many social platforms. Next.js, Tailwind v4, shadcn/ui, Prisma.
- **Klipp** (`klipp/`): turns a long video into 3–5 vertical short clips with burned-in subtitles. Python API, worker and web front end.
- **Prosjekter** (`prosjekter/`, served from `app/public/prosjekter/` at /prosjekter): a private overview of the owner's own projects, tasks, time, costs and domains. Supabase for data and sign-in. Not indexed by search engines.
- **døgn** (`dogn/`): a Norway geography game. Type every county and municipality and watch the map fill; a new challenge every day. Plain HTML/CSS/JS with generated pages per municipality.

## Capabilities and Constraints

- Projects differ in language: Postkite and HotelTruth use English UI, while Prosjekter, Klipp's docs and døgn are Norwegian. Keep each project's existing language.
- Each project keeps its own stack and visual identity. Do not carry one project's look into another unless the owner asks.

## Evidence on Hand

- HotelTruth's landing page uses two quotes credited to r/solotravel (`app/src/data.js`), taken from the owner's original brief, and demo data for "Hotel Sunrise Bangkok". Treat the demo numbers as illustration, not real results, and do not invent further testimonials, user counts or press.

## Product Principles

1. One owner, many products: keep each project's truth in its own folder.
2. Ask before assuming who a project is for.
3. Never invent claims, reviews, data or customers.
