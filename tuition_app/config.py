# config.py - public settings only. Secrets live on the server (Supabase), never in the app.
SUPABASE_URL = "https://dgwlsvdcdtvivjvubzss.supabase.co"
STORAGE_URL = f"{SUPABASE_URL}/functions/v1/storage"   # Backblaze storage, checks Firebase logins
SUPABASE_ANON_KEY = "sb_publishable_MpBPNiPmYR7mXlpIfERTgw_Patri_la"   # public by design

STUDENT_EMAIL_DOMAIN = "students.d2learning.app"
GOOGLE_REDIRECT_URL = "http://localhost:3000"

# App version. Increase APP_BUILD by 1 for every APK you release.
APP_VERSION = "2.2.0"
APP_BUILD = 4
APP_PLATFORM = "android"

# YouTube channel shown on the login screen.
YOUTUBE_CHANNEL_URL = "https://www.youtube.com/@coderishereio"
