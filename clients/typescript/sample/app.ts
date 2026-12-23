import { createServer, type IncomingMessage } from "node:http";
import { OathClient, OathUnavailable } from "../src/index.js";

async function readNote(req: IncomingMessage): Promise<string | null> {
  if (req.headers["content-type"]?.split(";")[0]?.trim() !== "application/json") return null;
  const chunks: Buffer[] = [];
  let length = 0;
  for await (const chunk of req) {
    length += chunk.length;
    if (length > 4096) return null;
    chunks.push(chunk);
  }
  try {
    const text: unknown = JSON.parse(Buffer.concat(chunks).toString("utf8"))?.text;
    return typeof text === "string" && text.trim() ? text.trim() : null;
  } catch {
    return null;
  }
}

/** Local example only. Notes live in this process and are scoped by the validated user ID. */
export function createApp(client: OathClient) {
  const notes = new Map<string, string[]>();
  return createServer(async (req, res) => {
    function send(status: number, value: unknown) {
      res.writeHead(status, { "Content-Type": "application/json", "Cache-Control": "no-store" });
      res.end(JSON.stringify(value));
    }
    const host = "localhost:" + req.socket.localPort;
    if (req.headers.host !== host) return send(403, { error: "Invalid host" });
    if (req.url !== "/api/me" && req.url !== "/api/notes") return send(404, { error: "Not found" });
    const create = req.method === "POST" && req.url === "/api/notes";
    if (!create && req.method !== "GET") return send(405, { error: "Method not allowed" });
    if (create && req.headers.origin !== "http://" + host) return send(403, { error: "Invalid origin" });

    try {
      const session = await client.getSession(req.headers.cookie);
      if (!session) return send(401, { error: "Sign in required" });
      if (req.url === "/api/me") return send(200, session.user);

      const owner = session.user.id;
      if (!create) return send(200, notes.get(owner) ?? []);
      const text = await readNote(req);
      if (!text) return send(400, { error: "Expected a nonempty JSON text field" });
      const mine = notes.get(owner) ?? [];
      mine.push(text);
      notes.set(owner, mine);
      send(201, { text });
    } catch (error) {
      if (error instanceof OathUnavailable) return send(503, { error: "Authentication unavailable" });
      send(500, { error: "Request failed" });
    }
  });
}
