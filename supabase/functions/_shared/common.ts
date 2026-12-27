import { createClient, type User } from "npm:@supabase/supabase-js@2";

export const SUPABASE_URL = Deno.env.get("SUPABASE_URL")!;
const ANON_KEY = Deno.env.get("SUPABASE_ANON_KEY")!;
const SERVICE_KEY = Deno.env.get("SUPABASE_SERVICE_ROLE_KEY")!;

// Admin client: bypasses RLS. Only use it AFTER requireUser()/requireRole() have checked the caller.
export const admin = createClient(SUPABASE_URL, SERVICE_KEY, { auth: { persistSession: false } });

// Client that acts as the caller, so RLS still applies to its queries.
export function asUser(token: string) {
  return createClient(SUPABASE_URL, ANON_KEY, {
    global: { headers: { Authorization: `Bearer ${token}` } },
    auth: { persistSession: false },
  });
}

export class HttpError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

export interface Caller {
  user: User;
  token: string;
  role: string;
  fullName: string;
  className: string | null;
}

export async function requireUser(req: Request): Promise<Caller> {
  const token = (req.headers.get("Authorization") ?? "").replace(/^Bearer\s+/i, "");
  if (!token) throw new HttpError(401, "Please log in again.");
  const { data, error } = await admin.auth.getUser(token);
  if (error || !data.user) throw new HttpError(401, "Please log in again.");
  const { data: p, error: profileError } = await admin
    .from("profiles")
    .select("role, full_name, class_name")
    .eq("id", data.user.id)
    .maybeSingle();
  if (profileError) {
    console.error(profileError);
    throw new HttpError(500, "Server could not read your profile: " + profileError.message);
  }
  if (!p) throw new HttpError(403, "No profile found. Ask your teacher to set up your account.");
  return {
    user: data.user,
    token,
    role: p.role,
    fullName: p.full_name ?? "",
    className: p.class_name ?? null,
  };
}

export function requireRole(c: Caller, ...roles: string[]) {
  if (!roles.includes(c.role)) throw new HttpError(403, "You are not allowed to do that.");
}

export function handle(fn: (req: Request) => Promise<Response>) {
  return async (req: Request) => {
    try {
      return await fn(req);
    } catch (e) {
      if (e instanceof HttpError) return new Response(e.message, { status: e.status });
      console.error(e);
      return new Response("Server error. Please try again.", { status: 500 });
    }
  };
}
