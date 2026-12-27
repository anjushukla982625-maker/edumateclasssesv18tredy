# Tuition App

A Flet (Python) app for Android with logins, roles (student / teacher / driver),
PDF library (Backblaze B2), and MCQ tests (Supabase).

## Files
- config.py           -> ALL API keys and URLs go here (only file you edit for keys)
- main.py             -> app entry point and navigation
- services/auth.py    -> login (email or student name), password tools
- services/db.py      -> read/write tables (Supabase REST)
- services/storage.py -> upload PDFs and make download links (Backblaze B2)
- screens/login.py    -> Teacher, Student and Driver login buttons
- screens/student.py  -> student home: PDFs, tests, change password
- screens/teacher.py  -> teacher: upload PDFs, add questions, reset passwords; driver: reset only
- supabase_setup.sql  -> run once in Supabase to create tables and security rules

## Setup
1. Install Python 3.12, then in this folder run:
   pip install -r requirements.txt
   (This project is written for Flet 0.28.3. Keep that version pinned.)
2. Create a Supabase project. In SQL Editor, paste supabase_setup.sql and run it.
3. Supabase > Authentication > Sign In / Providers:
   - Email: on
   - Allow new users to sign up: off
4. Create accounts in Supabase > Authentication > Users > Add user (tick Auto Confirm User):
   - Students: their real Gmail address, so they can reset their own password
   - Teachers and drivers: their real email
5. Table Editor > profiles: add a row for each user with id (copied from Users),
   role (student, teacher or driver) and full_name.
6. Copy the Project URL and publishable key from Supabase Settings > API into config.py.
7. Create a Backblaze B2 bucket (private) and a NEW application key limited to that bucket.
   Put the bucket, endpoint, key ID and key into config.py.
8. Test on your PC: flet run
9. Build the Android APK: flet build apk

## Passwords
- Teachers and drivers: "Forgot password?" sends a reset email.
- Students: their login email is internal, so reset emails can't reach them.
  Teacher resets it in Supabase > Authentication > Users > the student > Update password.
  Or teacher uses the Reset student password box, which only works for real emails.

## Important safety notes
- Never share config.py. Anyone with the B2 key can access your files.
- Never post keys in chats. If a key leaks, delete it in the provider's dashboard and make a new one.
- The APK contains config.py, so keys are inside the app file. Don't share the APK publicly.
- Security rules (supabase_setup.sql) are enforced on the server, so editing the app cannot
  bypass them.

## Backups
- Export Supabase tables to CSV regularly from Table Editor, and keep copies in Google Drive.
- B2 keeps files until deleted. Keep a second copy of the original PDFs.

## Running 24/7
- The phone app runs only when opened.
- Supabase and Backblaze run 24/7 on their servers.
- Supabase free projects pause after about a week of no activity. Regular use keeps them awake.


---

Tuition App

A complete learning app for tuition classes. Students and teachers each get their own tools in one place.

For students

Notices: see announcements from your teachers, including notices for your class.
Study PDFs: open study materials, and search them by title or subject.
Video lessons: watch lessons uploaded by your teacher.
Tests: take timed multiple-choice and one-word or sentence tests. After each test, see which answers were right or wrong, and the correct answers.
Test history: track your scores over time.
Timetable: see your subjects, class times, and today's classes on the welcome screen.
Teachers: meet your teachers, with their photos and subjects.
Attendance: check your own attendance record and percentage.
Fees: see your balance and payment history.
Account: update your name and profile picture, and change your password.

For teachers

Post notices for everyone or for one class.
Upload PDFs and videos, and see who downloaded them.
Create tests with multiple-choice or short-answer questions.
Track students' test results, downloads, and last login.
Mark attendance by class and day.
Manage fees, and add your classes to the timetable.

For drivers

Post notices, view teachers and the timetable, and check that the database and file storage are connected.

Privacy and safety
Each person logs in with their own email and password. Students see only their own scores, fees, and attendance. Downloads are checked on the server before a link is made.

                        @coderishereio
                        on Youtube
                        @airweight.games and apps 2026-27

## Android release key (do once, keep forever)
    keytool -genkeypair -v -keystore ~/d2-release.jks -alias d2 -keyalg RSA -keysize 2048 -validity 10000
Back up the .jks file and password outside Git. Build with --android-signing-key-store and related flags.

## Branded password emails
1. Create a Brevo or Resend account and verify your sending domain.
2. Supabase > Authentication > SMTP settings: enter host, port, user, password; sender name "D2 Learning Hub".
3. Send a test password reset.
