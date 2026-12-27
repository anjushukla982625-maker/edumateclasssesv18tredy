# Edumate QA checklist (test on a real Android phone before each release)

Use one test account per role. Use real Gmail addresses for the reset tests.

## Start-up
- [ ] Turn off Wi-Fi and mobile data, open the app: the "No internet connection" screen appears, and "Try again" works once you reconnect.
- [ ] With internet on, the login screen appears (no update prompt when the app is current).
- [ ] Set a higher build in app_versions: an update prompt appears. Set min_build higher than the app build: the update is required and the app cannot be used until updated.

## Login and account
- [ ] Each role logs in with its own button; using the wrong role's button shows an error.
- [ ] Wrong password shows a clear message. Empty fields show a message.
- [ ] Forgot password: email arrives, link opens the reset page, new password works in the app.
- [ ] Change password while logged in (Account screen) works with the correct current password, and fails with a wrong one.
- [ ] Log out, then log in as a different role on the same phone: no data from the first account is visible.

## Student
- [ ] Welcome screen shows today's classes only for this student's class.
- [ ] Notices: class notices and global notices appear; a notice from another class does not.
- [ ] PDFs: search works; tapping opens the file; the teacher's "Download" list shows the student after opening.
- [ ] Videos play.
- [ ] Test: 5-minute timer runs; answers are not visible before submitting; score and correct answers are shown.
- [ ] Test retry: turn off internet after answering, tap Submit: the error appears and "Retry save" works once you reconnect. Only one score is saved.
- [ ] Test history shows the saved score once.
- [ ] Timetable shows classes in time order (9:00 AM before 10:00 AM) with AM/PM times.
- [ ] Teachers directory shows photos and subjects.
- [ ] Attendance shows only this student's records and a percentage.
- [ ] Fees show only this student's amounts and the amount due.
- [ ] Profile picture upload works and shows after log-out and log-in.

## Teacher
- [ ] Upload a PDF: it appears in the library; storage check shows "in storage".
- [ ] Upload a PDF with the same name again: the app says a file with this name already exists.
- [ ] Delete a PDF: it disappears and the file is gone from Backblaze (check with tools/reconcile_storage.py).
- [ ] Upload a video (MP4): it appears and plays. Delete a video works.
- [ ] Add a question (MCQ and short answer). Students see the question but not the answer.
- [ ] Post a notice for everyone and for one class.
- [ ] Mark attendance for a class and date; the student sees it.
- [ ] Fees: amount 0, -500, and "abc" are rejected; a valid amount saves; month dropdown and 4-digit year work.
- [ ] Timetable: time 9:5 or 25:00 is rejected; 09:30 saves and shows as 9:30 AM.
- [ ] Teacher can see student scores and downloads.

## Driver
- [ ] Driver logs in and sees only: Notices, Teachers, Timetable, System, Account.
- [ ] Post a driver notice: it appears; teachers can see it.
- [ ] Driver can delete only their own driver notices, not a teacher notice.
- [ ] No upload, delete, fee, attendance, or question buttons are shown, and direct attempts fail on the server.
- [ ] System screen shows database and storage status.

## Security spot checks
- [ ] The APK contains no Backblaze key: unzip the APK and search for "B2_APP_KEY" and the old key ID. Nothing should be found.
- [ ] A student account cannot read another student's scores, fees, or attendance (try the directory or the URL in a browser with the student's token).
- [ ] Old download links expire after 1 hour.
