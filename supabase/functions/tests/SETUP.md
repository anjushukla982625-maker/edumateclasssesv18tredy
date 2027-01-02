# Tests function (create, take and grade tests)

Setup (once):
1. Firebase console > Project settings > Service accounts > Generate new private key. A .json file downloads.
   This key can read and change the whole database. Never put it in the app, in git or in a chat.
2. Supabase > Project Settings > Edge Functions > Secrets, add:
   - FIREBASE_SERVICE_ACCOUNT = the whole content of that .json file
   - GEMINI_API_KEY           = for AI checking of short answers (without it, the teacher checks them)
   - FIREBASE_API_KEY         = already added for the storage function
3. From the project folder: supabase functions deploy tests

No Firestore rules change is needed: test_sets, test_questions, test_question_keys,
test_attempt_answers and test_exits are not listed in the rules, so app users cannot open them.
