// Test actions for the app. Login is checked with Firebase; see db.ts for how data is stored.
import { verifyUser, HttpError } from "../_shared/firebase.ts";
import * as t from "./logic.ts";

// deno-lint-ignore no-explicit-any
const ACTIONS: Record<string, (c: t.Caller, b: any) => Promise<unknown>> = {
  "create-test": t.createTest,
  "add-test-question": t.addTestQuestion,
  "publish-test": t.publishTest,
  "list-tests": (c) => t.listTests(c),
  "start-test": t.startTest,
  "submit-test-set": t.submitTestSet,
  "log-exit": t.logExit,
  "list-test-questions": t.listTestQuestions,
  "delete-test-question": t.deleteTestQuestion,
  "list-test-answers": t.listTestAnswers,
  "mark-test-answer": t.markTestAnswer,
  "delete-test": t.deleteTest,
  "archive-test": t.archiveTest,
};

const reply = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

export async function handle(req: Request): Promise<Response> {
  if (req.method !== "POST") return reply({ error: "Use POST." }, 405);
  try {
    // deno-lint-ignore no-explicit-any
    const body: any = await req.json().catch(() => ({}));
    const action = String(body.action ?? "");
    if (!Object.hasOwn(ACTIONS, action)) return reply({ error: "Unknown action." }, 400);
    const token = (req.headers.get("authorization") ?? "").replace(/^Bearer\s+/i, "");
    const who = await verifyUser(token, Deno.env.get("FIREBASE_API_KEY") ?? "");
    const caller: t.Caller = {
      user: { id: who.uid },
      role: who.role,
      className: (who.profile.class_name as string) ?? null,
    };
    return reply(await ACTIONS[action](caller, body));
  } catch (ex) {
    if (ex instanceof HttpError) return reply({ error: ex.message }, ex.status);
    console.error(ex);
    return reply({ error: "Something went wrong on the server. Please try again." }, 500);
  }
}
