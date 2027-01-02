"""Login, sign-up, passwords and sessions, through Firebase Authentication (Google's REST API).

The same public names as before so screens keep working.
Errors are ValueError subclasses, so existing screens that catch ValueError still work.
"""
import threading
import time

import requests

from services.firebase_config import IDENTITY_URL, TOKEN_URL, FIREBASE_API_KEY, FIRESTORE_URL
from services.fb_firestore import to_fields, from_document

TIMEOUT = 15
_sessions = {}          # access token -> {"refresh", "expires", "uid"}
_refresh_lock = threading.Lock()
_account_lock = threading.Lock()   # stops the account check running during a password change

SESSION_ENDED = "You were logged out because your session ended. Please sign in again."
ACCOUNT_REMOVED = "Your account was removed. Please contact your teacher."
DEAD_CODES = {"USER_NOT_FOUND", "USER_DISABLED", "TOKEN_EXPIRED", "INVALID_ID_TOKEN",
              "INVALID_REFRESH_TOKEN"}
on_rotate = None        # kept for compatibility; sessions are not saved to the phone


class AuthError(ValueError):
    """A problem the user can fix: wrong password, unverified email, and so on."""


class NetworkError(ValueError):
    """No connection to Firebase."""


MESSAGES = {
    "EMAIL_EXISTS": "An account with this email already exists.",
    "INVALID_PASSWORD": "Wrong email or password.",
    "EMAIL_NOT_FOUND": "Wrong email or password.",
    "INVALID_LOGIN_CREDENTIALS": "Wrong email or password.",
    "USER_DISABLED": "This account has been removed. Please contact your teacher.",
    "TOO_MANY_ATTEMPTS_TRY_LATER": "Too many attempts. Wait a few minutes and try again.",
    "WEAK_PASSWORD": "The password must be at least 6 characters.",
    "INVALID_EMAIL": "That email address is not valid.",
    "INVALID_ID_TOKEN": "Your session has ended. Please sign in again.",
    "TOKEN_EXPIRED": "Your session has ended. Please sign in again.",
}


def _post(url, body, params=None):
    try:
        r = requests.post(url, params={"key": FIREBASE_API_KEY, **(params or {})},
                          json=body, timeout=TIMEOUT)
    except requests.RequestException as e:
        raise NetworkError("No internet connection. Check your connection and try again.") from e
    return r


def _raise_for(r):
    """Turns a failed Google response into a friendly AuthError."""
    code = ""
    try:
        code = r.json().get("error", {}).get("message", "")
    except ValueError:
        pass
    key = code.split(" ")[0].split(":")[0].strip()
    raise AuthError(MESSAGES.get(key, "Something went wrong. Please try again."))


def _ok(r):
    if r.status_code != 200:
        _raise_for(r)
    return r.json()


def _firestore(method, path, token, body=None):
    try:
        r = requests.request(method, f"{FIRESTORE_URL}/{path}",
                             headers={"Authorization": f"Bearer {token}"},
                             json=body, timeout=TIMEOUT)
    except requests.RequestException as e:
        raise NetworkError("No internet connection. Check your connection and try again.") from e
    return r


def _load_profile(token, uid):
    r = _firestore("GET", f"profiles/{uid}", token)
    if r.status_code == 404:
        return None
    if r.status_code != 200:
        raise AuthError("Could not load your profile. Please try again.")
    return from_document(r.json())


def _session_from(id_token, refresh_token, expires_in, uid, profile):
    return {
        "token": id_token,
        "uid": uid,
        "role": profile.get("role"),
        "full_name": profile.get("full_name"),
        "name": profile.get("full_name") or "Student",     # the screens use this key
        "avatar_key": profile.get("avatar_key"),
        "class_name": profile.get("class_name"),
        "institution": profile.get("institution"),
        "refresh": refresh_token,
        "expires": time.time() + int(expires_in or 3600),
    }


def _sign_in(email, password):
    return _ok(_post(f"{IDENTITY_URL}/accounts:signInWithPassword",
                     {"email": email, "password": password, "returnSecureToken": True}))


def _is_verified(id_token):
    data = _ok(_post(f"{IDENTITY_URL}/accounts:lookup", {"idToken": id_token}))
    users = data.get("users", [])
    return bool(users and users[0].get("emailVerified"))


def login(email, password):
    """Email and password login. Returns a session dict or raises AuthError."""
    data = _sign_in(email, password)
    uid, id_token = data["localId"], data["idToken"]
    if not _is_verified(id_token):
        raise AuthError("Please verify your email first. Open the link we sent you, then sign in.")
    profile = _load_profile(id_token, uid)
    if not profile:
        raise AuthError("No profile found. Ask your teacher to set up your account.")
    if profile.get("disabled"):
        raise AuthError("This account has been removed. Please contact your teacher.")
    session = _session_from(id_token, data["refreshToken"], data.get("expiresIn"), uid, profile)
    _sessions[id_token] = {"refresh": session["refresh"], "expires": session["expires"], "uid": uid}
    _firestore("PATCH", f"profiles/{uid}?updateMask.fieldPaths=last_login", id_token,
               to_fields({"last_login": _now_iso()}))
    return session


def _error_code(r):
    try:
        return r.json().get("error", {}).get("message", "").split(" ")[0].strip()
    except (ValueError, AttributeError):
        return ""


