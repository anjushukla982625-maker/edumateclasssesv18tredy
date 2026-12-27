// Public page: the student opens the reset link from the email and sets a new password here.
const SUPABASE_URL = Deno.env.get("SUPABASE_URL")!;
const ANON_KEY = Deno.env.get("SUPABASE_ANON_KEY")!;

const PAGE = `<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Edumate - Set new password</title>
<style>
body{font-family:system-ui,sans-serif;background:#f4f6fb;margin:0;padding:24px;display:flex;justify-content:center}
.card{background:#fff;max-width:420px;width:100%;padding:24px;border-radius:12px;box-shadow:0 2px 12px rgba(0,0,0,.08)}
label{font-size:14px;color:#333}
input{width:100%;padding:12px;font-size:16px;margin:6px 0 14px;box-sizing:border-box;border:1px solid #ccc;border-radius:8px}
button{width:100%;padding:12px;font-size:16px;border:0;border-radius:8px;background:#2a6df4;color:#fff;cursor:pointer}
button:disabled{opacity:.6}
.msg{margin-top:14px;font-size:15px;line-height:1.4}
.err{color:#c62828}.ok{color:#2e7d32}
</style></head>
<body><div class="card">
<h2>Set a new password</h2>
<div id="form" style="display:none">
  <label for="p1">New password (at least 8 characters)</label>
  <input id="p1" type="password" autocomplete="new-password">
  <label for="p2">Type it again</label>
  <input id="p2" type="password" autocomplete="new-password">
  <button id="go">Save new password</button>
</div>
<div id="msg" class="msg"></div>
</div>
<script>
var SUPABASE_URL = "__SUPABASE_URL__";
var ANON_KEY = "__ANON_KEY__";
var params = new URLSearchParams(window.location.hash.replace(/^#/, ""));
var token = params.get("access_token");
var msg = document.getElementById("msg");
function show(text, cls) { msg.className = "msg " + cls; msg.textContent = text; }
if (!token || params.get("type") !== "recovery") {
  show("This link is missing or has expired. In the Edumate app, tap Forgot password to get a new link.", "err");
} else {
  document.getElementById("form").style.display = "block";
}
document.getElementById("go").onclick = function () {
  var a = document.getElementById("p1").value;
  var b = document.getElementById("p2").value;
  if (a.length < 8) { show("The password must be at least 8 characters.", "err"); return; }
  if (a !== b) { show("The two passwords do not match.", "err"); return; }
  var btn = this;
  btn.disabled = true;
  show("Saving...", "");
  fetch(SUPABASE_URL + "/auth/v1/user", {
    method: "PUT",
    headers: { "apikey": ANON_KEY, "Authorization": "Bearer " + token, "Content-Type": "application/json" },
    body: JSON.stringify({ password: a })
  }).then(function (r) {
    if (r.ok) {
      document.getElementById("form").style.display = "none";
      show("Password changed. You can close this page and log in to the Edumate app with your new password.", "ok");
    } else {
      btn.disabled = false;
      show("Could not change the password. The link may have expired. Request a new one from the app.", "err");
    }
  }).catch(function () {
    btn.disabled = false;
    show("No internet connection. Try again.", "err");
  });
};
</script></body></html>`;

Deno.serve(() => {
  const html = PAGE.split("__SUPABASE_URL__").join(SUPABASE_URL).split("__ANON_KEY__").join(ANON_KEY);
  return new Response(html, {
    headers: {
      "Content-Type": "text/html; charset=utf-8",
      "Cache-Control": "no-store",
    },
  });
});
