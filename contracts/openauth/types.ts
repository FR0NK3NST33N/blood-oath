import { createClient } from "blood-oath/client";
import { createSubjects } from "blood-oath/subject";
import * as v from "valibot";

const subjects = createSubjects({ user: v.object({ userID: v.string(), team: v.string() }) });
const client = createClient({ issuer: "https://login.example.org", clientID: "notes" });
export async function readUser(token: string): Promise<string> {
  const verified = await client.verify(subjects, token);
  if (verified.err) throw verified.err;
  return verified.subject.properties.userID;
}
