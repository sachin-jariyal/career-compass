# Career Compass

A local-first job-search assistant that combines public job feeds with a profile-based keyword comparison. It is intentionally a preparation and review tool: it does not sign in to LinkedIn, scrape private profiles, submit applications, or claim to predict an employer's ATS result.

## Run locally

1. Install Python 3.9 or later.
2. From this folder, install the PDF reader: `python -m pip install -r requirements.txt`.
3. Run `python app.py`.
4. Open `http://127.0.0.1:8765` in your browser.
5. Upload a PDF, DOCX, or TXT resume. The app extracts text locally and tries to detect your name, email, phone, country, skills, and likely role. Detected role and location prefill the editable job-search fields.

The app requires `pypdf` for PDF import; DOCX and TXT parsing use Python's standard library. No API key or frontend build step is needed. Profile text and name are saved in the browser's local storage. Public job-search requests go from the local server to the feeds listed below; the profile is never included in those requests. Use the "Clear profile" action to remove the locally saved profile.

The last search is saved in browser storage and refreshed once per local calendar day when you reopen the app, and daily while its tab stays open. It does not run while the browser is closed and does not send email or notifications.

Search by designation/title, narrow by country or location, and optionally select a job type. A selected type only returns listings where the feed provides a recognizable type; some boards do not supply this field.

## Job sources and coverage

- [Remotive](https://remotive.com/remote-jobs/api): remote listings. The app searches using the role/skill query.
- [Arbeitnow](https://www.arbeitnow.com/blog/job-board-api): public job-board listings. Country and remote coverage depends on the feed.
- [Jobicy](https://jobicy.com/jobs-rss-feed): recent remote listings, with role keyword filtering.
- [Remote OK](https://remoteok.com/api): public remote listings. The app links to Remote OK as its source as required by its API terms.

These four feeds are not a complete index of the internet, and they may not cover every country, employer, or newly posted job. Arbeitnow also aggregates public listings from multiple company ATS platforms. LinkedIn, Indeed, Glassdoor, Naukri, and similar platforms are not directly scraped; broader access may require an authorized API or aggregator account (such as Adzuna, Jooble, or JSearch) and its key/subscription. Check the employer's original posting for availability, eligibility, salary, and current status.

## Resume comparison

The fit indicator is the percentage of selected job-description terms that appear verbatim in the pasted profile. It is a lightweight keyword comparison, **not an ATS score, a hiring prediction, or a guarantee**. The app does not invent experience or rewrite your resume with unsupported claims. Use the matching and missing terms as an editing checklist and only include claims that are true.

Resume upload is limited to 5 MB. Password-protected and scanned/image-only PDFs are not supported; use an unlocked, text-selectable PDF or export the resume as DOCX/TXT. Parsed fields and the suggested search are heuristics, so verify them before searching or applying. To include LinkedIn details, use LinkedIn's profile **More → Save to PDF** and upload that PDF. The app does not sign in to or scrape LinkedIn.

## Privacy and safety

The server binds to `127.0.0.1` and serves the app on your own computer. The profile stays in browser storage and is not sent to job boards. Use a trusted device, and clear the profile when you are done on a shared computer. Applications are opened on the source site; review the employer, job details, resume, and every answer yourself before submitting.
