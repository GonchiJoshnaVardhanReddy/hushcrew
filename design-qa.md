# Hushcrew 0.7 visual review

## Screens and interaction

- [Sign-in](docs/screens/Sign-in.jpg) and [first connection](docs/screens/Connections.jpg) use the illustrated right edge at desktop widths. It moves above the form at phone widths. The character stays on these two screens. The sidebar contains text and counts only.
- [Chief chat in light mode](docs/screens/Chief-light.jpg) and [dark mode](docs/screens/Chief-dark.jpg) show the same layout at 1487 × 1058. The honeycomb above the first message respects reduced motion and the in-app animation setting. It is decorative. Agent runs are the record of actual activity.
- [Integrations](docs/screens/Integrations.jpg) shows the category filter and the separate paths for alerts and reference material. The web client switches to one column for phones.
- [Sample inbox](docs/screens/Inbox.png) shows the offline preview at 1440 × 940. [Mobile review](docs/screens/Review-mobile.jpg) is a full-page capture from a 390 × 844 viewport.
- [Native desktop](docs/screens/Desktop.png) and [native dark mode](docs/screens/Desktop-dark.png) show the Qt application on Linux at 1290 × 820. The desktop uses a table for the queue and tinted surfaces over a gradient. The web app uses a reading pane and backdrop blur.

## Verification

The local Chromium checks exercised setup, four provider choices, Guided mode, naming a chief, all six brief answers, the quick guide, inbox filtering, chat, team profiles and eleven web destinations. They covered 1487, 1024 and 390 CSS pixel widths, switching themes, enabling the custom app source, polling a real JSON file in a disposable workspace, creating a test review, completing a to-do, locking and reopening. The offline playground was checked separately.

The native Linux Qt checks exercised desktop setup, chat, delegation, grading, memory, team profiles, the theme switch, folder import, the idle timer, lock and reopen. The review used fictional data. Provider calls in tests used simulated responses. The separate hosted preview returned HTTP 403. Windows and macOS were checked as packages only.

## Changes made during review

The initial narrow view had a guide notification over the review button. The notification was removed. The entrance flow now keeps model selection next to sign-in. A background rule which hid the web gradient behind a solid white layer was corrected. The native theme toggle updates existing controls in place, preserving edits.

## 0.8 monitoring update

[Background reviews](docs/screens/Monitoring.jpg) shows a disposable local worker that ingested a fictional alert while the browser displayed Integrations. The Chromium exercise opens the PagerDuty connection form without sending credentials, starts the real worker, refreshes its state, acknowledges an alert and stops monitoring. Native Qt checks cover the Integrations screen and the local folder workflow on Linux.

## 0.9 monitoring options

Check the Slack dialog in both themes without entering a real webhook. Verify narrow layouts. On a disposable Windows account, inspect the restart consent, sign out, sign back in and verify a fresh heartbeat. Disable restart and confirm that another login leaves monitoring stopped. Repeat after uninstall.