def current(token):
    """Returns a fresh access token, renewing it shortly before it expires.
    Screens keep passing the token from login; the newest one is looked up here."""
    s = _sessions.get(token)
    if not s:
        return token
    with _refresh_lock:
        if time.time() > s["expires"] - 120:
            try:
                r = requests.post(TOKEN_URL, params={"key": FIREBASE_API_KEY},
                                  data={"grant_type": "refresh_token", "refresh_token": s["refresh"]},
                                  timeout=TIMEOUT)
                if r.status_code == 200:
                    d = r.json()
                    s["refresh"] = d["refresh_token"]
                    s["expires"] = time.time() + int(d.get("expires_in", 3600))
                    s["token"] = d["id_token"]
                    _sessions[s["token"]] = s
                elif _error_code(r) in DEAD_CODES:
                    s["dead"] = True
            except requests.RequestException:
                pass        # no internet: keep the old token and try again next time
        return s.get("token", token)


def check_session(token):
    """Asks the server if this login is still valid.
    Returns None if it is (or if we cannot tell, e.g. no internet), else the reason to log out."""
    with _account_lock:
        s = _sessions.get(token)
        if not s:
            return None
        fresh = current(token)
        if s.get("dead"):
            return SESSION_ENDED
        try:
            r = _post(f"{IDENTITY_URL}/accounts:lookup", {"idToken": fresh})
            if r.status_code != 200:
                return SESSION_ENDED if _error_code(r) in DEAD_CODES else None
            users = r.json().get("users") or []
            if not users or users[0].get("disabled"):
                return ACCOUNT_REMOVED
            r = _firestore("GET", f"profiles/{s['uid']}", fresh)
            if r.status_code == 404:
                return ACCOUNT_REMOVED
            if r.status_code == 200 and (from_document(r.json()) or {}).get("disabled"):
                return ACCOUNT_REMOVED
        except (NetworkError, ValueError):
            return None
        return None


def sign_up(email, password, full_name, institution=None, class_name=None):
    """Creates the login and the profile, then emails a verification link.
    The student can sign in only after opening that link."""
    data = _ok(_post(f"{IDENTITY_URL}/accounts:signUp",
                     {"email": email, "password": password, "returnSecureToken": True}))
    uid, id_token = data["localId"], data["idToken"]
    _ok(_post(f"{IDENTITY_URL}/accounts:sendOobCode",
              {"requestType": "VERIFY_EMAIL", "idToken": id_token}))
    profile = {
        "role": "student",
        "full_name": (full_name or "").strip() or "Student",
        "institution": institution if institution in ("tuition", "college") else None,
        "class_name": (class_name or "").strip() or None,
        "disabled": False,
        "created_at": _now_iso(),
    }
    r = _firestore("PATCH", f"profiles/{uid}", id_token, to_fields(profile))
    if r.status_code != 200:
        raise AuthError("Your account was made but the profile could not be saved. "
                        "Ask your teacher to check it.")
    return True


def resend_sign_up(email, password=None):
    """Sends the verification link again. Needs the password, because Firebase needs a login to send it."""
    if not password:
        raise AuthError("Enter your password to get a new link.")
    data = _sign_in(email, password)
    _ok(_post(f"{IDENTITY_URL}/accounts:sendOobCode",
              {"requestType": "VERIFY_EMAIL", "idToken": data["idToken"]}))
    return True


def send_password_reset(email):
    """Sends a reset link. Always looks successful, so people cannot find out which emails have accounts."""
    r = _post(f"{IDENTITY_URL}/accounts:sendOobCode", {"requestType": "PASSWORD_RESET", "email": email})
    if r.status_code != 200:
        try:
            key = r.json().get("error", {}).get("message", "").split(" ")[0]
        except ValueError:
            key = ""
        if key != "EMAIL_NOT_FOUND":
            _raise_for(r)
    return True


def change_password(token, new_password):
    """Changes the password of the signed-in user. Returns True on success."""
    r = _post(f"{IDENTITY_URL}/accounts:update", {"idToken": token, "password": new_password,
                                                  "returnSecureToken": True})
    return r.status_code == 200


def change_password_with_email(session, email, current_password, new_password):
    """Proves it is the same account with email + current password, then sets the new password."""
    if not email:
        raise AuthError("Enter your email.")
    try:
        data = _sign_in(email, current_password)
    except AuthError:
        raise AuthError("Email or current password is wrong.")
    if data["localId"] != session["uid"]:
        raise AuthError("That email is not your account.")
    with _account_lock:
        r = _post(f"{IDENTITY_URL}/accounts:update",
                  {"idToken": data["idToken"], "password": new_password, "returnSecureToken": True})
        if r.status_code != 200:
            raise AuthError("Could not change the password. Try again.")
        # Changing the password cancels the old tokens, so switch this login to the new ones.
        d, mine = r.json(), _sessions.get(session["token"])
        if mine and d.get("idToken"):
            mine.update(token=d["idToken"], refresh=d["refreshToken"],
                        expires=time.time() + int(d.get("expiresIn", 3600)))
            _sessions[d["idToken"]] = mine
    return True


def sign_out():
    _sessions.clear()
    return True


def _now_iso():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
