# D2 Learning Hub

**Learn • Practice • Excel**

D2 Learning Hub is an Android app for a tuition centre. Teachers share study PDFs and videos,
post notices, mark attendance and manage students. Students sign up themselves, then read
notices, open study material, check their attendance and take tests. A driver account
checks that the system is working and manages the app name and logo.

App version: 2.2.0 (build 4). Built with Flet (Python), Firebase and Supabase.

---

## 1. Who uses it

| Role | Who | Main things they do |
|---|---|---|
| Student | Tuition students, who sign up in the app | Read notices, open PDFs and videos, see their attendance, see the teachers list, change their password and picture |
| Teacher | Staff, made by a teacher account change (see Setup) | Post and delete notices (for everyone or one class), upload and delete PDFs and videos, mark attendance, manage students' access, see student activity |
| Driver | Admin/support account | Check that the database and file storage are connected, set the app name and logo, read notices, view teachers |

---

## 2. Features

**Login and accounts**
- Email and password login for every role.
- Students sign up with full name, a class (for example Class 10), an email and a password.
  Firebase sends a verification link. The student opens it, then taps "I have verified my email".
- Forgot password: a reset link is sent by email. The app never says whether an email has an account.
- Change password from the Account screen (asks for the current password first).
- Sessions are not saved on the phone. Closing the app ends the login.
- A removed student cannot sign in. Teachers can remove and restore access from the Students list.

**Notices**
- Teachers post a notice with a title and text, optionally for one class only.
- Students see notices for everyone and for their class.
- Notices are kept for offline reading.

**PDFs and videos**
- Teachers upload PDFs (up to 50 MB) and videos (up to 500 MB, mp4, m4v, mov or webm).
- Students download PDFs and watch videos through a link that works for one hour.
- Each PDF download is recorded, so teachers can see who downloaded what.
- Teachers can check that a file is really in storage, and delete files that are no longer used.

**Tests**
- Teachers build, publish, archive and check tests. Students take them with a time limit.
- Answers stay on the server. Setup: `supabase/functions/tests/SETUP.md`.

**Attendance**
- Teachers mark attendance by class and date.
- Students see their own attendance.

**Teachers list**
- Shows each teacher's photo, name and subjects.

**Students list (teachers)**
- Shows each student's class, last login, downloads and test results.
- Remove or restore a student's access.

**Account**
- Change the profile picture (jpg or png, up to 5 MB).
- Change the password.

**Driver tools**
- System check: shows whether the database and file storage are connected.
- App settings: change the app name and upload the school logo.

**Help and bug reports (Settings)**
- Email a bug report (the email opens with the app version, role and device filled in).
- Call the support number.
- Copy the app details.

**Updates**
- On start, the app checks for a newer build. If the build is too old, the app asks the user to update.

**Not in this version**
- Fees and timetable were removed.
---

## 3. How it is built

| Part | What it does | Where |
|---|---|---|
| Android app | Screens, navigation, animations | `tuition_app/` (Flet 0.28.3, Python) |
| Firebase Authentication | Sign up, email verification, login, password reset | `tuition_app/services/auth.py` |
| Cloud Firestore | Profiles, notices, attendance, downloads, scores, settings | `tuition_app/services/db.py`, rules in `firebase/firestore.rules` |
| Supabase Edge Function `storage` | Creates upload and download links, checks the Firebase login | `supabase/functions/storage/` |
| Backblaze B2 | Stores the PDFs, videos and logo | Connected through the storage function. Keys stay in Supabase secrets |

Security, in short:
- Firestore rules decide what each user can read and write. Students cannot change their own role,
  institution, class or access.
- Every file link is checked against the caller's Firebase login and role first.
- Backblaze keys are never in the app.
- The Firebase web key is public by design. It is restricted in Google Cloud to the APIs the app uses.

---

## 4. Folders

```
tuition_app/          the Android app (Flet)
  main.py             start-up and navigation
  config.py           app name, build number, Supabase address for storage (no secret keys)
  screens/            login, student, teacher, notices, attendance, and other screens
  services/           login, data, storage, update check, settings
  assets/             logo.png and icon.png (the D2 Learning Hub logo)
  tests/              offline tests (python -m unittest discover -s tests -t .)
firebase/             Firestore security rules and Firebase notes
supabase/             storage function (supabase/functions/storage) and its setup notes
tools/                maintenance scripts
```

---

## 5. Setup (once)

1. **Firebase:** Authentication (Email/Password on), Firestore (asia-south1), publish `firebase/firestore.rules`.
   Create `app_versions/android` and `app_settings/1`. See `CUTOVER.md`.
2. **Supabase:** add the `FIREBASE_API_KEY` secret, then deploy: `supabase functions deploy storage`.
   See `supabase/functions/storage/SETUP.md`.
3. **Backblaze:** a new application key limited to the bucket. The key goes into the Supabase secrets only.
4. **Teacher account:** sign up as a student in the app, verify the email, then change that profile's
   `role` to `teacher` in Firestore.
5. **Build the Android app:** install `requirements.txt` (Flet 0.28.3) and run `flet build apk` in
   `tuition_app/`. For a signed release, see `SIGNING.md`.

---

## 6. Running the tests

```
cd tuition_app
python -m unittest discover -s tests -t .
```

The tests run offline. They check the login and data layers without calling Firebase or Backblaze.
The storage function has its own tests (`supabase/functions/storage/handler_test.ts`).

---

## 7. Support

- Bug reports: use Settings > Email bug report in the app.
- Developer: see the app's Settings screen for contact details.
