# services/auth.py - email login, profile loading, password change (email + current password), reset.
import threading
import time
import requests
from config import SUPABASE_URL, SUPABASE_ANON_KEY


_sessions = {}              # first access token -> the latest tokens for that login
_refresh_lock = threading.Lock()
on_rotate = None             # main.py sets this to save each new refresh token


def resume(refresh_token):
    """Signs in with a saved token. None means it is no longer valid; network errors raise."""
    r = requests.post(f"{SUPABASE_URL}/auth/v1/token?grant_type=refresh_token",
                      headers=auth_headers(), json={"refresh_token": refresh_token}, timeout=15)
    if r.status_code in (400, 401, 403):
        return None
    r.raise_for_status()
    data = r.json()
    _remember(data)
    if on_rotate:
        on_rotate(data["refresh_token"])
    return _load_profile(data["access_token"], data["user"]["id"])


def refresh_token_of(token):
    return _sessions.get(token, {}).get("refresh")


def sign_out():
    _sessions.clear()


def _remember(data):
    _sessions[data["access_token"]] = {
        "access": data["access_token"], "refresh": data["refresh_token"],
        "expires": time.time() + data.get("expires_in", 3600)}


def current(token):
    """Returns a fresh access token for this login, renewing it shortly before it expires."""
    s = _sessions.get(token)
    if not s:
        return token
    with _refresh_lock:
        if time.time() > s["expires"] - 120:
            try:
                r = requests.post(f"{SUPABASE_URL}/auth/v1/token?grant_type=refresh_token",
                                  headers=auth_headers(), json={"refresh_token": s["refresh"]}, timeout=15)
                if r.status_code == 200:
                    d = r.json()
                    s.update(access=d["access_token"], refresh=d["refresh_token"],
                             expires=time.time() + d.get("expires_in", 3600))
                    if on_rotate:
                        on_rotate(s["refresh"])
            except requests.RequestException:
                pass        # no internet: keep the old token and try again next time
        return s["access"]


def auth_headers(token=None):
    token = current(token)
    return {
        "apikey": SUPABASE_ANON_KEY,
        "Authorization": f"Bearer {token or SUPABASE_ANON_KEY}",
        "Content-Type": "application/json",
    }


def _load_profile(token, uid):
    r = requests.get(
        f"{SUPABASE_URL}/rest/v1/profiles?id=eq.{uid}&select=role,full_name,avatar_key,class_name,institution,disabled",
        headers=auth_headers(token),
        timeout=15,
    )
    if r.status_code != 200:
        raise ValueError(f"Profile lookup failed ({r.status_code}): {r.text[:200]}")
    rows = r.json()
    if not rows:
        raise ValueError("No profile found. Ask your teacher to set up your account.")
    if rows[0].get("disabled"):
        raise ValueError("This account has been removed. Please contact your teacher.")
    return {
        "token": token,
        "uid": uid,
        "role": rows[0]["role"],
        "name": rows[0].get("full_name") or uid,
        "avatar_key": rows[0].get("avatar_key"),
        "class_name": rows[0].get("class_name"),
        "institution": rows[0].get("institution"),
    }


def _touch_last_login(token, uid):
    """Records the time of this login on the student's profile."""
    from datetime import datetime, timezone
    try:
        requests.patch(
            f"{SUPABASE_URL}/rest/v1/profiles?id=eq.{uid}",
            headers=auth_headers(token),
            json={"last_login": datetime.now(timezone.utc).isoformat()},
            timeout=15,
        )
    except Exception:
        pass


def login(email, password):
    """Email and password login. Returns a session dict or raises ValueError."""
    r = requests.post(
        f"{SUPABASE_URL}/auth/v1/token?grant_type=password",
        headers=auth_headers(),
        json={"email": email, "password": password},
        timeout=15,
    )
    if r.status_code != 200:
        try:
            body = r.json()
            detail = body.get("error_description") or body.get("msg") or str(body)
        except Exception:
            detail = r.text[:200]
        raise ValueError(f"Login failed ({r.status_code}): {detail}")
    data = r.json()
    _remember(data)
    uid = data["user"]["id"]
    profile = _load_profile(data["access_token"], uid)
    _touch_last_login(data["access_token"], uid)
    return profile


def send_password_reset(email):
    """Emails a reset link to a real address."""
    r = requests.post(
        f"{SUPABASE_URL}/auth/v1/recover",
        headers=auth_headers(),
        json={"email": email},
        timeout=15,
    )
    return r.status_code in (200, 204)


def change_password(token, new_password):
    r = requests.put(
        f"{SUPABASE_URL}/auth/v1/user",
        headers=auth_headers(token),
        json={"password": new_password},
        timeout=15,
    )
    return r.status_code == 200


def change_password_with_email(session, email, current_password, new_password):
    """Proves it is the same account by logging in with email + current password,
    then sets the new password. Raises ValueError with a clear message."""
    if not email:
        raise ValueError("Enter your email.")
    r = requests.post(
        f"{SUPABASE_URL}/auth/v1/token?grant_type=password",
        headers=auth_headers(),
        json={"email": email, "password": current_password},
        timeout=15,
    )
    if r.status_code != 200:
        raise ValueError("Email or current password is wrong.")
    data = r.json()
    if data["user"]["id"] != session["uid"]:
        raise ValueError("That email is not your account.")
    if not change_password(data["access_token"], new_password):
        raise ValueError("Could not change the password. Try again.")
    return True


def _readable(r):
    try:
        body = r.json()
        return (body.get("msg") or body.get("message") or body.get("error_description")
                or body.get("error") or body.get("code") or "Something went wrong.")
    except Exception:
        return "Something went wrong. Please try again."


def sign_up(email, password, full_name, institution=None, class_name=None):
    """Creates a student account. Supabase emails a 6-digit code that must be entered before login works."""
    data = {"full_name": full_name, "self_signup": "true"}
    if institution:
        data["institution"] = institution      # 'tuition' or 'college'
    if class_name:
        data["class_name"] = class_name
    r = requests.post(
        f"{SUPABASE_URL}/auth/v1/signup",
        headers=auth_headers(),
        json={"email": email, "password": password, "data": data},
        timeout=15,
    )
    if r.status_code not in (200, 201):
        raise ValueError(_readable(r))
    return True


def verify_sign_up(email, code):
    """Verify the signup email using the six-digit email OTP."""
    code = str(code or "").strip()
    if not email:
        raise ValueError("Enter the email address used to create the account.")
    if len(code) != 6 or not code.isdigit():
        raise ValueError("Enter the six-digit code from the email.")

    r = requests.post(
        f"{SUPABASE_URL}/auth/v1/verify",
        headers=auth_headers(),
        json={"type": "signup", "email": email.strip(), "token": code},
        timeout=15,
    )
    if r.status_code != 200:
        # Preserve Supabase's useful error (e.g. expired token / already verified)
        # so a 400/403 can be diagnosed instead of being reported as a generic bad code.
        raise ValueError(f"Email verification failed ({r.status_code}): {_readable(r)}")
    data = r.json()
    if not data.get("user"):
        raise ValueError("Supabase accepted the code but did not return a user record.")
    return True


def resend_sign_up(email):
    r = requests.post(
        f"{SUPABASE_URL}/auth/v1/resend",
        headers=auth_headers(),
        json={"type": "signup", "email": email},
        timeout=15,
    )
    if r.status_code not in (200, 204):
        raise ValueError(_readable(r))
    return True
