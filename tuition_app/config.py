# ============================================================
# config.py - ONLY file you edit to add API links and keys.
# KEEP THIS FILE PRIVATE. Do not share, post, or upload it.
# ============================================================

# --- Supabase (logins, roles, tests, scores) ---
# Supabase dashboard > Settings > API
SUPABASE_URL = "https://dgwlsvdcdtvivjvubzss.supabase.co"
SUPABASE_ANON_KEY = "sb_publishable_MpBPNiPmYR7mXlpIfERTgw_Patri_la"

# --- Student login by name ---
# Students type their name. The app turns it into a login email:
# "Rahul Verma" -> "rahul.verma@gmail.com"
# Create each student in Supabase with that same email.
STUDENT_EMAIL_DOMAIN = "gmail.com"

# --- Google sign-in ---
# Must also be added under Supabase > Authentication > URL Configuration > Redirect URLs.
GOOGLE_REDIRECT_URL = "http://localhost:3000"

# --- Backblaze B2 (PDF storage) ---
# Backblaze > Buckets (endpoint) and App Keys (new key limited to this bucket)
B2_BUCKET = "tution-pd"
B2_ENDPOINT = "https://s3.us-east-005.backblazeb2.com"
B2_KEY_ID = "005d0365e2733690000000003"
B2_APP_KEY = "K005AVyhkZt6GRQwYPzQ12UiFe9w2Oc"

# Download links expire after this many minutes
LINK_EXPIRY_MINUTES = 60 * 24 * 7   # 7 days, the maximum allowed
