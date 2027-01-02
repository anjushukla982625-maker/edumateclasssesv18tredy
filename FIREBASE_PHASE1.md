# Firebase phase 1: accounts (not yet connected to the app screens)

Built and tested offline (17 tests pass):
- tuition_app/services/firebase_config.py   project ID and public web API key
- tuition_app/services/fb_firestore.py      converts Python data to and from Firestore format
- tuition_app/services/fb_auth.py           sign up, email verification, login, password reset,
                                            token refresh, password change
- tuition_app/tests/test_fb_auth.py         run: python -m unittest tests.test_fb_auth
- firebase/firestore.rules                  security rules (profiles only so far)

Set up in the Firebase console (project airweight-f372b):
1. Authentication > Sign-in method: turn on Email/Password.
2. Firestore Database: create a database in Native mode, location asia-south1 (Mumbai).
3. Publish the rules in firebase/firestore.rules (Firestore > Rules > paste > Publish).
4. Google Cloud > APIs & Services > Credentials: restrict the web API key to the
   Identity Toolkit API and the Android package airweight.edumate.edumate_classes.

Not done yet: the screens still use Supabase. Phase 2 moves the data screens.
