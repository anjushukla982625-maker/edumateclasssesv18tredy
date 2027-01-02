# Switch to Firebase: what to do in the consoles (once, in this order)

The app now logs in, reads and writes data through Firebase, and uses the Supabase storage function for files.

## 1. Firebase (airweight-f372b)
1. Firestore > Rules: paste firebase/firestore.rules and Publish.
2. Firestore > Data > Start collection:
   - Collection ID: app_versions   Document ID: android
     Fields: latest_build (number) 4, min_build (number) 4, latest_version (string) 2.2.0,
             download_url (string) your APK or Play link, message (string) optional text
3. Firestore > Data > Start collection:
   - Collection ID: app_settings   Document ID: 1
     Field: app_name (string) D2 Learning Hub
   (A driver can change the name and logo from the app later.)
4. Make your teacher account: sign up in the app as a student, verify the email,
   then in Firestore > profiles > (your user) change role to teacher.

## 2. Supabase
1. Project Settings > Edge Functions > Secrets: add FIREBASE_API_KEY (the Firebase web key).
2. Deploy: supabase functions deploy storage
   (Backblaze keys are already in Supabase secrets.)

## 3. Test the app
- Sign up as a student, open the link in the email, tap "I have verified my email".
- Sign in as the teacher: upload a PDF, open it as the student.
- Post a notice, mark attendance, check the Students list.

## Not moved yet
- Tests (creating questions, test sets, taking and grading them). They show
  "Tests are being moved to the new system". They need a separate port of the
  old Supabase test actions.
