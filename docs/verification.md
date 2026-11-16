# Verification record

Verified on 15 November 2026 with PostgreSQL 18 and Python 3.11.

The integration suite passed against screenshelf_verification after the backend validation changes. It covers account registration/login/logout, salted password hashing, CSRF rejection, member/admin authorization, profile updates, watchlist insertion/update/deletion, rejection of cross-title episodes, review insertion/update/deletion, duplicate rejection, rating bounds, user ownership, aggregate consistency, admin resource CRUD, genre assignment, and unknown-title handling.

Browser testing on the live database confirmed account login, Chernobyl progress saved to episode two and restored after reopening, review creation and editing with the average changing from 9.0 to 8.0, and admin title creation. Desktop and mobile views were inspected. The mobile title form fit within the viewport, with no document overflow. Temporary browser test accounts and titles were removed after testing.

The existing 18 original poster sources were previously verified to load at suitable portrait aspect ratios. The new UI retains those sources and validates each loaded image before display. Remote image availability depends on the source sites.

Reduced motion is implemented through both CSS and JavaScript media queries. The environment's OS motion preference was not changed during testing.

The report is an editable Markdown draft. Its ERD uses Mermaid Crow's Foot syntax. The team confirmed that the interview and MyAnimeList verification are complete. Include the original interview recording in the submission. The team contribution statement, narrated demonstration, and entity-count clarification are pending.
