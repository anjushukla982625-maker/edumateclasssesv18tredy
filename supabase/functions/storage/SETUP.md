# Storage function (Supabase connects to Backblaze; Firebase handles login and data)

Files:
- storage/index.ts        entry point
- storage/handler.ts      upload links, saving uploads, deleting files, download links, storage check
- storage/handler_test.ts offline tests (run: deno test --allow-env --allow-net --node-modules-dir=auto storage/handler_test.ts)
- _shared/firebase.ts     checks the Firebase login; reads and writes Firestore with the user's own token
- _shared/b2.ts          Backblaze (unchanged from before)

## Setup (once)
1. Backblaze: create a NEW application key limited to bucket tution-pd (read, write, list). Delete the old key
   if it was ever pasted in chat.
2. Supabase > Project Settings > Edge Functions > Secrets. Make sure these exist (the old ones may already):
   - FIREBASE_API_KEY  = Firebase web API key (same as the app)
   - B2_KEY_ID         = the new key ID
   - B2_APP_KEY        = the new key (secret)
   - B2_BUCKET         = tution-pd
   - B2_ENDPOINT       = https://s3.us-east-005.backblazeb2.com
   - B2_REGION         = us-east-005
3. Deploy: supabase functions deploy storage

The app is not connected to this yet. That happens with the login and data switch (phase 4).
Until then the old Supabase functions keep working for the app as it is now.
