# Android release signing (do this yourself, once)

Your signing key (.jks) is a secret. Create it on YOUR computer. Never upload it
to chats, GitHub, or this project folder. Keep a backup somewhere safe (for
example, an encrypted drive). If you lose it, you cannot publish updates to the
same app.

## 1. Create the keystore (once)
Run this in a terminal (Java's keytool must be installed):

    keytool -genkeypair -v -keystore ~/d2-release.jks -alias d2 -keyalg RSA -keysize 2048 -validity 10000

keytool will ask for a password (write it down in a password manager) and some
details such as your name and organisation. Remember the alias (d2) and password.

## 2. Build a signed APK
Keep the passwords out of files. Set them as environment variables for the session:

    export KEYSTORE_PASS='your-store-password'
    export KEY_PASS='your-key-password'

Then, from the tuition_app folder, check the exact flag names for your Flet version:

    flet build apk --help

and pass the keystore using the flags listed there (the README mentions
--android-signing-key-store and related flags). Use the alias "d2".

## 3. Google Play (optional)
If you publish on Google Play, enrol in "Play App Signing" in the Play Console.
Google then holds the app's final signing key, and your upload key can be reset
if it is ever lost. Upload the .aab or .apk signed with your upload key.

## Rules
- Never commit the .jks file or passwords to Git (.gitignore should list *.jks).
- Never commit or share config.py: it holds your Supabase and Backblaze keys.
- If any key leaks, rotate it in the provider dashboard.
